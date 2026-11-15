import boot
import concurrent.futures,fcntl,json,time
from pathlib import Path
from common import ROOT,read,write,rows,sha
from code_scoring import official_lcb
from lcb_runner.lm_styles import LMStyle
from lcb_runner.prompts.self_repair import format_prompt_self_repair

def save_rows(path,records):path.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in records))
def feedback(problem,score,cache,index):
 file=cache/(problem['id'].replace(':','_')+'.json')
 if file.exists():return read(file)
 code=score.get('code','')
 result=official_lcb(code,index[problem['id']]);metadata=dict(result.get('metadata') or {})
 if not metadata and not result['accepted']:
  metadata=dict(error_code=-4,error_message=result.get('detail') or result.get('reason','Execution failed'))
 if metadata.get('error_code')==-1:metadata.setdefault('error',metadata.get('error_message','Compilation failed'))
 if metadata.get('error_code') in [-3,-4]:
  metadata.setdefault('error',metadata.get('error_message',result.get('reason','Execution failed')))
  metadata.setdefault('inputs','');metadata.setdefault('expected','')
 value=dict(id=problem['id'],code=code,metadata=metadata,rerun_accepted=result['accepted'],original_accepted=False,result=result)
 write(file,value);return value

def main(model):
 directory=ROOT/model;out=ROOT/f'{model}_selfrepair';initial=ROOT/f'{model}_codegeneration'
 with (directory/'prepare_repair.lock').open('a') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX)
  if read(directory/'repair_preparation.json').get('status')=='complete':return
  assert read(initial/'generation_complete.json')['status']=='complete' and read(initial/'final_report.json')['status']=='complete'
  problems=rows(read(initial/'eval_plan.json')['data_path']);generations={x['id']:x for x in rows(initial/'generation.jsonl')};scores={x['id']:x for x in rows(initial/'scores.jsonl')}
  total=len(problems);assert total==len(generations)==len(scores)
  original_questions={p['id']:p['question'] for p in problems}
  index=read(ROOT/'data/lcb_test_index.json');cache=directory/'feedback';cache.mkdir(exist_ok=True)
  failed=[p for p in problems if not scores[p['id']]['accepted']];complete={}
  with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
   futures=[pool.submit(feedback,p,scores[p['id']],cache,index) for p in failed]
   for future in concurrent.futures.as_completed(futures):
    value=future.result();complete[value['id']]=value
    write(directory/'repair_preparation_progress.json',dict(status='preparing_feedback',prepared=len(complete),total=len(failed),updated_at=time.time()))
  from transformers import AutoTokenizer
  plan=read(out/'eval_plan.json');tokenizer=AutoTokenizer.from_pretrained(plan['model'],local_files_only=True)
  prepared=[];carry_gen=[];carry_scores=[];too_long=[];reduced=0
  for problem in problems:
   ident=problem['id']
   if scores[ident]['accepted']:
    prepared.append(dict(id=ident,benchmark='livecodebench',carried_from_successful_first_attempt=True))
    carry_gen.append(dict(generations[ident],reused_first_attempt=True));carry_scores.append(dict(scores[ident],reused_first_attempt=True));continue
   item=complete[ident]
   messages=format_prompt_self_repair(problem.get('question',original_questions[ident]),LMStyle.OpenAIChat if plan['native_thinking'] else LMStyle.StarCoderInstruct,item['code'],False,json.dumps(item['metadata']))
   prompt=tokenizer.apply_chat_template(messages,tokenize=False,add_generation_prompt=True)+'<think>\n' if plan['native_thinking'] else messages
   assert isinstance(prompt,str)
   tokens=len(tokenizer.encode(prompt,add_special_tokens=False));budget=min(16384,32768-tokens)
   if budget<=0:
    too_long.append(ident);carry_gen.append(dict(id=ident,benchmark='livecodebench',raw_prediction='',thinking_prefill='<think>\n' if plan['native_thinking'] else '',finish_reason='prompt_too_long',completion_tokens=0,prompt_tokens=tokens,max_completion_tokens=0,sampling=plan['sampling']))
    carry_scores.append(dict(id=ident,benchmark='livecodebench',accepted=False,reason='prompt_too_long',finish_reason='prompt_too_long',completion_tokens=0))
   reduced+=0<budget<16384
   prepared.append(dict(id=ident,benchmark='livecodebench',chat_prompt=prompt,prompt_tokens=tokens,max_completion_tokens=max(0,budget),feedback_source=str(cache/(ident.replace(':','_')+'.json'))))
  save_rows(directory/'repair_problems.jsonl',prepared)
  # Preparation is idempotent and precedes generation; subsequent retries preserve outputs.
  save_rows(out/'generation.jsonl',carry_gen);save_rows(out/'scores.jsonl',carry_scores)
  plan['problem_ids']=[p['id'] for p in prepared];plan['initial_passed']=total-len(failed);plan['repair_attempts']=len(failed)-len(too_long);write(out/'eval_plan.json',plan)
  write(directory/'repair_preparation.json',dict(status='complete',model_id=model,rows=total,initial_passed=total-len(failed),repair_needed=len(failed),over_context_limit=too_long,reduced_generation_budget_rows=reduced,rounds=1,official_feedback=True,feedback_unexpected_rerun_passes=sum(v['rerun_accepted'] for v in complete.values()),data_sha256=sha(directory/'repair_problems.jsonl'),finished_at=time.time()))
  print('REPAIR_PROMPTS_READY',model,'failed',len(failed),'carried',total-len(failed),flush=True)
if __name__=='__main__':
 import sys
 try:main(sys.argv[1])
 except BaseException as e:write(ROOT/sys.argv[1]/'repair_preparation_failure.json',dict(error=repr(e),time=time.time()));raise
