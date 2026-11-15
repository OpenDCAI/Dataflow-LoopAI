"""Bounded, checkpointed native DataFlow generation and postprocessing.

Run with scripts/runtime-python -m loopai.skills.ObtainerCLI.text2sql_pipeline.pipeline.
The caller owns full-volume processing and lake ingestion, never this module.
"""
from __future__ import annotations

import argparse
import collections
import concurrent.futures
import datetime
import hashlib
import json
import os
import re
import sqlite3
import traceback
from pathlib import Path

import pandas as pd
from dataflow.operators.core_text import PromptedGenerator
from dataflow.operators.text2sql import (
    SQLGenerator, SQLExecutabilityFilter, Text2SQLQuestionGenerator,
    Text2SQLCorrespondenceFilter, Text2SQLPromptGenerator, Text2SQLCoTGenerator,
    Text2SQLCoTVotingGenerator, SQLComponentClassifier,
)
from dataflow.utils.storage import FileStorage
from dataflow.utils.text2sql.database_manager import DatabaseManager
from dataflow.serving import APILLMServing_request

from .prompts import (SeedSQLPrompt, BirdQuestionPrompt, TransparentCoTPrompt,
                      CanonicalPrompt, SQLiteCorrespondencePrompt, CANDIDATE_SQL_AUDIT, CONDENSE_QUESTION,
                      CLARIFY_POPULATION, TASK_SPECIFICATION, DRAFT_REPAIR, REPAIR_EVIDENCE)
from .serving import Teacher, tokenizer, teacher_service_failures
from .audit import reasoning_segments, grounded_claim_audit, candidate_review_parts
from .semantics import additional_semantic_issues
from .reasoning import declared_relationship_issues
from .metadata import (enrich_seeds, review_context, category_profiles, join_grain_facts,
                       draft_context, repair_value_samples, date_storage_profiles)
from .validation import (execute, fanout_issues, signature, has_order,
                         structural_features, unpack_answer, question_scope_issues,
                         population_check, sql_identity, result_key, result_difference, result_column_profiles,
                         temporal_issues, evidence_issues, evidence_schema_issues, quote_draft_identifiers, projection_issues, parse_sql, reasoning_issues, count_reasoning_issues,
                         calendar_boundary_facts,calendar_boundary_issues,zero_total_average_facts,zero_total_average_check)
from sqlglot import exp
import sqlglot


def atomic_json(path: Path, payload):
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n')
    temporary.replace(path)


def read_jsonl(path: Path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def parse_json_answer(text):
    text = text.strip()
    match = re.fullmatch(r'```(?:json)?\s*\n(.*?)\n```', text, re.S)
    return json.loads(match.group(1) if match else text)


def sql_variant_key(sql, database_path):
    return hashlib.sha256(sql_identity(sql,database_path).encode()).hexdigest()


def execution_groups(row):
    """Execute all blind branches before asking a judge; do not privilege the draft."""
    groups = collections.defaultdict(list)
    failures = []
    for index, response in enumerate(row.get('cot_responses', [])):
        try:
            reasoning, sql = unpack_answer(response)
            if isinstance(row.get('candidate_sql_audits'),dict):
                audit=row['candidate_sql_audits'].get(sql_variant_key(sql,row['database_path']),{})
                if not all(audit.get(k) is True for k in ('correct','bird_style')) or audit.get('issues')!=[]:
                    raise ValueError('This SQL variant did not pass independent semantic review')
            issues = (reasoning_issues(reasoning) + count_reasoning_issues(row['database_path'],reasoning,sql)
                      + fanout_issues(row['database_path'],sql) + temporal_issues(sql)
                      + calendar_boundary_issues(row['database_path'],sql,row.get('question',''))
                      + zero_total_average_check(row['database_path'],row.get('question',''),row.get('evidence',''),sql)['issues'])
            issues.extend(additional_semantic_issues(row['database_path'],row.get('question','')+'\n'+row.get('evidence',''),sql))
            issues.extend(declared_relationship_issues(row['database_path'],reasoning,sql))
            if 'answer_fields' in row: issues.extend(projection_issues(sql,row['answer_fields']))
            coverage = population_check(row['database_path'], row.get('question', ''), sql)
            if issues or coverage['issues']:
                raise ValueError('; '.join(issues + coverage['issues']))
            result = execute(row['database_path'], sql)
            if not result: raise ValueError('Empty candidate result')
            key = result_key(result, has_order(row['SQL']))
            groups[key].append({'answer': response, 'SQL': sql, 'response_index': index,
                                'result_rows': len(result), 'result_preview': result[:12],
                                'result_column_profiles':result_column_profiles(result),
                                'population_check': coverage})
        except Exception as exc:
            failures.append({'response_index': index, 'reason': str(exc)})
    return dict(groups), failures


class StrictCoTVote(Text2SQLCoTVotingGenerator):
    """Two complete blind answers plus semantic approval; the draft is diagnostic."""
    def run(self, storage, input_cot_responses_key='cot_responses', input_db_id_key='db_id', output_cot_key='cot_reasoning'):
        rows = storage.read('dataframe').to_dict('records')
        accepted = []
        self.decisions = []
        for row in rows:
            ordered = has_order(row['SQL'])
            try:
                reference = execute(row['database_path'], row['SQL'])
                if not reference: raise ValueError('Empty reference result is weak verification')
                expected = result_key(reference, ordered)
            except Exception as exc:
                self.decisions.append({'sample_id': row.get('sample_id'), 'accepted': False,
                                       'reason': 'Invalid reference execution', 'failures': [str(exc)]})
                continue
            buckets, failures = execution_groups(row)
            audits = row.get('candidate_audits', {})
            approved = {key: candidates for key, candidates in buckets.items()
                        if all(audits.get(key, {}).get(flag) is True
                               for flag in ('correct', 'bird_style'))
                        and audits.get(key, {}).get('issues') == []}
            chosen_key = next(iter(approved)) if len(approved) == 1 else None
            majority = approved.get(chosen_key, [])
            passed = len(majority) >= 2
            row['vote_evidence'] = {'requested': len(row.get(input_cot_responses_key, [])),
                                    'result_key_version': 2,
                                    'executable_candidates': sum(map(len, buckets.values())),
                                    'reference_matching_votes': len(buckets.get(expected, [])),
                                    'selected_matching_votes': len(majority),
                                    'selected_result_key': chosen_key,
                                    'selected_matches_reference': chosen_key == expected,
                                    'semantically_approved_result_groups': len(approved),
                                    'reference_rows': len(reference), 'rejected_candidate_reasons': failures,
                                    'distinct_result_groups': len(buckets)}
            self.decisions.append({'sample_id': row.get('sample_id'), 'accepted': passed,
                                   **row['vote_evidence']})
            if not passed: continue
            majority = sorted(majority,key=lambda c:(len(c['answer']),c['response_index']))
            row['approved_cot_candidates'] = majority
            chosen = majority[0]
            row['vote_evidence']['selected_response_index'] = chosen['response_index']
            row.update(reference_sql=row['SQL'], SQL=chosen['SQL'], cot_reasoning=chosen['answer'],
                       result_preview=chosen['result_preview'], result_rows=chosen['result_rows'])
            row['structural_features'] = structural_features(row['SQL'])
            accepted.append(row)
        storage.write(pd.DataFrame(accepted, columns=list(accepted[0]) if accepted else list(rows[0]) + [output_cot_key] if rows else []))
        return [output_cot_key]


class SQLiteCorrespondenceFilter(Text2SQLCorrespondenceFilter):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.decisions = []

    def _parse_consistency_response(self, response):
        if not isinstance(response, str): response = ''
        text = response.strip()
        fenced = re.fullmatch(r'```(?:text|plaintext)?\s*\n?(YES|NO)\s*\n?```', text, re.I)
        if fenced: text = fenced.group(1)
        answer = text.upper() == 'YES'
        if hasattr(self, 'decisions'):
            self.decisions.append({'accepted': answer, 'response': response,
                                   'parse_status': 'valid' if text.upper() in ('YES', 'NO') else 'invalid_format'})
        return answer


class DatabaseTrial:
    def __init__(self, seeds, directory: Path):
        self.seeds = seeds
        self.directory = directory
        directory.mkdir(parents=True, exist_ok=True)
        self.stages = []
        self.rejects = []
        path = Path(seeds[0]['database_path'])
        if any(s['database_path'] != str(path) or s.get('split') != 'train' for s in seeds):
            raise ValueError('Only consistent TRAIN database seeds are allowed')
        self.manager = DatabaseManager(config={'root_path': str(path.parent), 'patterns': [path.name]})
        profiles = category_profiles(str(path))
        atomic_json(directory / 'database_values.json', profiles)
        date_storage = date_storage_profiles(str(path))
        atomic_json(directory / 'date_storage.json',date_storage)
        for seed in self.seeds:
            seed['database_values'] = profiles
            seed['date_storage'] = date_storage
            seed['schema'] += '\nObserved date storage examples (NOT exhaustive):\n'+json.dumps(date_storage,ensure_ascii=False)
        self.teachers = {stage: Teacher(directory, stage, full_answer=stage == 'cot')
                         for stage in ('sql', 'question', 'correspondence', 'specification', 'cot', 'candidate_audit', 'audit')}
        os.environ['TEXT2SQL_EMBED_KEY'] = 'local-no-auth'
        self.embed = APILLMServing_request(api_url='http://127.0.0.1:8000/v1/embeddings',
                         model_name='BAAI/bge-m3', key_name_of_api_key='TEXT2SQL_EMBED_KEY',
                         max_workers=4, max_retries=2, connect_timeout=10, read_timeout=120)
        self.embed.session.trust_env = False

    def stage(self, name, operator, rows, **kwargs):
        if not rows: return []
        source = self.directory / f'{name}_input.jsonl'
        pd.DataFrame(rows).to_json(source, orient='records', lines=True, force_ascii=False)
        storage = FileStorage(str(source), str(self.directory), name, 'jsonl')
        operator.run(storage=storage.step(), **kwargs)
        if hasattr(operator, 'decisions'):
            for decision, row in zip(operator.decisions, rows):
                decision.setdefault('sample_id', row.get('sample_id'))
            atomic_json(self.directory / f'{name}_decisions.json', operator.decisions)
        result = storage.step().read('dataframe').to_dict('records')
        self.stages.append({'stage': name, 'input': len(rows), 'output': len(result)})
        atomic_json(self.directory / 'stages.json', self.stages)
        return result

    def reject(self, row, stage, reason):
        self.rejects.append({'sample_id': row.get('sample_id'), 'stage': stage, 'reason': reason})

    def review_candidates(self, rows):
        reviews = []
        by_id = {row['sample_id']: row for row in rows}
        for row in rows:
            groups, failures = execution_groups(row)
            row['candidate_execution_failures'] = failures
            row['candidate_audits'] = {}
            row['candidate_sql_audits'] = {}
            results = {key:execute(row['database_path'], candidates[0]['SQL']) for key,candidates in groups.items()}
            alternatives = [{'SQL': candidates[0]['SQL'], 'result_rows': candidates[0]['result_rows'],
                             'result_preview': candidates[0]['result_preview'],
                             'population_check': candidates[0]['population_check']}
                            for candidates in groups.values()]
            for key, candidates in groups.items():
                variants = {sql_variant_key(c['SQL'],row['database_path']):c for c in candidates}
                for variant,candidate in variants.items():
                    payload = {k: row.get(k) for k in ('question', 'evidence', 'answer_fields')}
                    payload.update(SQL=candidate['SQL'],
                                   result_rows=candidate['result_rows'], result_preview=candidate['result_preview'],
                                   result_column_profiles=candidate['result_column_profiles'],
                                   population_check=candidate['population_check'], alternatives=alternatives,
                                   schema=review_context({**row, 'SQL': candidate['SQL']}),
                                   join_grain_facts=join_grain_facts({**row,'SQL':candidate['SQL']}))
                    payload.update(calendar_boundary_facts=calendar_boundary_facts(row['database_path'],candidate['SQL']),
                                   zero_total_average_check=zero_total_average_check(row['database_path'],row['question'],row['evidence'],candidate['SQL']))
                    payload['result_differences'] = [dict(result_difference(results[key], result),
                        alternative_SQL=groups[other][0]['SQL']) for other,result in results.items() if other != key]
                    try:
                        # Large schemas must not lose every candidate merely
                        # because optional documentation fills the review window.
                        # Raw DDL, declared constraints, execution diagnostics and
                        # every alternative comparison remain in each attempt.
                        for docs,categories in ((1600,500),(1000,350),(600,250),(350,150),(0,0)):
                            payload['schema'] = review_context({**row,'SQL':candidate['SQL']},
                                documentation_budget=docs,category_budget=categories)
                            try:
                                parts=candidate_review_parts(payload,tokenizer())
                                break
                            except ValueError as exc:
                                if 'candidate-review context exceeds' not in str(exc) or docs==0: raise
                    except ValueError as exc:
                        row['candidate_sql_audits'][variant]={'correct':False,'bird_style':False,
                            'issues':[str(exc)],'difficulty':'simple'}
                        self.reject(row,'candidate_audit_context',str(exc))
                        continue
                    for index,part in enumerate(parts):
                        reviews.append(dict(part,sample_id=row['sample_id'],candidate_key=key,
                                            sql_variant_key=variant,review_part_index=index,
                                            review_part_count=len(parts),
                                            review_context_budget={'documentation_tokens':docs,
                                                                   'category_tokens':categories}))
        judged = self.stage('candidate_audit', PromptedGenerator(
            self.teachers['candidate_audit'], system_prompt='', user_prompt=''), reviews,
            input_key='audit_task', output_key='audit_response')
        parts_by_variant=collections.defaultdict(dict)
        for review in judged:
            try:
                audit = parse_json_answer(review['audit_response'])
                parts_by_variant[(review['sample_id'],review['sql_variant_key'])][review['review_part_index']]=audit
            except Exception as exc:
                self.reject(review, 'candidate_audit_format', str(exc))
        for review in reviews:
            row=by_id[review['sample_id']]
            parts=parts_by_variant[(review['sample_id'],review['sql_variant_key'])]
            complete=set(parts)==set(range(review['review_part_count']))
            audits=list(parts.values())
            row['candidate_sql_audits'][review['sql_variant_key']]={
                flag:complete and all(a.get(flag) is True for a in audits)
                for flag in ('correct','bird_style')}
            merged=row['candidate_sql_audits'][review['sql_variant_key']]
            merged.update(issues=[issue for a in audits for issue in a.get('issues',[])]+
                          ([] if complete else ['Incomplete candidate-review partition set']),
                          difficulty=audits[0].get('difficulty') if audits else None,
                          review_parts=[{'part_index':i,'audit':a} for i,a in sorted(parts.items())])
        grouped_variants=set()
        for review in reviews:
            identity=(review['sample_id'],review['sql_variant_key'])
            if identity in grouped_variants: continue
            grouped_variants.add(identity)
            row=by_id[review['sample_id']]
            audit=row['candidate_sql_audits'].get(review['sql_variant_key'],{})
            passed=all(audit.get(k) is True for k in ('correct','bird_style')) and audit.get('issues')==[]
            group=row['candidate_audits'].setdefault(review['candidate_key'],{
                'correct':False,'bird_style':False,'issues':['No SQL variant passed semantic review'],
                'approved_sql_variants':[],'rejected_sql_variants':[]})
            group['approved_sql_variants' if passed else 'rejected_sql_variants'].append(review['sql_variant_key'])
            if passed: group.update(correct=True,bird_style=True,issues=[],difficulty=audit.get('difficulty'))
        return rows


    def clarify_populations(self, rows):
        proposals = []
        for row in rows:
            check = population_check(row['database_path'], row.get('question',''), row['SQL'])
            if check.get('needs_clarification'):
                payload = {k:row.get(k) for k in ('question','evidence','SQL')}
                payload.update(schema=review_context(row), population_check=check)
                proposals.append(dict(row, clarify_task=CLARIFY_POPULATION + json.dumps(payload, ensure_ascii=False)))
        revised = self.stage('clarify_population', PromptedGenerator(self.teachers['question'],
            system_prompt='', user_prompt=''), proposals, input_key='clarify_task', output_key='clarify_response')
        replacements = {}
        for row in revised:
            try:
                value = parse_json_answer(row['clarify_response'])
                if not all(isinstance(value.get(k),str) for k in ('question','evidence')):
                    raise ValueError('Nontext population clarification')
                row.update(question=value['question'], evidence=value['evidence'])
                row.pop('clarify_task',None)
                replacements[row['sample_id']] = row
            except Exception as exc:
                self.reject(row,'clarify_population_format',str(exc))
        return [replacements.get(row['sample_id'],row) for row in rows]

    def review_reasoning(self, rows):
        # Review whole original blind traces separately. Failed traces are never
        # edited or spliced; select the shortest fully passing original trace.
        reviews, counts, candidates_by_id = [], {}, {}
        for row in rows:
            candidates = row.get('approved_cot_candidates') or [{'answer':row['cot_reasoning'],
                'SQL':row['SQL'],'response_index':0,'result_preview':row['result_preview'],
                'result_rows':row['result_rows']}]
            candidates_by_id[row['sample_id']] = candidates
            for candidate in candidates:
                key = (row['sample_id'],candidate['response_index'])
                try:
                    reasoning, sql = unpack_answer(candidate['answer'])
                    count_issues=(count_reasoning_issues(row['database_path'],reasoning,sql)+reasoning_issues(reasoning)
                        +declared_relationship_issues(row['database_path'],reasoning,sql)
                        +additional_semantic_issues(row['database_path'],row.get('question','')+'\n'+row.get('evidence',''),sql))
                    if count_issues: raise ValueError('; '.join(count_issues))
                    candidate_row = {**row,'SQL':sql}
                    payload = {k:row.get(k) for k in ('question','evidence','answer_fields')}
                    payload.update(SQL=sql,result_preview=candidate['result_preview'],result_rows=candidate['result_rows'],
                                   result_column_profiles=candidate.get('result_column_profiles') or
                                       result_column_profiles(execute(row['database_path'],sql)),
                                   schema=review_context(candidate_row),join_grain_facts=join_grain_facts(candidate_row),
                                   population_check=population_check(row['database_path'],row['question'],sql))
                    payload.update(calendar_boundary_facts=calendar_boundary_facts(row['database_path'],sql),
                                   zero_total_average_check=zero_total_average_check(row['database_path'],row['question'],row['evidence'],sql))
                    for docs,categories in ((1600,500),(1000,350),(600,250),(350,150),(0,0)):
                        payload['schema'] = review_context(candidate_row,documentation_budget=docs,category_budget=categories)
                        try:
                            segments = reasoning_segments(reasoning,payload,tokenizer())
                            candidate['review_context_budget'] = {'documentation_tokens':docs,'category_tokens':categories}
                            break
                        except ValueError as exc:
                            if 'review context leaves no room' not in str(exc) or docs==0: raise
                    counts[key] = len(segments)
                    for index,segment in enumerate(segments):
                        reviews.append(dict(segment,sample_id=row['sample_id'],segment_index=index,
                                            response_index=candidate['response_index']))
                except Exception as exc:
                    counts[key] = 0
                    # This is an alternative-level failure, not a dropped task.
                    candidate['review_error'] = str(exc)
        judged = self.stage('audit',PromptedGenerator(self.teachers['audit'],system_prompt='',user_prompt=''),
                            reviews,input_key='audit_task',output_key='audit_response')
        by_candidate = collections.defaultdict(list)
        for segment in judged:
            task = json.loads(segment['audit_task'].split('Candidate and diagnostics follow:\n',1)[1])
            try:
                audit = parse_json_answer(segment['audit_response'])
                audit = grounded_claim_audit(audit, task['reasoning_units'])
            except Exception as exc:
                audit = {'correct':False,'reasoning_valid':False,'bird_style':False,
                         'difficulty':'simple','issues':[str(exc)]}
            key = (segment['sample_id'],segment['response_index'])
            by_candidate[key].append({k:segment[k] for k in
                ('segment_index','start_token','end_token','prompt_tokens')} | {
                    'audit':audit, 'audit_version':2,
                    'audit_context_sha256':hashlib.sha256(json.dumps(task,sort_keys=True).encode()).hexdigest()})
        for row in rows:
            options, evidence = [], []
            for candidate in candidates_by_id[row['sample_id']]:
                key = (row['sample_id'],candidate['response_index'])
                children = sorted(by_candidate[key],key=lambda c:c['segment_index'])
                complete = bool(children) and len(children) == counts.get(key)
                audit = {flag:complete and all(c['audit'].get(flag) is True for c in children)
                         for flag in ('correct','reasoning_valid','bird_style')}
                audit['issues'] = [issue for c in children for issue in c['audit'].get('issues',[])]
                if not complete: audit['issues'].append(candidate.get('review_error','Incomplete reasoning segment review'))
                audit['difficulty'] = children[0]['audit'].get('difficulty') if children else None
                passed = all(audit[k] for k in ('correct','reasoning_valid','bird_style')) and audit['issues']==[]
                evidence.append({'response_index':candidate['response_index'],'passed':passed,'audit':audit,
                                 'review_context_budget':candidate.get('review_context_budget'),
                                 'answer_sha256':hashlib.sha256(candidate['answer'].encode()).hexdigest()})
                options.append((not passed,len(candidate['answer']),candidate['response_index'],candidate,children,audit))
            _,_,_,chosen,children,audit = min(options,key=lambda option:option[:3])
            row.update(SQL=chosen['SQL'],cot_reasoning=chosen['answer'],result_preview=chosen['result_preview'],
                       result_rows=chosen['result_rows'],reasoning_segment_audits=children,semantic_audit=audit,
                       reasoning_candidate_audits=evidence,structural_features=structural_features(chosen['SQL']))
            row['vote_evidence']['selected_response_index'] = chosen['response_index']
            row.pop('approved_cot_candidates',None)
        return rows

    def specify_tasks(self, rows):
        for row in rows:
            # The specification is inferred without any draft/candidate SQL.
            row['spec_task'] = TASK_SPECIFICATION + json.dumps(
                {key:row.get(key,'') for key in ('question','evidence')} |
                {'schema':row.get('raw_schema',row['schema'])},ensure_ascii=False)
        specified = self.stage('specification',PromptedGenerator(self.teachers['specification'],
            system_prompt='',user_prompt=''),rows,input_key='spec_task',output_key='spec_response')
        kept = []
        for row in specified:
            try:
                spec = parse_json_answer(row['spec_response'])
                fields = spec.get('answer_fields')
                if (spec.get('unambiguous') is not True or spec.get('issues') != [] or
                        not isinstance(fields,list) or not fields or
                        not all(isinstance(field,str) and field.strip() for field in fields)):
                    raise ValueError(json.dumps(spec,ensure_ascii=False))
                row.update(answer_fields=fields,task_specification=spec)
                row.pop('spec_task',None)
                kept.append(row)
            except Exception as exc:
                self.reject(row,'task_specification',str(exc))
        return kept

    def repair_evidence(self, rows):
        proposals = []
        for row in rows:
            if evidence_issues(row.get('evidence','')):
                payload = {k:row.get(k) for k in ('question','evidence','SQL')}
                payload['schema'] = review_context(row)
                proposals.append(dict(row,evidence_repair_task=REPAIR_EVIDENCE+json.dumps(payload,ensure_ascii=False)))
        repaired = self.stage('repair_evidence',PromptedGenerator(self.teachers['question'],system_prompt='',user_prompt=''),
                              proposals,input_key='evidence_repair_task',output_key='evidence_repair_response')
        replacements = {}
        for row in repaired:
            try:
                result = parse_json_answer(row['evidence_repair_response'])
                if not all(isinstance(result.get(k),str) for k in ('question','evidence')):
                    raise ValueError('Invalid evidence repair')
                if evidence_issues(result['evidence']): raise ValueError('Evidence still contains a solution recipe')
                row['evidence_repair_original'] = {k:row[k] for k in ('question','evidence')}
                row.update(question=result['question'],evidence=result['evidence'])
                row.pop('evidence_repair_task',None)
                replacements[row['sample_id']] = row
            except Exception as exc:
                row['evidence_repair_error'] = str(exc)
        return [replacements.get(row['sample_id'],row) for row in rows]

    def validate_draft(self, row):
        try:
            result = execute(row['database_path'], row['SQL'])
        except sqlite3.OperationalError as exc:
            if 'syntax error' not in str(exc): raise
            original = row['SQL']
            row['SQL'] = quote_draft_identifiers(original)
            result = execute(row['database_path'], row['SQL'])
            row['draft_syntax_repair'] = {'original_sql':original,'sqlite_error':str(exc),
                                          'repair':'Quote identifiers before reexecution'}
        if not result: raise ValueError('Empty SQL result')
        issues = fanout_issues(row['database_path'], row['SQL']) + temporal_issues(row['SQL'])
        issues.extend(calendar_boundary_issues(row['database_path'],row['SQL']))
        for fact in zero_total_average_facts(row['database_path'],row['SQL']):
            if fact.get('result_changed'):
                issues.append('Unrestricted average of per-entity totals silently omits '
                    f'{fact["omitted_no_fact_entities"]} zero-total {fact["dimension_table"]}. '
                    'Preserve all entities with LEFT JOIN and zero totals, or encode an intentional positive-fact cohort explicitly.')
        issues.extend(additional_semantic_issues(row['database_path'],row.get('generation_requirement',''),row['SQL']))
        if row.get('query_family') == 'retrieval':
            tree = sqlglot.parse_one(row['SQL'],read='sqlite')
            if tree.find(exp.AggFunc) or tree.find(exp.Group) or tree.find(exp.Having):
                issues.append('Requested retrieval task must retain individual records rather than aggregate groups')
        if issues: raise ValueError('; '.join(issues))

    def prepare_drafts(self, rows):
        kept, failed = [], []
        for row in rows:
            try:
                self.validate_draft(row)
                kept.append(row)
            except Exception as exc:
                row['draft_validation_attempts'] = [{'SQL':row['SQL'],'error':str(exc)}]
                payload = {k:row.get(k) for k in ('SQL','objective','target_difficulty','generation_requirement','query_family')}
                payload.update(validation_error=str(exc),schema=draft_context(row,[],tokenizer()),
                               observed_filter_values=repair_value_samples(row))
                row['draft_repair_task'] = DRAFT_REPAIR + json.dumps(payload,ensure_ascii=False)
                failed.append(row)
        repaired = self.stage('sql_repair',PromptedGenerator(self.teachers['sql'],system_prompt='',user_prompt=''),
                              failed,input_key='draft_repair_task',output_key='draft_repair_response')
        for row in repaired:
            try:
                row['SQL'] = parse_sql(row['draft_repair_response'])
                self.validate_draft(row)
                row['draft_validation_attempts'].append({'SQL':row['SQL'],'passed':True})
                row.pop('draft_repair_task',None)
                kept.append(row)
            except Exception as exc:
                self.reject(row,'sql_guard',str(exc))
        self.stages.append({'stage':'sql_guard','input':len(rows),'output':len(kept)})
        return kept

    def forward(self):
        rows = self.stage('sql', SQLGenerator(self.teachers['sql'], self.manager,
                          generate_num=len(self.seeds), prompt_template=SeedSQLPrompt(self.seeds)), self.seeds)
        kept = self.prepare_drafts([{**seed,**row} for seed,row in zip(self.seeds,rows)])
        rows = self.stage('execute', SQLExecutabilityFilter(self.manager), kept)
        rows = self.stage('question', Text2SQLQuestionGenerator(self.teachers['question'], self.embed,
                          self.manager, question_candidates_num=3,
                          prompt_template=BirdQuestionPrompt(self.seeds[0]['raw_schema'],
                          self.seeds[0]['column_metadata'], self.seeds[0]['database_values'],
                          self.seeds[0]['date_storage'])), rows)
        long_questions = [row for row in rows if isinstance(row.get('question'), str) and len(row['question'].split()) > 20]
        if long_questions:
            for row in long_questions:
                row['condense_task'] = CONDENSE_QUESTION + json.dumps({
                    'schema': review_context(row), 'question': row['question'],
                    'evidence': row.get('evidence', ''), 'SQL': row['SQL']}, ensure_ascii=False)
            shortened = self.stage('condense_question', PromptedGenerator(
                self.teachers['question'], system_prompt='', user_prompt=''), long_questions,
                input_key='condense_task', output_key='condense_response')
            replacements = {}
            for row in shortened:
                try:
                    value = parse_json_answer(row['condense_response'])
                    if not isinstance(value['question'], str) or not isinstance(value['evidence'], str):
                        raise ValueError('Nontext condensed question/evidence')
                    row.update(question=value['question'], evidence=value['evidence'])
                    row.pop('condense_task', None)
                    replacements[row['sample_id']] = row
                except Exception as exc: self.reject(row, 'condense_question', str(exc))
            rows = [replacements.get(row['sample_id'], row) for row in rows]
        rows = self.clarify_populations(rows)
        rows = self.repair_evidence(rows)
        concise = []
        for row in rows:
            question = row.get('question', '')
            evidence = row.get('evidence', '')
            if not isinstance(question, str) or not 5 <= len(question.split()) <= 55:
                self.reject(row, 'question_style', 'Missing question or length outside 5-55 words');continue
            if re.search(r'\b(hey|hello|could you please|can you help|I need|top 100)\b', question, re.I):
                self.reject(row, 'question_style', 'Chatty or artificial top-100 phrasing');continue
            scope_issues = question_scope_issues(question, row['SQL'])
            scope_issues.extend(population_check(row['database_path'], question, row['SQL'])['issues'])
            scope_issues.extend(calendar_boundary_issues(row['database_path'],row['SQL'],question))
            scope_issues.extend(zero_total_average_check(row['database_path'],question,evidence,row['SQL'])['issues'])
            if scope_issues:
                self.reject(row, 'question_scope', '; '.join(scope_issues));continue
            row['evidence'] = evidence if isinstance(evidence, str) else ''
            scope_issues_extra=additional_semantic_issues(row['database_path'],question+'\n'+row['evidence'],row['SQL'])
            if scope_issues_extra:
                self.reject(row,'question_scope','; '.join(scope_issues_extra));continue
            issues = evidence_issues(row['evidence']) + evidence_schema_issues(row['database_path'],row['evidence'])
            if issues:
                self.reject(row, 'question_style', '; '.join(issues));continue
            concise.append(row)
        rows = self.stage('correspondence', SQLiteCorrespondenceFilter(self.teachers['correspondence'],
                          self.manager, prompt_template=SQLiteCorrespondencePrompt(
                          self.seeds[0]['column_metadata'], self.seeds[0]['database_values'],
                          self.seeds[0]['date_storage'],schema=self.seeds[0]['raw_schema'])), concise)
        rows = self.specify_tasks(rows)
        task_fields = {(row['question'],row['evidence']):row['answer_fields'] for row in rows}
        rows = self.stage('prompt', Text2SQLPromptGenerator(self.manager,
                          prompt_template=CanonicalPrompt(self.seeds[0]['schema'],self.seeds[0]['database_values'],task_fields)), rows)
        rows = self.stage('cot', Text2SQLCoTGenerator(self.teachers['cot'], self.manager,
                          prompt_template=TransparentCoTPrompt(self.seeds[0]['schema'],self.seeds[0]['database_values'],task_fields), sampling_num=5), rows)
        rows = self.review_candidates(rows)
        rows = self.stage('vote', StrictCoTVote(self.manager), rows)
        rows = self.review_reasoning(rows)
        rows = self.stage('component_difficulty', SQLComponentClassifier(
                          difficulty_thresholds=[2, 4, 6], difficulty_labels=['easy', 'medium', 'hard', 'extra']), rows)
        accepted = []
        seen = set()
        for row in rows:
            try:
                audit = row['semantic_audit']
                if not all(audit.get(key) is True for key in ('correct', 'reasoning_valid', 'bird_style')):
                    raise ValueError(json.dumps(audit, ensure_ascii=False))
                if audit.get('issues') != [] or audit.get('difficulty') not in ('simple', 'moderate', 'challenging'):
                    raise ValueError('Unresolved audit issues or invalid difficulty')
                reasoning, sql = unpack_answer(row['cot_reasoning'])
                execute(row['database_path'], sql)
                key = sql_identity(sql,row['database_path'])
                if key in seen: raise ValueError('Duplicate SQL')
                seen.add(key)
                row.update(instruction=row['prompt'], input='', output=row['cot_reasoning'],
                           difficulty=audit['difficulty'], semantic_audit=audit,
                           cot_complete=True, answer_sql=sql)
                row.pop('audit_task', None)
                accepted.append(row)
            except Exception as exc: self.reject(row, 'semantic_audit', str(exc))
        atomic_json(self.directory / 'rejects.json', self.rejects)
        self.stages.append({'stage': 'accepted', 'input': len(rows), 'output': len(accepted)})
        atomic_json(self.directory / 'stages.json', self.stages)
        return accepted


def run(input_file: Path, output_dir: Path, limit: int = 20, workers: int = 4):
    output_dir.mkdir(parents=True, exist_ok=True)
    if (output_dir / 'status.json').exists():
        raise FileExistsError('Use a fresh output directory; prior trial evidence is immutable')
    if limit < 1 or workers < 1:
        raise ValueError('limit and workers must be positive')
    state = {'state': 'running', 'pid': os.getpid(), 'input_file': str(input_file),
             'output_file': str(output_dir / 'accepted.jsonl'), 'completed_databases': [], 'errors': [],
             'started_at': datetime.datetime.now(datetime.timezone.utc).isoformat()}
    sources = sorted(Path(__file__).parent.glob('*.py'))
    code_hash = hashlib.sha256(b''.join(p.read_bytes() for p in sources)).hexdigest()
    snapshot = output_dir / 'source_snapshot'
    snapshot.mkdir(exist_ok=True)
    for path in sources: (snapshot / path.name).write_bytes(path.read_bytes())
    seeds = []
    with input_file.open() as stream:
        for line in stream:
            if not line.strip(): continue
            row = json.loads(line)
            # The caller chooses the bounded input, not an arbitrary source-specific subset.
            # A 60/30/10 broad mix avoids making every prompt an elaborate nested query.
            levels = ('simple',) * 6 + ('moderate',) * 3 + ('challenging',)
            row.setdefault('target_difficulty', levels[(len(seeds) * 7 + len(seeds) // 10) % 10])
            if row['target_difficulty'] not in ('simple', 'moderate', 'challenging'):
                raise ValueError('Invalid requested target_difficulty')
            if row.get('query_family','any') not in ('any','retrieval'):
                raise ValueError('Invalid requested query_family')
            seeds.append(row)
            if len(seeds) >= limit: break
    seeds = enrich_seeds(seeds, input_file)
    groups = collections.defaultdict(list)
    for seed in seeds: groups[seed['db_id']].append(seed)
    state.update(input_rows=len(seeds), database_count=len(groups), code_sha256=code_hash,
                 source_sha256=hashlib.sha256(input_file.read_bytes()).hexdigest(),
                 release_status='unreviewed', accepted_rows=0)
    atomic_json(output_dir / 'status.json', state)
    accepted = []
    def work(db, group):
        trial = DatabaseTrial(group, output_dir / db)
        return db, trial.forward()
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {executor.submit(work, db, group): db for db, group in groups.items()}
        for future in concurrent.futures.as_completed(futures):
            db = futures[future]
            try:
                _, rows = future.result()
                accepted.extend(rows)
            except Exception as exc:
                state['errors'].append({'db_id': db, 'error': str(exc)})
                (output_dir / db / 'error.log').write_text(traceback.format_exc())
            state['completed_databases'].append(db)
            state['accepted_rows'] = len(accepted)
            temporary = output_dir / 'accepted.tmp'
            with temporary.open('w') as stream:
                for row in accepted: stream.write(json.dumps(row, ensure_ascii=False) + '\n')
            temporary.replace(output_dir / 'accepted.jsonl')
            atomic_json(output_dir / 'status.json', state)
            print(json.dumps({'database_finished': db, 'accepted_total': len(accepted), 'errors': len(state['errors'])}), flush=True)
    state['state'] = 'completed' if accepted and not state['errors'] else 'completed_with_errors' if state['errors'] else 'empty'
    service_errors = teacher_service_failures(output_dir)
    state['errors'].extend(service_errors)
    state['exhausted_teacher_calls'] = len(service_errors)
    if service_errors: state['state'] = 'completed_with_errors'
    state['finished_at'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    state['difficulty_distribution'] = dict(collections.Counter(row['difficulty'] for row in accepted))
    atomic_json(output_dir / 'status.json', state)
    return state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', default=os.getenv('DATAFLOW_INPUT'), required=not os.getenv('DATAFLOW_INPUT'))
    parser.add_argument('--output-dir', default=os.getenv('DATAFLOW_CACHE_DIR'), required=not os.getenv('DATAFLOW_CACHE_DIR'))
    parser.add_argument('--limit', type=int, default=20)
    parser.add_argument('--workers', type=int, default=4)
    args = parser.parse_args()
    state = run(Path(args.input).resolve(), Path(args.output_dir).resolve(), args.limit, args.workers)
    print(json.dumps(state), flush=True)
    if state['errors'] or not state['accepted_rows']: raise SystemExit(1)


if __name__ == '__main__':
    main()
