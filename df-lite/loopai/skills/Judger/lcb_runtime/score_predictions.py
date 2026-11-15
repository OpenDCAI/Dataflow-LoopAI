import boot
import concurrent.futures,fcntl,json,os,signal,subprocess,sys,tempfile,time,importlib
from pathlib import Path
from common import ROOT,read,write,rows,sha
judge_module=importlib.import_module('loopai.skills.ObtainerCLI.code_distill.judge');judge_module._JAIL=ROOT/'jail'

def score_one(problem,generation):
 jail=judge_module._prepare_chroot();env=dict(PATH='/usr/bin:/bin',LANG='C.UTF-8',PYTHONHASHSEED='0',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
 with tempfile.TemporaryDirectory(prefix='prediction-',dir=jail/'work') as directory:
  payload=dict(benchmark=problem['benchmark'],raw_prediction=generation['raw_prediction'],reference=problem['reference'],native_thinking=bool(generation.get('thinking_prefill')),timeout=8,jail_root=str(jail),jail_work='/'+str(Path(directory).relative_to(jail)))
  job=Path(directory)/'job.json';job.write_text(json.dumps(payload))
  with tempfile.TemporaryFile() as stdout,tempfile.TemporaryFile() as stderr:
   p=subprocess.Popen([sys.executable,'-I',str(ROOT/'scenario_worker.py'),str(job)],cwd=directory,env=env,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,start_new_session=True)
   try:p.wait(timeout=25)
   except subprocess.TimeoutExpired:
    os.killpg(p.pid,signal.SIGKILL);p.wait();return dict(id=problem['id'],benchmark=problem['benchmark'],accepted=False,reason='timeout',completion_tokens=generation['completion_tokens'])
   stdout.seek(0);output=stdout.read(2*1024**2);stderr.seek(0);error=stderr.read(4000).decode(errors='replace')
  if p.returncode:raise RuntimeError('Prediction worker failed: '+error[-1500:])
  result=json.loads(output);s=result['sandbox'];assert s['seccomp'] and (s['chroot'] or s['landlock']) and s['uid']!=0
  return dict(id=problem['id'],benchmark=problem['benchmark'],completion_tokens=generation['completion_tokens'],finish_reason=generation['finish_reason'],**result)

def main(name):
 out=ROOT/name;plan=read(out/'eval_plan.json');problems=rows(plan['data_path']);scored={x['id']:x for x in rows(out/'scores.jsonl')};judge_module._prepare_chroot()
 while len(scored)<len(problems):
  generations={x['id']:x for x in rows(out/'generation.jsonl')};pending=[p for p in problems if p['id'] in generations and p['id'] not in scored]
  if pending:
   with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool,(out/'scores.jsonl').open('a') as f:
    futures=[pool.submit(score_one,p,generations[p['id']]) for p in pending]
    for future in concurrent.futures.as_completed(futures):
     value=future.result();scored[value['id']]=value;f.write(json.dumps(value)+'\n');f.flush();os.fsync(f.fileno())
  else:time.sleep(5)
  write(out/'scoring_progress.json',dict(status='scoring',scored=len(scored),total=len(problems),updated_at=time.time()))
 benchmarks={}
 for benchmark in sorted({p['benchmark'] for p in problems}):
  records=[x for x in scored.values() if x['benchmark']==benchmark];passed=sum(x['accepted'] for x in records)
  benchmarks[benchmark]=dict(rows=len(records),passed=passed,pass_at_1=passed/len(records))
 write(out/'final_report.json',dict(status='complete',model_id=plan['model_id'],rows=len(problems),benchmarks=benchmarks,sampling=plan['sampling'],thinking=plan['native_thinking'],cot_code_execution=True,total_context=32768,max_generation_tokens=16384,official_checks_unmodified=True,extraction_profile='official_full_output_v2',reasoning_preserved_for_official_extractor=True,generation_sha256=sha(out/'generation.jsonl'),finished_at=time.time()))
if __name__=='__main__':
 out=ROOT/sys.argv[1]
 with (ROOT/'prediction_scoring_revision.lock').open('a') as revision_lock,(out/'scoring.lock').open('a') as lock:
  fcntl.flock(revision_lock,fcntl.LOCK_SH)
  while read(ROOT/'official_extraction_revision.json').get('status')!='complete':time.sleep(5)
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  try:main(sys.argv[1])
  except BaseException as e:write(out/'scoring_failure.json',dict(error=repr(e),time=time.time()));raise
