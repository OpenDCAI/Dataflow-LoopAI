"""Regenerate 6K Text2SQL examples without reasoning, using the existing teacher API."""
from __future__ import annotations

import argparse
import collections
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import time
import traceback

from dataflow.operators.core_text import PromptedGenerator
from ..operators import SQLExecutionEquivalenceFilter, query_tree
from ..pipeline import memory_storage, sha256_file, write_json, write_jsonl
from ..serving import prompt, recover_request_log
from ..sources import records
from .serving import CONTEXT, MARGIN, MAX_TOKENS, SYSTEM, Teacher, direct_answer, input_tokens, messages_for

PROJECT = Path(__file__).resolve().parents[5]
SOURCES = PROJECT/'outputs/text2sql_three_sources'
DEFAULT_OUTPUT = SOURCES/'nonthinking_qwen32b_4k_6k_20261105'
FIELDS = ('id','source','question','evidence','schema','answer')


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def code_hashes():
    files = sorted(Path(__file__).parent.glob('*.py')) + sorted(Path(__file__).parent.parent.glob('*.py'))
    return {str(p.relative_to(PROJECT)):sha256_file(p) for p in files}


def task_key(row):
    return str(Path(row['database_path']).resolve()),' '.join(row['question'].split()).casefold()


def extract_sql(answer):
    if not isinstance(answer,str) or any(t in answer.lower() for t in ['<think','</think']):
        raise ValueError('Thinking tags are forbidden in the non-thinking dataset')
    text = answer.strip()
    if '```' in text:
        if text.count('```') != 2:
            raise ValueError('Expected exactly one SQL code block')
        match = re.fullmatch(r'```sql[ \t]*\r?\n([\s\S]*?)\r?\n```',text,re.I)
        if not match:
            raise ValueError('Expected exactly one SQL block and no explanation')
        text = match[1].strip()
    query_tree(text)
    return text


def status(output,stage,**extra):
    write_json(output/'status.json',dict(status=stage,updated_at=now(),pid=os.getpid(),
               host=os.uname().nodename,thinking=False,max_generation_tokens=MAX_TOKENS,**extra))


def prepare(output):
    directory = output/'prepared'
    mf = directory/'manifest.json'
    if mf.exists():
        manifest = json.loads(mf.read_text())
        if manifest['code_sha256'] != code_hashes():
            raise ValueError('Prepared pipeline code changed; use a new output directory')
        assert sha256_file(directory/'candidates.jsonl') == manifest['candidate_sha256']
        for name,sha in manifest['input_files'].items():
            assert sha256_file(name) == sha, 'Frozen preparation input changed: '+name
        return list(records(directory/'candidates.jsonl')),manifest
    status(output,'preparing',target=6000)
    original = SOURCES/'round2_6k/validated_6k'
    inputs = [original/'final.jsonl',original/'final.lineage.jsonl',original/'validation_report.json']
    report = json.loads((original/'validation_report.json').read_text())
    if sha256_file(original/'final.jsonl') != report['files']['final.jsonl']:
        raise ValueError('Original validated 6K dataset changed')
    old_final = list(records(original/'final.jsonl'))
    assert len(old_final) == 6000
    pool,by_id,databases = [],{},{}
    for prepared in [SOURCES/'prepared',SOURCES/'round2_6k/prepared']:
        manifest = json.loads((prepared/'manifest.json').read_text())
        candidates = prepared/'candidates.jsonl'
        assert sha256_file(candidates) == manifest['candidate_sha256']
        inputs.extend([prepared/'manifest.json',candidates])
        for db in manifest['database_files']:
            if db['path'] in databases and databases[db['path']]['sha256'] != db['sha256']:
                raise ValueError('Conflicting source database hashes')
            databases[db['path']] = db
        for row in records(candidates):
            if row['id'] in by_id:
                raise ValueError('Duplicate source candidate ID')
            by_id[row['id']] = row
            pool.append(row)
    primary = []
    for old in old_final:
        row = by_id[old['id']]
        assert all(old[k] == row[k] for k in ['id','source','question','evidence','schema'])
        primary.append(row)
    primary_ids = {r['id'] for r in primary}
    queue = primary+[r for r in pool if r['id'] not in primary_ids]
    # Evaluation questions are used only for exclusion, never in teacher messages.
    devroot = PROJECT/'outputs/sft1076_zip_fullparam_2gpu_3ep_repro_20261104/data'
    excluded_questions = set()
    for name in ['bird_dev_original_gold.json','bird_dev_20251106_gold.json']:
        path = devroot/name
        inputs.append(path)
        for row in json.loads(path.read_text()):
            excluded_questions.add(' '.join(row['question'].split()).casefold())
    accepted,rejected,tasks = [],[],set()
    for index,row in enumerate(queue):
        key = task_key(row)
        reason = None
        if key in tasks:
            reason = 'duplicate_database_question'
        elif ' '.join(row['question'].split()).casefold() in excluded_questions:
            reason = 'bird_dev_question_exclusion'
        elif row['source'] in ['bird','sqale'] and row['metadata'].get('split') != 'train':
            reason = 'not_publisher_train_split'
        if reason is None:
            text = prompt(row)
            size = input_tokens(text)
            if size + MAX_TOKENS + MARGIN > CONTEXT:
                reason = 'cannot_reserve_full_4096_generation_tokens'
        if reason:
            rejected.append(dict(id=row['id'],source=row['source'],reason=reason))
        else:
            clone = dict(row,prompt=text,prompt_tokens=size,
                         regeneration_primary=row['id'] in primary_ids)
            accepted.append(clone)
            tasks.add(key)
        if (index+1)%500 == 0:
            status(output,'preparing',scanned=index+1,total_candidates=len(queue),eligible=len(accepted))
            print('Prepared',index+1,'/',len(queue),flush=True)
    if len(accepted) < 6000:
        raise ValueError('Not enough eligible tasks for 6K regeneration')
    used = {r['database_path'] for r in accepted}
    for i,name in enumerate(sorted(used)):
        assert sha256_file(name) == databases[name]['sha256'], 'Source database changed: '+name
        if (i+1)%500 == 0:
            status(output,'verifying_databases',verified=i+1,total=len(used))
    directory.mkdir(parents=True,exist_ok=True)
    write_jsonl(directory/'candidates.jsonl',accepted)
    write_jsonl(directory/'rejected.jsonl',rejected)
    manifest = dict(candidate_sha256=sha256_file(directory/'candidates.jsonl'),
        input_files={str(p):sha256_file(p) for p in inputs},code_sha256=code_hashes(),
        original_final_sha256=sha256_file(original/'final.jsonl'),
        total_candidates=len(queue),eligible=len(accepted),
        primary_eligible=sum(r['regeneration_primary'] for r in accepted),
        by_source=dict(collections.Counter(r['source'] for r in accepted)),
        database_files=[databases[p] for p in sorted(used)],
        config=json.loads((SOURCES/'config.json').read_text()),
        context_tokens=CONTEXT,max_generation_tokens=MAX_TOKENS,thinking=False,
        system_prompt=SYSTEM,created_at=now(),
        policy='Regenerate original 6K tasks first, then replenish from unchanged source candidates; no old answers reused')
    write_json(mf,manifest)
    return accepted,manifest


def checker_for(manifest):
    config = manifest['config']
    return SQLExecutionEquivalenceFilter(extension=config.get('spatialite_extension'),
        timeout=config.get('sql_timeout',10),max_rows=config.get('max_result_rows',50000))


def generated_outcome(row,teacher,checker):
    source = dict(row)
    try:
        source['generated_sql'] = extract_sql(row['answer'])
        source['extraction_error'] = ''
    except Exception as exc:
        source['generated_sql'] = ''
        source['extraction_error'] = str(exc)
    verdict = checker.check(source)
    key = teacher.request_hash(row['prompt'])
    request = teacher.successful_requests.get(key)
    if verdict['equivalent'] and (request is None or direct_answer(request['message'],request['finish_reason']) != row['answer']):
        raise ValueError('An accepted answer lacks its exact non-thinking teacher response')
    return dict(id=row['id'],source=row['source'],answer=row['answer'],
        generated_sql=source['generated_sql'],accepted=bool(verdict['equivalent']),verdict=verdict,
        request_sha256=key,prompt_sha256=digest(row['prompt']))


def final_row(row,result):
    return {k:(result['answer'] if k=='answer' else row[k]) for k in FIELDS}


def independent_audit(selected,by_id,completed,output,manifest,target):
    path = output/'independent_execution_audit.jsonl'
    audit = {r['id']:r for r in recover_request_log(path)} if path.exists() else {}
    pending = []
    for ident in selected:
        signature = digest(json.dumps(final_row(by_id[ident],completed[ident]),sort_keys=True))
        if ident in audit:
            assert audit[ident]['row_sha256'] == signature
        else:
            pending.append((ident,signature))
    checker = checker_for(manifest)
    def check(item):
        ident,signature = item
        row = dict(by_id[ident],answer=completed[ident]['answer'],
                   generated_sql=extract_sql(completed[ident]['answer']),extraction_error='')
        verdict = checker.check(row)
        return dict(id=ident,row_sha256=signature,accepted=bool(verdict['equivalent']),
                    verdict=verdict,checked_at=now())
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(check,item) for item in pending]
        for i,future in enumerate(as_completed(futures),1):
            result = future.result()
            with path.open('a') as stream:
                stream.write(json.dumps(result,ensure_ascii=False)+'\n')
                stream.flush()
                os.fsync(stream.fileno())
            audit[result['id']] = result
            if i%32 == 0 or i==len(pending):
                status(output,'independent_audit',target=target,selected=len(selected),
                       audit_completed=len(audit),audit_pending=len(pending)-i,
                       audit_failures=sum(not r['accepted'] for r in audit.values()))
    return audit


def export(rows,completed,output,excluded,target,stage,**extra):
    selected = [r['id'] for r in rows if r['id'] in completed and completed[r['id']]['accepted'] and r['id'] not in excluded][:target]
    by_id = {r['id']:r for r in rows}
    write_jsonl(output/'partial.jsonl',[final_row(by_id[i],completed[i]) for i in selected])
    status(output,stage,target=target,completed_candidates=len(completed),kept=len(selected),
           rejected=sum(not r['accepted'] for r in completed.values()),
           independent_audit_exclusions=len(excluded),
           kept_by_source=dict(collections.Counter(by_id[i]['source'] for i in selected)),**extra)
    return selected


def validate_and_deliver(selected,by_id,completed,audit,teacher,output,manifest,identity):
    final,links = [],[]
    for ident in selected:
        row,result = by_id[ident],completed[ident]
        request = teacher.successful_requests[result['request_sha256']]
        assert request['api_url'] in teacher.api_urls
        assert request['messages'] == messages_for(prompt(row))
        assert request['enable_thinking'] is False and request['max_tokens'] == MAX_TOKENS
        assert request['chat_template_kwargs'] == {'enable_thinking':False}
        assert direct_answer(request['message'],request['finish_reason']) == result['answer']
        assert extract_sql(result['answer']) == result['generated_sql']
        assert result['verdict']['equivalent'] and audit[ident]['accepted']
        final.append(final_row(row,result))
        links.append(dict(result,source_id=row['source_id'],database_path=row['database_path'],
            metadata=row['metadata'],reference_sql=row['reference_sql'],
            regenerated_from_original_6k=row['regeneration_primary'],
            independent_verdict=audit[ident]['verdict']))
    assert len(final) == len(set(r['id'] for r in final)) == identity['target']
    assert len({task_key(by_id[r['id']]) for r in final}) == len(final)
    selected_databases = {by_id[i]['database_path'] for i in selected}
    for db in manifest['database_files']:
        if db['path'] in selected_databases:
            assert sha256_file(db['path']) == db['sha256'], 'Database changed during generation'
    # The original dataset and candidate inputs must remain unchanged.
    for path,sha in manifest['input_files'].items():
        assert sha256_file(path) == sha
    write_jsonl(output/'final.jsonl',final)
    write_jsonl(output/'final.lineage.jsonl',links)
    write_jsonl(output/'train_sft.jsonl',[
        dict(id=r['id'],source=r['source'],messages=messages_for(prompt(r))+[
            {'role':'assistant','content':r['answer']}]) for r in final])
    write_json(output/'training_format.json',dict(chat_template_kwargs={'enable_thinking':False},
        assistant_answer='Native SQL answer only; no reasoning or think tags',
        prompt_fields=['question','evidence','schema'],reference_sql_in_prompt=False))
    report = dict(status='passed',final_count=len(final),
        by_source=dict(collections.Counter(r['source'] for r in final)),
        original_6k_questions_regenerated=sum(by_id[i]['regeneration_primary'] for i in selected),
        reserve_questions_used=sum(not by_id[i]['regeneration_primary'] for i in selected),
        all_answers_fresh_nonthinking_teacher_responses=True,thinking=False,
        max_generation_tokens=MAX_TOKENS,total_context_tokens=CONTEXT,
        complete_stop_response_required=True,sql_workers=2,
        sql_timeout=manifest['config'].get('sql_timeout',10),
        max_result_rows=manifest['config'].get('max_result_rows',50000),
        require_nonempty_result=True,preserve_result_multiplicity_and_projection_order=True,
        sqale_publisher_result_agreement_required=True,
        original_question_evidence_schema_preserved=True,teacher_received_no_reference_sql=True,
        independent_execution_checks_passed=len(final),
        independent_execution_failures_excluded=sum(not a['accepted'] for a in audit.values()),
        original_inputs_unchanged=True,source_database_hashes_unchanged=True,
        files={name:sha256_file(output/name) for name in ['final.jsonl','final.lineage.jsonl','train_sft.jsonl','independent_execution_audit.jsonl']},
        teacher=identity['teacher'],code_sha256=code_hashes(),finished_at=now(),
        limitations=['Execution equivalence is measured on the original database, not every possible database.'])
    write_json(output/'validation_report.json',report)
    write_json(output/'delivery.json',dict(status='complete',final_count=len(final),
        final=str(output/'final.jsonl'),sft=str(output/'train_sft.jsonl'),
        final_sha256=report['files']['final.jsonl'],validation_report=str(output/'validation_report.json')))
    status(output,'complete',target=len(final),kept=len(final),completed_candidates=len(completed),
        kept_by_source=report['by_source'],final_sha256=report['files']['final.jsonl'])
    return report


def run(output,args):
    rows,manifest = prepare(output)
    if args.prepare_only:
        status(output,'prepared',eligible=len(rows),primary_eligible=manifest['primary_eligible'])
        return
    target = args.target
    if args.smoke:
        counts = collections.Counter()
        smoke_rows = []
        for row in rows:
            if counts[row['source']] < 2:
                smoke_rows.append(row)
                counts[row['source']] += 1
        rows = smoke_rows
        assert len(rows) == 6
        target = 6
    teacher = Teacher(output/'requests',max_workers=args.concurrency)
    identity = dict(target=target,batch_size=args.batch_size,smoke=args.smoke,
        candidate_sha256=manifest['candidate_sha256'],code_sha256=code_hashes(),
        system_prompt=SYSTEM,thinking=False,max_generation_tokens=MAX_TOKENS,
        context_tokens=CONTEXT,teacher=dict(model=teacher.model_name,url=teacher.api_url,
            urls=teacher.api_urls,
            configs=teacher.configs,max_workers=teacher.max_workers),
        policy='No answer repair or semantic reroll; only transport failures retry')
    identity_path = output/'run_identity.json'
    if identity_path.exists() and json.loads(identity_path.read_text()) != identity:
        raise ValueError('Run settings or source code changed; choose a new output directory')
    write_json(identity_path,identity)
    by_id = {r['id']:r for r in rows}
    completed = {}
    for file in sorted((output/'batches').glob('*.json')):
        batch = json.loads(file.read_text())
        start = batch['start']
        assert batch['ids'] == [r['id'] for r in rows[start:start+args.batch_size]]
        assert [r['id'] for r in batch['rows']] == batch['ids']
        completed.update({r['id']:r for r in batch['rows']})
    audit_path = output/'independent_execution_audit.jsonl'
    audit = {r['id']:r for r in recover_request_log(audit_path)} if audit_path.exists() else {}
    excluded = {i for i,r in audit.items() if not r['accepted']}
    checker = checker_for(manifest)
    generator = PromptedGenerator(teacher,system_prompt=SYSTEM)
    def select_and_audit():
        nonlocal audit,excluded
        while True:
            selected = export(rows,completed,output,excluded,target,'running')
            if len(selected) < target:
                return None
            audit = independent_audit(selected,by_id,completed,output,manifest,target)
            excluded = {i for i,r in audit.items() if not r['accepted']}
            if all(audit[i]['accepted'] for i in selected):
                return validate_and_deliver(selected,by_id,completed,audit,teacher,output,manifest,identity)
    report = select_and_audit()
    if report:
        return report
    for start in range(0,len(rows),args.batch_size):
        batch = rows[start:start+args.batch_size]
        if all(r['id'] in completed for r in batch):
            continue
        if any(r['id'] in completed for r in batch):
            raise ValueError('Partial committed batch')
        export(rows,completed,output,excluded,target,'generating',
            current_batch_start=start,current_batch_size=len(batch),available_candidates=len(rows))
        directory = output/'batches'/f'{start:06d}'
        cache = directory/'generated.jsonl'
        if cache.exists():
            generated = list(records(cache))
            assert [r['id'] for r in generated] == [r['id'] for r in batch]
        else:
            storage = memory_storage(batch)
            generator.run(storage=storage,input_key='prompt',output_key='answer')
            generated = storage.read('dataframe').to_dict('records')
            write_jsonl(cache,generated)
        status(output,'execution_validation',target=target,completed_candidates=len(completed),current_batch_start=start)
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda row:generated_outcome(row,teacher,checker),generated))
        write_json(output/'batches'/f'{start:06d}.json',
                   dict(start=start,ids=[r['id'] for r in batch],rows=outcomes))
        completed.update({r['id']:r for r in outcomes})
        print('Completed',len(completed),'accepted',sum(r['accepted'] for r in completed.values()),flush=True)
        report = select_and_audit()
        if report:
            return report
    raise ValueError('Candidate pool exhausted before reaching the independently verified target')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=DEFAULT_OUTPUT)
    parser.add_argument('--target',type=int,default=6000)
    parser.add_argument('--batch-size',type=int,default=64)
    parser.add_argument('--concurrency',type=int,default=64)
    parser.add_argument('--prepare-only',action='store_true')
    parser.add_argument('--smoke',action='store_true')
    args = parser.parse_args()
    if not 1<=args.batch_size<=64 or not 1<=args.concurrency<=64 or args.target<1:
        parser.error('Invalid batch size, concurrency or target')
    output = args.output.resolve()
    output.mkdir(parents=True,exist_ok=True)
    with (output/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:
            report = run(output,args)
            if report:
                print(json.dumps(report,ensure_ascii=False),flush=True)
        except BaseException as exc:
            write_json(output/'failure.json',dict(error=type(exc).__name__+': '+str(exc),
                traceback=traceback.format_exc(),time=now()))
            status(output,'failed',error=type(exc).__name__+': '+str(exc))
            raise
