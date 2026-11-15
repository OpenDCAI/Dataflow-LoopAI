from __future__ import annotations

import argparse
import collections
import fcntl
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from dataflow.operators.reasoning import ReasoningAnswerGenerator

from .common import digest, extract_code, file_hash, native_answer, prompt_for, read_jsonl, write_json, write_jsonl
from .operators import (CodeExecutionRejectionFilter, CodeExtractionFilter,
    ExactJSONFileStorage, OriginalCodeQuestionPrompt, ReferenceExecutionFilter, checked_judge)
from .prepare import prepare
from .serving import CONTEXT, SYSTEM, CodeServing


def counts(rows):
    return dict(collections.Counter(row['source'] for row in rows))


def final_row(row):
    return {key:row[key] for key in ('id','source','question','starter_code','test_type','tests','answer','code')} | {
        'gold answer':row['reference_code']}


class CodeDistillationPipeline:
    def __init__(self,input_path,directory,teacher,reference_cache,workers=16):
        self.input_path,self.directory,self.teacher = Path(input_path),Path(directory),teacher
        self.storage = ExactJSONFileStorage(first_entry_file_name=str(input_path),cache_path=str(self.directory/'cache'),
            file_name_prefix='code',cache_type='jsonl')
        self.reference = ReferenceExecutionFilter(reference_cache,workers)
        self.generator = ReasoningAnswerGenerator(llm_serving=teacher,prompt_template=OriginalCodeQuestionPrompt())
        self.extractor,self.execution = CodeExtractionFilter(),CodeExecutionRejectionFilter(workers)

    def rows(self):
        return list(read_jsonl(self.storage._get_cache_file_path(self.storage.operator_step+1)))

    def phase(self,name,**kwargs):
        write_json(self.directory/'phase.json',dict(phase=name,updated_at=time.time(),**kwargs))

    def forward(self):
        original = list(read_jsonl(self.input_path))
        self.phase('reference_execution',rows=len(original))
        self.reference.run(self.storage.step())
        write_jsonl(self.directory/'reference_validation.jsonl',self.reference.verdicts)
        eligible = self.rows()
        generated,extracted,accepted = [],[],[]
        if eligible:
            self.phase('native_cot_rollout',eligible=len(eligible))
            self.generator.run(self.storage.step(),input_key='prompt',output_key='answer')
            generated = self.rows()
            write_jsonl(self.directory/'generated.jsonl',generated)
            self.phase('python_code_extraction',generated=len(generated))
            self.extractor.run(self.storage.step())
            extracted = self.rows()
            write_jsonl(self.directory/'code_extraction.jsonl',self.extractor.verdicts)
            if extracted:
                self.phase('generated_code_execution',extracted=len(extracted))
                self.execution.run(self.storage.step())
                accepted = self.rows()
        for row in accepted:
            row['request_sha256'] = self.teacher.evidence(row['prompt'])['request_sha256']
        requests = []
        for row in generated:
            value = self.teacher.evidence(row['prompt'])
            requests.append(dict(id=row['id'],source=row['source'],request_sha256=value.get('request_sha256'),
                ok=value.get('ok',False),finish_reason=value.get('finish_reason'),usage=value.get('usage',{}),
                error=value.get('error','')))
        write_jsonl(self.directory/'generation_evidence.jsonl',requests)
        write_jsonl(self.directory/'execution_validation.jsonl',self.execution.verdicts)
        write_jsonl(self.directory/'accepted.audit.jsonl',accepted)
        write_jsonl(self.directory/'final.jsonl',(final_row(row) for row in accepted))
        rejected = [dict(v,stage='reference') for v in self.reference.verdicts if not v['accepted']]
        rejected += [dict(v,stage='extraction') for v in self.extractor.verdicts if not v['accepted']]
        rejected += [dict(v,stage='execution') for v in self.execution.verdicts if not v['accepted']]
        if len(rejected)+len(accepted) != len(original):
            raise ValueError('Unaccounted candidates')
        write_jsonl(self.directory/'rejected.jsonl',rejected)
        report = dict(input_rows=len(original),reference_passed=len(eligible),generated=len(generated),
            extracted=len(extracted),accepted=len(accepted),rejected=len(rejected),accepted_by_source=counts(accepted),
            rejection_reasons=dict(collections.Counter(r['stage']+':'+r['reason'] for r in rejected)),
            input_sha256=file_hash(self.input_path),final_sha256=file_hash(self.directory/'final.jsonl'),
            audit_sha256=file_hash(self.directory/'accepted.audit.jsonl'),status='complete')
        write_json(self.directory/'complete.json',report)
        self.phase('complete')
        return report


def export(output,committed,target,total,status,current_chunk=None):
    accepted,reports = [],[]
    for index in committed:
        path = output/'chunks'/f'{index:05d}'
        report = json.loads((path/'complete.json').read_text())
        if file_hash(path/'accepted.audit.jsonl') != report['audit_sha256']:
            raise ValueError('Changed committed chunk')
        reports.append(report)
        accepted.extend(read_jsonl(path/'accepted.audit.jsonl'))
    chosen = accepted[:target]
    write_jsonl(output/'final.jsonl',(final_row(row) for row in chosen))
    write_jsonl(output/'sft.jsonl',(dict(instruction=row['prompt'],input='',output=row['answer']) for row in chosen))
    write_jsonl(output/'final.provenance.jsonl',(dict(row_index=i,id=row['id'],source=row['source'],
        source_dataset=row['source_dataset'],revision=row['revision'],source_problem_id=row['source_problem_id'],
        candidate_sha256=row['candidate_sha256'],reference_cache_key=row['reference_cache_key'],
        request_sha256=row['request_sha256'],
        execution=row['execution']) for i,row in enumerate(chosen)))
    write_jsonl(output/'accepted_over_target.audit.jsonl',accepted[target:])
    # Accepted output shards have at most 300 rows independently of candidate acceptance rate.
    delivery = output/'accepted_chunks'
    delivery.mkdir(exist_ok=True)
    for start in range(0,len(chosen),300):
        write_jsonl(delivery/f'{start//300:03d}.jsonl',(final_row(r) for r in chosen[start:start+300]))
    progress = dict(status=status,target=target,accepted=len(chosen),accepted_before_cap=len(accepted),
        candidates_processed=sum(r['input_rows'] for r in reports),candidate_pool=total,
        reference_passed=sum(r['reference_passed'] for r in reports),generated=sum(r['generated'] for r in reports),
        rejected=sum(r['rejected'] for r in reports),completed_chunks=len(committed),current_chunk=current_chunk,
        accepted_by_source=counts(chosen),context_tokens=CONTEXT,thinking=True,max_concurrency=64,
        pid=os.getpid(),updated_at=time.time(),final_sha256=file_hash(output/'final.jsonl'))
    write_json(output/'progress.json',progress)
    return progress


def run(prepared,output,*,target=6000,batch_size=300,max_candidates=None,workers=16,allow_partial=False):
    prepared,output = Path(prepared).resolve(),Path(output).resolve()
    output.mkdir(parents=True,exist_ok=True)
    with (output/'.lock').open('w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        manifest = json.loads((prepared/'manifest.json').read_text())
        if file_hash(prepared/'candidates.jsonl')!=manifest['candidates_sha256']:
            raise ValueError('Prepared candidate checksum differs from manifest')
        if manifest.get('partial') and not allow_partial:
            raise ValueError('Partial preparation only allowed for explicit smoke runs')
        rows = list(read_jsonl(prepared/'candidates.jsonl'))
        if max_candidates is not None:
            rows = rows[:max_candidates]
        if target<=0 or batch_size<=0 or not rows:
            raise ValueError('Invalid target or empty queue')
        teacher = CodeServing(output/'requests')
        identity = dict(prepared_sha256=file_hash(prepared/'manifest.json'),input_sha256=file_hash(prepared/'candidates.jsonl'),
            target=target,batch_size=batch_size,max_candidates=max_candidates,workers=workers,
            model=teacher.model_name,api_url=teacher.api_url,context=CONTEXT,system=SYSTEM,
            code_sha256={path.name:file_hash(path) for path in Path(__file__).parent.glob('*.py')})
        identity_path = output/'run_identity.json'
        if identity_path.exists() and json.loads(identity_path.read_text()) != identity:
            raise ValueError('Changed code/input/config; use a new output directory')
        write_json(identity_path,identity)
        committed=[]
        for start in range(0,len(rows),batch_size):
            index = start//batch_size
            path = output/'chunks'/f'{index:05d}'
            path.mkdir(parents=True,exist_ok=True)
            batch=rows[start:start+batch_size]
            if (path/'complete.json').exists():
                report=json.loads((path/'complete.json').read_text())
                if file_hash(path/'input.jsonl') != report['input_sha256'] or list(read_jsonl(path/'input.jsonl')) != batch:
                    raise ValueError('Changed committed input')
            else:
                write_jsonl(path/'input.jsonl',batch)
                export(output,committed,target,len(rows),'running',index)
                report=CodeDistillationPipeline(path/'input.jsonl',path,teacher,output/'reference_cache',workers).forward()
            committed.append(index)
            progress=export(output,committed,target,len(rows),'running')
            print('CHUNK_COMPLETE',index,json.dumps(progress),flush=True)
            if progress['accepted']>=target:
                export(output,committed,target,len(rows),'validating')
                audit(prepared,output,workers=workers)
                export(output,committed,target,len(rows),'complete')
                return
        export(output,committed,target,len(rows),'exhausted')
        raise RuntimeError('Candidate pool exhausted before target; accepted output remains durable')


def audit(prepared,output,*,workers=16):
    prepared,output = Path(prepared),Path(output)
    final=list(read_jsonl(output/'final.jsonl'))
    source={row['id']:row for row in read_jsonl(prepared/'candidates.jsonl')}
    identity=json.loads((output/'run_identity.json').read_text())
    if identity['prepared_sha256']!=file_hash(prepared/'manifest.json') or identity['input_sha256']!=file_hash(prepared/'candidates.jsonl'):
        raise ValueError('Prepared data differs from immutable run identity')
    if any(file_hash(Path(__file__).parent/name)!=value for name,value in identity['code_sha256'].items()):
        raise ValueError('Pipeline code changed after run was started')
    sft=list(read_jsonl(output/'sft.jsonl'))
    provenance=list(read_jsonl(output/'final.provenance.jsonl'))
    if len(sft)!=len(final) or len(provenance)!=len(final):
        raise ValueError('SFT/provenance row counts differ from final')
    shard_rows=[row for path in sorted((output/'accepted_chunks').glob('*.jsonl')) for row in read_jsonl(path)]
    if shard_rows!=final:
        raise ValueError('Accepted output shards differ from final')
    requests={r['request_sha256']:r for r in read_jsonl(output/'requests'/'teacher_requests.jsonl') if r.get('ok')}
    passed_requests={r['output']:r for r in requests.values()}
    seen=set()
    for index,row in enumerate(final):
        original=source[row['id']]
        if row['id'] in seen or any(row[k]!=original[k] for k in ('source','question','starter_code','test_type','tests')):
            raise ValueError('Duplicate or changed source/test in final output')
        seen.add(row['id'])
        evidence=passed_requests.get(row['answer'])
        if evidence is None or evidence['finish_reason']!='stop' or evidence['prompt_tokens']+evidence['max_tokens']+32!=CONTEXT:
            raise ValueError('Missing complete native response or context evidence')
        if native_answer(evidence['message'],evidence['finish_reason'])!=row['answer']:
            raise ValueError('Training answer differs from raw native API response')
        expected_messages=[dict(role='system',content=SYSTEM),dict(role='user',content=prompt_for(original))]
        if evidence['messages']!=expected_messages or row['code']!=extract_code(row['answer'],original):
            raise ValueError('Teacher prompt or final code not preserved')
        if sft[index]!=dict(instruction=prompt_for(original),input='',output=row['answer']):
            raise ValueError('SFT contains a changed prompt/output or hidden verification data')
        lineage=provenance[index]
        if lineage['row_index']!=index or lineage['id']!=row['id'] or lineage['source']!=row['source'] or \
            lineage['candidate_sha256']!=original['candidate_sha256'] or lineage['request_sha256']!=evidence['request_sha256']:
            raise ValueError('Final lineage does not match source or raw request')
        if any(lineage.get(key)!=original[key] for key in ('source_dataset','revision','source_problem_id')):
            raise ValueError('Final lineage has changed dataset revision or source problem ID')
        if row['gold answer'] not in original['reference_solutions']:
            raise ValueError('Reference is not publisher source code')
    with ThreadPoolExecutor(max_workers=workers) as pool:
        verdicts=list(pool.map(lambda row:dict(id=row['id'],**checked_judge(source[row['id']],row['code'])),final))
        reference_verdicts=list(pool.map(lambda row:dict(id=row['id'],**checked_judge(source[row['id']],row['gold answer'])),final))
    write_jsonl(output/'independent_execution_validation.jsonl',verdicts)
    write_jsonl(output/'independent_reference_validation.jsonl',reference_verdicts)
    if not final or len(final)!=identity['target'] or not all(v['accepted'] for v in verdicts+reference_verdicts):
        write_json(output/'validation_report.json',dict(status='failed',rows=len(final),expected=identity['target'],
            failures=sum(not v['accepted'] for v in verdicts+reference_verdicts)))
        raise ValueError('Independent final execution audit failed')
    report=dict(status='passed',rows=len(final),target=identity['target'],by_source=counts(final),
        source_questions_and_tests_unchanged=True,teacher_gold_and_hidden_tests_not_in_prompt=True,
        complete_native_cot_preserved=True,context_tokens=CONTEXT,all_generated_code_reexecuted=True,
        all_source_references_reexecuted=True,tests_executed=sum(v['tests_run'] for v in verdicts),final_sha256=file_hash(output/'final.jsonl'),
        sft_sha256=file_hash(output/'sft.jsonl'),updated_at=time.time())
    write_json(output/'validation_report.json',report)
    return report


def main():
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest='command',required=True)
    p=sub.add_parser('prepare');p.add_argument('--acquisition',required=True);p.add_argument('--output',required=True)
    p.add_argument('--allow-partial',action='store_true')
    for command in ('run','audit'):
        p=sub.add_parser(command);p.add_argument('--prepared',required=True);p.add_argument('--output',required=True)
        p.add_argument('--workers',type=int,default=16)
        if command=='run':
            p.add_argument('--target',type=int,default=6000);p.add_argument('--batch-size',type=int,default=300)
            p.add_argument('--max-candidates',type=int);p.add_argument('--allow-partial',action='store_true')
    args=vars(parser.parse_args());command=args.pop('command')
    print(json.dumps(globals()[command](**args),ensure_ascii=False),flush=True)


if __name__=='__main__':
    main()
