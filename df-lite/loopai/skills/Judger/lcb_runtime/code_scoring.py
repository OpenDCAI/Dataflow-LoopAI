import boot
from pathlib import Path
import ast,base64,collections,concurrent.futures,fcntl,io,json,os,pickle,re,signal,subprocess,sys,tempfile,time,zlib
from common import ROOT,PROJECT,read,write,rows,sha
sys.path.insert(0,str(PROJECT))
from loopai.skills.ObtainerCLI.code_distill.judge import judge,_prepare_chroot
import importlib
importlib.import_module('loopai.skills.ObtainerCLI.code_distill.judge')._JAIL=ROOT/'jail'

def extract(generation):
 from lcb_runner.utils.extraction_utils import extract_code
 from lcb_runner.lm_styles import LMStyle
 text=generation['raw_prediction']
 for token in ['<|im_end|>','<|endoftext|>']:text=text.replace(token,'')
 return extract_code(text,LMStyle[generation.get('official_extraction_style','OpenAIChat')])

class PlainUnpickler(pickle.Unpickler):
 def find_class(self,module,name):raise ValueError('Unexpected class in test data')

def lcb_sample(item):
 with Path(item['file']).open('rb') as f:f.seek(item['offset']);raw=json.loads(f.read(item['length']))
 public=json.loads(raw['public_test_cases']);private=raw['private_test_cases']
 try:private=json.loads(private)
 except (ValueError,TypeError):private=json.loads(PlainUnpickler(io.BytesIO(zlib.decompress(base64.b64decode(private)))).load())
 tests=public+private;assert tests
 metadata=json.loads(raw['metadata']);inout=dict(inputs=[x['input'] for x in tests],outputs=[x['output'] for x in tests],fn_name=metadata.get('func_name'))
 return {'input_output':json.dumps(inout)},len(tests)

def official_lcb(code,item):
 sample,count=lcb_sample(item);timeout=min(600,max(30,7*count+10));jail=_prepare_chroot()
 env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','LC_ALL':'C.UTF-8','PYTHONHASHSEED':'0','PYTHONDONTWRITEBYTECODE':'1','OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1'}
 with tempfile.TemporaryDirectory(prefix='lcb-eval-',dir=jail/'work') as directory:
  payload=dict(mode='official_lcb',code=code,sample=sample,test_count=count,timeout=timeout,case_timeout=6,memory_mb=4096,jail_root=str(jail),jail_work='/'+str(Path(directory).relative_to(jail)))
  p=Path(directory)/'job.json';p.write_text(json.dumps(payload));env['TMPDIR']=directory
  with tempfile.TemporaryFile() as stdout,tempfile.TemporaryFile() as stderr:
   process=subprocess.Popen([sys.executable,'-I',str(ROOT/'vendor/restricted_worker.py'),str(p)],cwd=directory,env=env,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,start_new_session=True)
   try:process.wait(timeout=timeout+5)
   except subprocess.TimeoutExpired:
    os.killpg(process.pid,signal.SIGKILL);process.wait();return dict(accepted=False,reason='total_timeout',tests_total=count)
   stdout.seek(0);output=stdout.read(8*1024*1024);stderr.seek(0);error=stderr.read(2000).decode(errors='replace')
  if process.returncode:return dict(accepted=False,reason='worker_error',detail=error[-700:],tests_total=count)
  result=json.loads(output);sandbox=result.get('sandbox',{})
  if not sandbox.get('seccomp') or not (sandbox.get('chroot') or sandbox.get('landlock')):raise RuntimeError('Execution confinement unavailable: '+str(result))
  return dict(accepted=bool(result['ok']),reason=result.get('reason'),tests_run=result.get('tests_run'),tests_total=count,sandbox=sandbox,metadata=result.get('metadata'))

def score_one(problem,generation,test):
 try:code=extract(generation)
 except Exception as e:return dict(id=problem['id'],benchmark=problem['benchmark'],accepted=False,reason='extraction_error',detail=type(e).__name__+': '+str(e),finish_reason=generation['finish_reason'])
 result=official_lcb(code,test) if problem['benchmark']=='livecodebench' else judge(test,code,timeout=15)
 if result['reason'].startswith('sandbox_unavailable'):raise RuntimeError(str(result))
 return dict(id=problem['id'],benchmark=problem['benchmark'],code=code,thinking_closed=('</think>' in generation['raw_prediction']),finish_reason=generation['finish_reason'],completion_tokens=generation['completion_tokens'],**result)

def main(name):
 out=ROOT/name;plan=read(out/'eval_plan.json');problems=[x for x in rows(plan['data_path']) if x['id'] in set(plan['problem_ids'])];small={x['id']:x for x in rows(ROOT/'data/small_tests.jsonl')};scored={x['id']:x for x in rows(out/'scores.jsonl')}
 _prepare_chroot()
 while len(scored)<len(problems):
  generations={x['id']:x for x in rows(out/'generation.jsonl')};index=read(ROOT/'data/lcb_test_index.json');pending=[p for p in problems if p['id'] in generations and p['id'] not in scored and (p['id'] in small or p['id'] in index)]
  if pending:
   with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool,(out/'scores.jsonl').open('a') as f:
    futures=[pool.submit(score_one,p,generations[p['id']],small.get(p['id'],index.get(p['id']))) for p in pending]
    for future in concurrent.futures.as_completed(futures):
     value=future.result();scored[value['id']]=value;f.write(json.dumps(value,ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())
   summaries={}
   for benchmark in sorted({p['benchmark'] for p in problems}):
    a=[x for x in scored.values() if x['benchmark']==benchmark];summaries[benchmark]=dict(scored=len(a),passed=sum(x['accepted'] for x in a),pass_at_1=sum(x['accepted'] for x in a)/len(a) if a else None)
   write(out/'scoring_progress.json',dict(status='scoring',scored=len(scored),total=len(problems),benchmarks=summaries,updated_at=time.time()))
  else:write(out/'scoring_progress.json',dict(status='waiting_for_generations_or_official_tests',scored=len(scored),total=len(problems),generated=len(generations),lcb_tests_ready=len(index),updated_at=time.time()));time.sleep(10)
 summaries={}
 for benchmark in sorted({p['benchmark'] for p in problems}):
  a=[x for x in scored.values() if x['benchmark']==benchmark];summaries[benchmark]=dict(rows=len(a),passed=sum(x['accepted'] for x in a),pass_at_1=sum(x['accepted'] for x in a)/len(a),finish_reasons=dict(collections.Counter(x['finish_reason'] for x in a)),failure_reasons=dict(collections.Counter(x['reason'] for x in a if not x['accepted'])))
 write(out/'final_report.json',dict(status='complete',model_id=name,checkpoint=read(out/'eval_plan.json').get('checkpoint'),rows=len(problems),benchmarks=summaries,total_context=32768,max_generation_tokens=16384,thinking=plan['native_thinking'],sampling=read(out/'eval_plan.json')['sampling'],n_sampling=1,data_sha256=sha(plan['data_path']),generation_sha256=sha(out/'generation.jsonl'),scores_sha256=sha(out/'scores.jsonl'),lcb_official_testing_util_sha256=sha(ROOT/'vendor/testing_util.py'),all_raw_generations_preserved=True,finished_at=time.time()))
 print('SCORING_COMPLETE',name,flush=True)
if __name__=='__main__':
 out=ROOT/sys.argv[1]
 with (out/'scoring.lock').open('a') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  try:main(sys.argv[1])
  except BaseException as e:write(out/'scoring_failure.json',dict(error=type(e).__name__+': '+str(e),time=time.time()));raise
