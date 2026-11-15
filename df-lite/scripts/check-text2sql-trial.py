"""Reexecute a frozen trial and inspect actual target formatting and provenance."""
import argparse
import collections
import hashlib
import json
import re
from pathlib import Path

from loopai.skills.ObtainerCLI.text2sql_pipeline.pipeline import atomic_json, read_jsonl, sql_variant_key
from loopai.skills.ObtainerCLI.text2sql_pipeline.serving import tokenizer
from loopai.skills.ObtainerCLI.text2sql_pipeline.serving import teacher_service_failures
from loopai.skills.ObtainerCLI.text2sql_pipeline.validation import (
    unpack_answer, execute, signature, has_order, fanout_issues, structural_features,
    population_check, question_scope_issues, sql_identity, result_key, temporal_issues, evidence_issues,
    complete_answer,
    projection_issues, split_completion, parse_sql, evidence_schema_issues,
    reasoning_issues,
    calendar_boundary_issues, zero_total_average_check,
)


def check(directory: Path, train_reference: Path | None):
    status = json.loads((directory / 'status.json').read_text())
    source_bytes = (directory / 'accepted.jsonl').read_bytes()
    rows = [json.loads(line) for line in source_bytes.decode().splitlines() if line.strip()]
    errors, row_checks = [], []
    selection_check = None
    if status.get('reviewed_selection'):
        try:
            manifest_bytes=(directory/'selection_manifest.json').read_bytes()
            selection=json.loads(manifest_bytes)
            original=Path(selection['source_accepted_file'])
            assert original.resolve()==Path(status['generation_directory']).resolve()/'accepted.jsonl'
            original_bytes=original.read_bytes()
            assert hashlib.sha256(original_bytes).hexdigest()==selection['source_accepted_sha256']
            decision_bytes=(directory/'reviewed_decisions.json').read_bytes()
            assert hashlib.sha256(decision_bytes).hexdigest()==selection['decisions_sha256']
            decisions=json.loads(decision_bytes)
            assert decisions['source_sha256']==selection['source_accepted_sha256']
            original_lines=[line for line in original_bytes.splitlines(keepends=True) if line.strip()]
            original_rows=[json.loads(line) for line in original_lines]
            by_id={d['sample_id']:d for d in decisions['decisions']}
            assert len(by_id)==len(decisions['decisions'])==len(original_rows)
            assert set(by_id)=={r['sample_id'] for r in original_rows}
            selected=[]
            for position,(row,line) in enumerate(zip(original_rows,original_lines),1):
                d=by_id[row['sample_id']]
                assert d['source_position']==position and d['output_sha256']==hashlib.sha256(row['output'].encode()).hexdigest()
                assert d['decision'] in ('keep','reject','uncertain')
                if d['decision']=='keep':selected.append(line if line.endswith(b'\n') else line+b'\n')
            assert source_bytes==b''.join(selected),'Reviewed selection rewrites or adds original records'
            assert selection['accepted_sha256']==hashlib.sha256(source_bytes).hexdigest()
            assert selection['kept_rows']==len(rows)==status['accepted_rows']
            assert selection['source_rows']==len(original_rows)
            assert selection['selected_sample_ids']==[row['sample_id'] for row in rows]
            assert status['difficulty_distribution']==dict(collections.Counter(
                row['difficulty'] for row in rows if row.get('difficulty'))), 'Stale post-selection difficulty distribution'
            selection_check={'passed':True,'manifest_sha256':hashlib.sha256(manifest_bytes).hexdigest(),
                             'source_accepted_sha256':selection['source_accepted_sha256'],
                             'source_rows':len(original_rows),'kept_rows':len(rows),
                             'rejected_rows':len(original_rows)-len(rows),'targets_rewritten':False}
        except Exception as exc:
            selection_check={'passed':False,'error':str(exc)}
            errors.append({'selection_error':str(exc)})
    actual_prompts = set()
    actual_answers = collections.defaultdict(lambda:collections.defaultdict(list))
    actual_reasoning_audits = collections.defaultdict(list)
    request_budget_errors = []
    cot_usage_totals = []
    stage_usage_totals = collections.defaultdict(list)
    request_stats = collections.Counter()
    http_status_counts = collections.Counter()
    legacy_calls = collections.defaultdict(list)
    for file in directory.glob('*/teacher_requests.jsonl'):
        for position, record in enumerate(read_jsonl(file),1):
            request_stats[record['stage'] + ('_ok' if record.get('ok') else '_failed')] += 1
            if 'http_status' in record: http_status_counts[str(record['http_status'])] += 1
            if not record.get('call_id'):
                identity = (str(file),record['stage'],json.dumps(record['messages'],sort_keys=True))
                legacy_calls[identity].append(record)
            allowed = 16384 if record['stage']=='cot' else 8192
            if record.get('context_tokens') != allowed:
                request_budget_errors.append(f'{file}:{position}: {record["stage"]} stage context is not{allowed}')
            usage = record.get('usage') or {}
            if isinstance(usage.get('prompt_tokens'),int) and isinstance(usage.get('completion_tokens'),int):
                total = usage['prompt_tokens']+usage['completion_tokens']
                stage_usage_totals[record['stage']].append(total)
                if total>allowed:
                    request_budget_errors.append(f'{file}:{position}: actual {record["stage"]} usage exceeds{allowed}')
            if record['stage'] == 'cot':
                task = record['messages'][-1]['content']
                actual_prompts.add(task)
                if record.get('context_tokens') != 16384 or record.get('thinking') is not True:
                    request_budget_errors.append(f'{file}:{position}: invalid answer context/thinking configuration')
                if 'prompt_tokens' in record and record['prompt_tokens'] + record['max_tokens'] + 32 > 16384:
                    request_budget_errors.append(f'{file}:{position}: configured answer budget exceeds16K')
                usage = record.get('usage') or {}
                if isinstance(usage.get('prompt_tokens'),int) and isinstance(usage.get('completion_tokens'),int):
                    total = usage['prompt_tokens'] + usage['completion_tokens']
                    cot_usage_totals.append(total)
                    if total > 16384:
                        request_budget_errors.append(f'{file}:{position}: actual answer usage exceeds16K')
                if record.get('ok'):
                    try:
                        # Provenance reconstruction must not apply semantic rules
                        # that were introduced after this frozen generation run.
                        raw_reasoning,raw_final = split_completion(record['response'],record['finish_reason'])
                        assert raw_reasoning, 'Missing original required thinking'
                        answer = f'<think>\n{raw_reasoning}\n</think>\n```sql\n{parse_sql(raw_final)}\n```'
                        actual_answers[task][answer].append({'file':str(file),'line':position,'usage':usage})
                    except Exception as exc:
                        request_budget_errors.append(f'{file}:{position}: successful CoT cannot reconstruct: {exc}')
            elif record['stage']=='audit' and record.get('ok'):
                try:
                    context_text=record['messages'][-1]['content'].split('Candidate and diagnostics follow:\n',1)[1]
                    context,_=json.JSONDecoder().raw_decode(context_text)
                    _,answer=split_completion(record['response'],record['finish_reason'])
                    answer=re.sub(r'^```(?:json)?\s*|\s*```$', '', answer.strip(), flags=re.I)
                    key=hashlib.sha256(json.dumps(context,sort_keys=True).encode()).hexdigest()
                    actual_reasoning_audits[(file.parent.name,key)].append((context,json.loads(answer)))
                except Exception as exc:
                    request_budget_errors.append(f'{file}:{position}: successful reasoning audit cannot reconstruct: {exc}')
    errors.extend({'request_error':error} for error in request_budget_errors)
    service_failures = teacher_service_failures(directory)
    for (file,stage,_),attempts in legacy_calls.items():
        if not any(r.get('ok') for r in attempts) and any(r.get('http_status',0)>=400 for r in attempts):
            service_failures.append({'file':file,'stage':stage,'attempts':len(attempts),
                                     'error':'Legacy request group exhausted with HTTP errors'})
    errors.extend({'service_error':failure} for failure in service_failures)
    question_lengths, reasoning_lengths, target_lengths = [], [], []
    feature_counts = collections.Counter()
    seen = set()
    for row in rows:
        sample = {'sample_id': row['sample_id'], 'db_id': row['db_id'], 'errors': []}
        try:
            assert all(isinstance(row[k], str) for k in ('instruction', 'input', 'output'))
            assert row['input'] == '' and row.get('split') == 'train'
            assert row.get('metadata_sources'), 'Missing authoritative column meanings'
            assert row['instruction'] in actual_prompts, 'Training task differs from actual CoT-generation input'
            raw_sources = actual_answers[row['instruction']].get(row['output'],[])
            assert raw_sources, 'Training answer is not the complete original response for its canonical task'
            if 'selected_response_index' in row.get('vote_evidence',{}):
                selected_index = row['vote_evidence']['selected_response_index']
                assert row['cot_responses'][selected_index] == row['output'], 'Selected trace was rewritten or mismatched'
                if 'reasoning_candidate_audits' in row:
                    selected_audit = next(a for a in row['reasoning_candidate_audits'] if a['response_index']==selected_index)
                    assert selected_audit['passed'] is True
                    assert selected_audit['answer_sha256'] == hashlib.sha256(row['output'].encode()).hexdigest()
            assert row['reference_sql'] not in row['instruction'], 'Reference query leaked into final generation'
            reasoning, sql = unpack_answer(row['output'])
            try:
                complete_answer({'reasoning':reasoning,'content':sql},'stop')
            except ValueError as exc:
                raise ValueError(f'Selected original trace violates current content policy: {exc}') from exc
            assert not reasoning_issues(reasoning),reasoning_issues(reasoning)
            assert sql == row['answer_sql'] == row['SQL']
            assert not fanout_issues(row['database_path'], sql)
            coverage = population_check(row['database_path'], row['question'], sql)
            assert not coverage['issues'], coverage['issues']
            assert not question_scope_issues(row['question'], sql)
            assert not temporal_issues(sql), temporal_issues(sql)
            assert not calendar_boundary_issues(row['database_path'],sql,row['question'])
            assert not zero_total_average_check(row['database_path'],row['question'],row['evidence'],sql)['issues']
            assert not evidence_issues(row['evidence']), evidence_issues(row['evidence'])
            assert not evidence_schema_issues(row['database_path'],row['evidence'])
            if 'answer_fields' in row:
                assert not projection_issues(sql,row['answer_fields'])
                assert row['task_specification']['unambiguous'] is True and row['task_specification']['issues'] == []
            identity = (row['db_id'], sql_identity(sql,row['database_path']))
            assert identity not in seen, 'Alias-equivalent duplicate task'
            seen.add(identity)
            answer_rows = execute(row['database_path'], sql)
            reference_rows = execute(row['database_path'], row['reference_sql'])
            assert answer_rows
            ordered = has_order(row['reference_sql'])
            key = (result_key(answer_rows, ordered) if row['vote_evidence'].get('result_key_version') == 2 else
                   hashlib.sha256(repr(signature(answer_rows, ordered)).encode()).hexdigest())
            assert row['vote_evidence']['selected_result_key'] == key
            assert row['vote_evidence']['selected_matching_votes'] >= 2
            assert row['vote_evidence']['semantically_approved_result_groups'] == 1
            audit = row['candidate_audits'][key]
            assert all(audit[k] is True for k in ('correct', 'bird_style')) and audit['issues'] == []
            if 'candidate_sql_audits' in row:
                variant=row['candidate_sql_audits'][sql_variant_key(sql,row['database_path'])]
                assert all(variant.get(k) is True for k in ('correct','bird_style')) and variant['issues']==[]
            reproduced_votes = 0
            for candidate in row['cot_responses']:
                try:
                    candidate_reasoning, candidate_sql = unpack_answer(candidate)
                    if 'candidate_sql_audits' in row:
                        variant=row['candidate_sql_audits'].get(sql_variant_key(candidate_sql,row['database_path']),{})
                        if not all(variant.get(k) is True for k in ('correct','bird_style')) or variant.get('issues')!=[]:continue
                    if (not reasoning_issues(candidate_reasoning) and not fanout_issues(row['database_path'], candidate_sql) and
                            not population_check(row['database_path'], row['question'], candidate_sql)['issues'] and
                            signature(execute(row['database_path'], candidate_sql), ordered) == signature(answer_rows, ordered)):
                        reproduced_votes += 1
                except Exception:
                    pass
            assert reproduced_votes >= 2, 'Cannot reproduce independent complete-answer quorum'
            assert all(row['semantic_audit'][k] is True for k in ('correct', 'reasoning_valid', 'bird_style'))
            assert row['semantic_audit']['issues'] == []
            if 'reasoning_segment_audits' in row:
                parts = sorted(row['reasoning_segment_audits'], key=lambda p:p['segment_index'])
                length = len(tokenizer().encode(reasoning, add_special_tokens=False))
                assert parts and parts[0]['start_token'] == 0 and parts[-1]['end_token'] == length
                end = 0
                original_tokens=tokenizer().encode(reasoning,add_special_tokens=False)
                for part in parts:
                    assert part['start_token'] <= end and part['end_token'] > end, 'Gap or stalled reasoning review'
                    assert part['prompt_tokens'] <= 6000
                    assert all(part['audit'][k] is True for k in ('correct','reasoning_valid','bird_style'))
                    assert part['audit']['issues'] == []
                    if part.get('audit_version')==2:
                        from loopai.skills.ObtainerCLI.text2sql_pipeline.audit import reasoning_units,grounded_claim_audit
                        units=reasoning_units(tokenizer().decode(original_tokens[part['start_token']:part['end_token']]))
                        claims=part['audit']['claim_checks']
                        assert grounded_claim_audit(part['audit'],units)==part['audit']
                        assert len(claims)==len(units) and {c['source_id'] for c in claims}=={u['id'] for u in units}
                        audits=actual_reasoning_audits.get((row['db_id'],part['audit_context_sha256']),[])
                        matches=[]
                        for context,raw_audit in audits:
                            if (context.get('reasoning_units')!=units or context.get('segment_start_token')!=part['start_token'] or
                                context.get('segment_end_token')!=part['end_token'] or context.get('question')!=row['question'] or
                                context.get('evidence')!=row['evidence']):continue
                            matches.append(grounded_claim_audit(raw_audit,units)==part['audit'])
                        assert any(matches),'Source-unit audit does not reproduce from its original successful API response'
                    end = part['end_token']
            assert not re.search(r'\[(?:QUESTION|EXPLANATION|EXTERNAL-KNOWLEDGE)-(?:START|END)\]', row['output'])
            tokens = len(tokenizer().apply_chat_template([
                {'role': 'user', 'content': row['instruction']},
                {'role': 'assistant', 'content': row['output']}], tokenize=True))
            assert tokens <= 16384, f'Training sequence too long: {tokens}'
            for source in row['metadata_sources']:
                assert hashlib.sha256(Path(source['path']).read_bytes()).hexdigest() == source['sha256']
            question_lengths.append(len(row['question'].split()))
            reasoning_lengths.append(len(tokenizer().encode(reasoning)))
            target_lengths.append(tokens)
            features = structural_features(sql)
            for key, value in features.items(): feature_counts[key + '_present'] += bool(value > (1 if key == 'selects' else 0))
            sample.update(execution_rows=len(answer_rows), cot_tokens=reasoning_lengths[-1], training_tokens=tokens,
                          question_words=question_lengths[-1], features=features, population_check=coverage,
                          matches_synthetic_draft=signature(answer_rows, ordered) == signature(reference_rows, ordered),
                          reproduced_votes=reproduced_votes, raw_response_sources=raw_sources)
        except Exception as exc:
            sample['errors'].append(str(exc))
            errors.append({'sample_id': row['sample_id'], 'error': str(exc)})
        row_checks.append(sample)
    stages = collections.Counter()
    reject_counts = collections.Counter()
    for file in directory.glob('*/stages.json'):
        for stage in json.loads(file.read_text()): stages[stage['stage']] += stage['output']
    for file in directory.glob('*/rejects.json'):
        for row in json.loads(file.read_text()): reject_counts[row['stage']] += 1
    for file in directory.glob('*/vote_decisions.json'):
        for row in json.loads(file.read_text()):
            if not row['accepted']: reject_counts['vote_no_majority'] += 1
    for file in directory.glob('*/correspondence_decisions.json'):
        for row in json.loads(file.read_text()):
            if not row['accepted']:
                reject_counts['correspondence_' + ('semantic_no' if row.get('parse_status') == 'valid' else 'invalid_format')] += 1
    def distribution(values):
        values = sorted(values)
        return {'min': min(values), 'median': values[len(values)//2],
                'max': max(values), 'mean': sum(values)/len(values)} if values else {}
    database_checks = []
    for parent in (Path(status['input_file']).parent,*list(Path(status['input_file']).parents)[:3]):
        manifest = parent/'database_manifest.json'
        if not manifest.exists(): continue
        for record in json.loads(manifest.read_text()):
            if record['db_id'] not in status['completed_databases']: continue
            digest = hashlib.sha256()
            with Path(record['database_path']).open('rb') as stream:
                for chunk in iter(lambda:stream.read(1024*1024),b''): digest.update(chunk)
            matched = digest.hexdigest()==record['database_sha256']
            database_checks.append({'db_id':record['db_id'],'matches_manifest':matched,'sha256':digest.hexdigest()})
            if not matched: errors.append({'db_id':record['db_id'],'error':'Isolated database changed since provenance manifest'})
        break
    report = {'trial_state': status['state'], 'input_rows': status['input_rows'], 'accepted_rows': len(rows),
              'reviewed_selection':selection_check,
              'accepted_sha256': hashlib.sha256(source_bytes).hexdigest(),
              'source_databases': status['database_count'], 'output_databases': dict(collections.Counter(row['db_id'] for row in rows)),
              'stage_outputs': dict(stages), 'rejection_counts': dict(reject_counts),
              'request_counts': dict(request_stats), 'errors': errors, 'row_checks': row_checks,
              'http_status_counts':dict(http_status_counts),'exhausted_service_calls':service_failures,
              'question_words': distribution(question_lengths), 'cot_tokens': distribution(reasoning_lengths),
              'training_tokens': distribution(target_lengths), 'structural_features': dict(feature_counts),
              'actual_cot_request_total_tokens':distribution(cot_usage_totals),
              'actual_request_total_tokens_by_stage':{stage:distribution(values) for stage,values in stage_usage_totals.items()},
              'database_hash_checks':database_checks,
              'request_budget_errors':request_budget_errors,
              'semantic_difficulty_labels': dict(collections.Counter(row['difficulty'] for row in rows)),
              'coverage_limit': 'Automated execution and semantic checks do not replace independent review; semantic labels are not official BIRD difficulty labels.'}
    from loopai.skills.ObtainerCLI.text2sql_pipeline import validation as validation_module
    report['validation_code_sha256'] = hashlib.sha256(Path(validation_module.__file__).read_bytes()).hexdigest()
    report['verification_script_sha256'] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    if train_reference:
        questions = set()
        lengths = []
        for row in read_jsonl(train_reference):
            match = re.search(r'\nQuestion:\s*(.*?)\nEvidence:', row['instruction'], re.S)
            if match:
                q = match.group(1).strip();questions.add(re.sub(r'\W+', ' ', q.lower()).strip());lengths.append(len(q.split()))
        report['bird_train_question_words'] = distribution(lengths)
        report['exact_train_question_matches'] = [row['sample_id'] for row in rows
            if re.sub(r'\W+', ' ', row['question'].lower()).strip() in questions]
    snapshot = directory / 'source_snapshot'
    if snapshot.exists():
        report['code_snapshot_matches'] = hashlib.sha256(b''.join(p.read_bytes() for p in sorted(snapshot.glob('*.py')))).hexdigest() == status['code_sha256']
    import loopai.skills.ObtainerCLI.text2sql_pipeline.pipeline as pipeline_module
    report['validator_code_sha256'] = hashlib.sha256(b''.join(p.read_bytes() for p in sorted(Path(pipeline_module.__file__).parent.glob('*.py')))).hexdigest()
    report['generation_code_sha256'] = status['code_sha256']
    report['validation_matches_generation_code'] = report['validator_code_sha256']==status['code_sha256']
    report['passed'] = bool(rows) and not errors and status['state'] == 'completed' and report.get('code_snapshot_matches', False)
    atomic_json(directory / 'verification.json', report)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--train-reference', type=Path)
    args = parser.parse_args()
    report = check(args.directory.resolve(), args.train_reference)
    print(json.dumps({k: v for k, v in report.items() if k != 'row_checks'}, ensure_ascii=False, indent=2))
    raise SystemExit(0 if report['passed'] else 1)
