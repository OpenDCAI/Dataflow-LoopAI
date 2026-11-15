"""Keep teacher-validated questions unless the student solves all eight trials."""
from __future__ import annotations
import collections, concurrent.futures, hashlib, json, os, threading, time
from pathlib import Path
import requests
from dataflow.core import OperatorABC
from .common import boxed_answers, math_equal, read_jsonl, sha256_file, write_json, write_jsonl
from .serving import ANSWER_SYSTEM

ROLLOUTS = 8
CONTEXT = 16384

def score_student_response(text, finish_reason, reference, source=''):
    if finish_reason not in ('stop', 'length'):
        raise ValueError('Unexpected server finish reason: ' + str(finish_reason))
    if finish_reason == 'length':
        return dict(correct=False, reason='truncated', final_answer='')
    if '</think>' in text:
        text = text.rsplit('</think>', 1)[1]
    elif '<think>' in text:
        return dict(correct=False, reason='unfinished_thinking', final_answer='')
    try:
        boxes = boxed_answers(text)
        candidate = boxes[-1] if boxes else ''
        if not candidate:
            return dict(correct=False, reason='missing_final_box', final_answer='')
        correct = math_equal(reference, candidate, source)
        return dict(correct=correct, reason='math_equivalent' if correct else 'math_mismatch_or_unparseable', final_answer=candidate)
    except Exception as exc:
        return dict(correct=False, reason='unparseable_final:' + type(exc).__name__, final_answer='')

def aggregate_trials(trials):
    if len(trials) != ROLLOUTS or {x['sample'] for x in trials} != set(range(ROLLOUTS)):
        raise ValueError('Require exactly eight distinct completed student trials')
    if len({x['seed'] for x in trials}) != ROLLOUTS or any(type(x.get('correct')) is not bool for x in trials):
        raise ValueError('Require independent seeds and actual boolean correctness results')
    correct = sum(x['correct'] for x in trials)
    return dict(correct_count=correct, rollout_count=ROLLOUTS, keep=correct < ROLLOUTS,
        reason='student_all8_correct' if correct == ROLLOUTS else 'student_not_all8_correct')

def recover_journal(path):
    if path.exists():
        with path.open('r+b') as f:
            f.seek(0,2);size=f.tell()
            if size:
                f.seek(size-1)
                if f.read(1)!=b'\n':
                    f.seek(0);raw=f.read();end=raw.rfind(b'\n')+1
                    path.with_suffix(f'.interrupted-{time.time_ns()}').write_bytes(raw[end:]);f.truncate(end)

class StudentRolloutClient:
    def __init__(self, services_path, directory, *, max_workers=64):
        from transformers import AutoTokenizer
        self.directory=Path(directory);self.directory.mkdir(parents=True,exist_ok=True)
        services=json.loads(Path(services_path).read_text())
        if services['status']!='ready':raise ValueError('All four student servers must be ready')
        self.services=sorted(services['services'],key=lambda x:x['gpu'])
        if [x['gpu'] for x in self.services]!=[4,5,6,7]:raise ValueError('Expected GPUs4,5,6,7')
        self.model_path=services['model_path'];self.tokenizer=AutoTokenizer.from_pretrained(self.model_path,local_files_only=True)
        self.max_workers=max_workers;self.lock=threading.Lock();self.local=threading.local()
        self.semaphores=[threading.Semaphore(16) for _ in self.services]
        self.identity=dict(model_path=self.model_path,replicas=[{k:x[k] for k in ['gpu','url','model','max_model_len']} for x in self.services],
            rollouts=ROLLOUTS,max_context_tokens=CONTEXT,temperature=0.6,top_p=0.95,top_k=20,
            prompt='Native Base chat template; fixed math-solving system and original question only; no gold or teacher answer.',
            max_tokens='16384 - actual prompt tokens -32',stop_token_ids=[151643,151645],
            scoring='Last complete final box after native thinking; strict source-aware math equivalence; truncated output is incorrect; transport errors abort/retry and never count as model errors.',
            code_sha256=sha256_file(__file__),math_verifier_sha256=sha256_file(Path(__file__).with_name('common.py')))
        ip=self.directory/'identity.json'
        if ip.exists() and json.loads(ip.read_text())!=self.identity:raise ValueError('Student identity changed; use a new output directory')
        write_json(ip,self.identity)
        self.raw_path=self.directory/'responses.jsonl';self.score_path=self.directory/'scored_results.jsonl'
        self.offsets={};self.scores={}
        for p in [self.raw_path,self.score_path]:recover_journal(p)
        if self.raw_path.exists():
            with self.raw_path.open('rb') as f:
                while True:
                    offset=f.tell();line=f.readline()
                    if not line:break
                    row=json.loads(line);key=(row['id'],row['sample'])
                    if key in self.offsets:raise ValueError('Duplicate cached response')
                    self.offsets[key]=offset
        if self.score_path.exists():
            for row in read_jsonl(self.score_path):
                key=(row['id'],row['sample'])
                if key in self.scores:raise ValueError('Duplicate cached score')
                self.scores[key]=row

    def prepare(self,row):
        messages=[dict(role='system',content=ANSWER_SYSTEM),dict(role='user',content=row['question'])]
        prompt=self.tokenizer.apply_chat_template(messages,tokenize=False,add_generation_prompt=True)
        tokens=len(self.tokenizer.encode(prompt,add_special_tokens=False))
        if CONTEXT-tokens-32<512:raise ValueError('Question exceeds student context budget')
        return dict(prompt=prompt,prompt_tokens=tokens,messages=messages)

    def fetch(self,row,sample,prepared):
        key=(row['id'],sample)
        if key in self.scores:return dict(cached_score=self.scores[key])
        if key in self.offsets:
            with self.raw_path.open('rb') as f:f.seek(self.offsets[key]);return json.loads(f.readline())
        seed=int(hashlib.sha256(f'{row["id"]}:{sample}:42'.encode()).hexdigest()[:8],16)&0x7fffffff
        index=(int(row['id'][:8],16)+sample)%4;service=self.services[index]
        body=dict(model=service['model'],prompt=prepared['prompt'],max_tokens=CONTEXT-prepared['prompt_tokens']-32,
            temperature=0.6,top_p=0.95,top_k=20,seed=seed,n=1,stop_token_ids=[151643,151645],skip_special_tokens=True)
        if not hasattr(self.local,'session'):
            self.local.session=requests.Session();self.local.session.trust_env=False
        error=None
        for attempt in range(4):
            try:
                with self.semaphores[index]:
                    response=self.local.session.post(service['url']+'/v1/completions',json=body,timeout=(10,3600))
                response.raise_for_status();data=response.json();choices=data['choices']
                if len(choices)!=1 or choices[0]['finish_reason'] not in ['stop','length']:raise RuntimeError('Incomplete or unsupported server response')
                usage=data['usage']
                if not 0<usage['total_tokens']<=CONTEXT:raise RuntimeError('Actual token budget exceeded')
                record=dict(id=row['id'],sample=sample,seed=seed,gpu=service['gpu'],url=service['url'],
                    request=body,messages=prepared['messages'],prompt_tokens=prepared['prompt_tokens'],
                    response=data,finish_reason=choices[0]['finish_reason'],text=choices[0]['text'],usage=usage)
                line=(json.dumps(record,ensure_ascii=False)+'\n').encode()
                with self.lock:
                    with self.raw_path.open('ab') as f:
                        offset=f.tell();f.write(line);f.flush();os.fsync(f.fileno())
                    self.offsets[key]=offset
                return record
            except (requests.RequestException,ValueError,KeyError,RuntimeError) as exc:
                error=exc
                if attempt<3:time.sleep(2**attempt)
        raise RuntimeError(f'Student service failed on GPU{service["gpu"]}; question{row["id"]} sample{sample}: {type(error).__name__}: {error}')

    def score(self,row,response):
        if 'cached_score' in response:return response['cached_score']
        result=score_student_response(response['text'],response['finish_reason'],row['gold answer'],row['source'])
        score=dict(id=row['id'],sample=response['sample'],seed=response['seed'],gpu=response['gpu'],
            finish_reason=response['finish_reason'],completion_tokens=response['usage']['completion_tokens'],**result)
        with self.score_path.open('a') as f:f.write(json.dumps(score,ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())
        self.scores[(row['id'],score['sample'])]=score
        return score

class MathStudentDifficultyFilter(OperatorABC):
    def __init__(self,client):self.client=client;self.verdicts=[]
    def run(self,storage):
        frame=storage.read('dataframe');rows=frame.to_dict('records');self.verdicts=[];kept=[]
        for start in range(0,len(rows),64):
            batch=rows[start:start+64];results={r['id']:[] for r in batch}
            with concurrent.futures.ThreadPoolExecutor(max_workers=self.client.max_workers) as pool:
                tasks={}
                for row in batch:
                    prepared=self.client.prepare(row)
                    for sample in range(ROLLOUTS):tasks[pool.submit(self.client.fetch,row,sample,prepared)]=row
                for future in concurrent.futures.as_completed(tasks):
                    row=tasks[future];score=self.client.score(row,future.result());results[row['id']].append(score)
                    if len(results[row['id']])==ROLLOUTS:
                        verdict=dict(id=row['id'],source=row['source'],**aggregate_trials(results[row['id']]))
                        self.verdicts.append(verdict)
                        write_json(self.client.directory/'progress.json',dict(status='running',questions_completed=len(self.verdicts),
                            total_questions=len(rows),rollouts_scored=len(self.client.scores),expected_rollouts=len(rows)*ROLLOUTS,
                            removed_all8=sum(not x['keep'] for x in self.verdicts),kept=sum(x['keep'] for x in self.verdicts)))
            for row in batch:
                if aggregate_trials(results[row['id']])['keep']:kept.append(row)
            write_jsonl(self.client.directory/'decisions.partial.jsonl',self.verdicts)
            write_jsonl(self.client.directory/'kept.partial.jsonl',({k:r[k] for k in ['question','gold answer','answer']} for r in kept))
        decisions={x['id']:x for x in self.verdicts}
        storage.write(frame.loc[[decisions[r['id']]['keep'] for r in rows]].copy())
        write_jsonl(self.client.directory/'decisions.jsonl',self.verdicts)
        write_json(self.client.directory/'progress.json',dict(status='complete',questions_completed=len(rows),total_questions=len(rows),
            rollouts_scored=len(self.client.scores),expected_rollouts=len(rows)*ROLLOUTS,
            removed_all8=sum(not x['keep'] for x in self.verdicts),kept=sum(x['keep'] for x in self.verdicts),
            correct_count_histogram=dict(collections.Counter(x['correct_count'] for x in self.verdicts))))
        return ['question','gold answer','answer']
