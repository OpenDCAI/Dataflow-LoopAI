"""Run unchanged official prediction checks inside process confinement."""
from pathlib import Path
import importlib.util,json,signal,sys,contextlib,io
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
import boot
from lcb_runner.lm_styles import LMStyle
from lcb_runner.utils.extraction_utils import extract_execution_code,extract_test_output_code
from lcb_runner.evaluation import compute_code_execution_metrics as execution
from lcb_runner.evaluation import compute_test_output_prediction_metrics as prediction
from lcb_runner.evaluation import utils_execute
import numpy,pandas
spec=importlib.util.spec_from_file_location('restricted_worker',ROOT/'vendor/restricted_worker.py');restricted=importlib.util.module_from_spec(spec);spec.loader.exec_module(restricted)

def direct_official_check(code,timeout=3):
 # Replace only process creation: official execution body and assertion unchanged.
 result=[];utils_execute.unsafe_execute(code,result,timeout)
 return bool(result) and result[0]=='passed'

def main():
 path=Path(sys.argv[1]);job=json.loads(path.read_text());directory=str(path.parent.resolve());path.unlink()
 execution.check_correctness=direct_official_check
 sandbox=restricted._sandbox(directory,job['timeout'],4096,job['jail_root'],job['jail_work'])
 signal.signal(signal.SIGALRM,restricted._alarm);signal.setitimer(signal.ITIMER_REAL,job['timeout'])
 output='';accepted=False;reason='wrong_prediction'
 try:
  raw=job['raw_prediction'];final=raw
  for token in ['<|im_end|>','<|endoftext|>']:final=final.replace(token,'')
  reference=job['reference']
  with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
   if job['benchmark']=='codeexecution':
    output=extract_execution_code(final,LMStyle.OpenAIChat,cot=True)
    outcomes=execution.evaluate_score(([output],(reference['code'],reference['input'],reference['output'])))
    accepted=len(outcomes)==1 and bool(outcomes[0])
   else:
    output=extract_test_output_code(final,LMStyle.OpenAIChat)
    expected=json.loads(reference['test'])[0]['output']
    accepted=bool(prediction.check_testcase_output(output,expected))
  reason='passed' if accepted else 'wrong_prediction'
 except BaseException as error:reason='execution_error:'+type(error).__name__
 finally:signal.setitimer(signal.ITIMER_REAL,0)
 print(json.dumps(dict(accepted=accepted,reason=reason,extracted_prediction=output,extraction_profile='official_full_output_v2',sandbox=sandbox)),flush=True)
if __name__=='__main__':main()
