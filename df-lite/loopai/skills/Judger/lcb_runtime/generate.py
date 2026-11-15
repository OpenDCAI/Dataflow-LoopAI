"""Official VLLMRunner.run_batch with durable batches and user sampling limits."""
import boot
import fcntl,json,os,sys,tempfile,time
from common import ROOT,read,write,rows,sha,identity,live
from official_imports import load_exports

def main(name):
 load_exports()
 from lcb_runner.runner.vllm_runner import VLLMRunner
 from lcb_runner.lm_styles import LanguageModel,LMStyle
 from types import SimpleNamespace
 from vllm import SamplingParams
 from transformers import AutoTokenizer
 tp=len(os.environ['CUDA_VISIBLE_DEVICES'].split(','));assert tp in [1,2]
 out=ROOT/name;plan=read(out/'eval_plan.json');data=rows(plan['data_path']);assert {p['id'] for p in data}==set(plan['problem_ids'])
 raw=out/'generation.jsonl';cached={g['id']:g for g in rows(raw)};assert set(cached)<=set(plan['problem_ids']);pending=[p for p in data if p['id'] not in cached]
 if raw.exists():
  b=raw.read_bytes();n=b.rfind(b'\n')+1
  if n<len(b):(out/f'partial_{int(time.time())}.bin').write_bytes(b[n:]);raw.write_bytes(b[:n])
 if pending:
  os.environ['VLLM_RPC_BASE_PATH']=tempfile.mkdtemp(prefix='lcb-official-',dir='/tmp')
  args=SimpleNamespace(use_cache=False,local_model_path=plan['model'],tensor_parallel_size=tp,dtype='bfloat16',enable_prefix_caching=False,trust_remote_code=False,n=1,max_tokens=16384,temperature=.6,top_p=.95,stop=plan.get('stop'))
  model=LanguageModel(plan['model'],plan['model_id'],LMStyle.GenericBase if not plan['native_thinking'] else LMStyle.CodeQwenInstruct,None)
  write(out/'generation_progress.json',dict(status='loading_model',generated=len(cached),total=len(data),updated_at=time.time()))
  runner=VLLMRunner(args,model);tokenizer=AutoTokenizer.from_pretrained(plan['model'],local_files_only=True)
  config=runner.llm.llm_engine.model_config;assert config.max_model_len==32768
  write(out/'engine_validation.json',dict(status='passed',official_class=VLLMRunner.__module__+'.'+VLLMRunner.__name__,official_method='run_batch',max_model_len=config.max_model_len,max_generation_tokens=16384,tensor_parallel_size=tp,native_thinking=plan['native_thinking'],forced_native_thinking_prefix=plan['native_thinking'],base_has_no_chat_template=not plan['native_thinking'],sampling=plan['sampling'],enforce_eager=True,enable_prefix_caching=False,validated_at=time.time()))
  original_generate=runner.llm.generate;captured=[]
  def capture(*args,**kwargs):
   outputs=original_generate(*args,**kwargs);captured[:]=outputs;return outputs
  runner.llm.generate=capture
  with raw.open('a') as target:
   for start in range(0,len(pending),32):
    batch=pending[start:start+32];budgets={p['max_completion_tokens'] for p in batch}
    # Each official call uses one SamplingParams; group only equal-budget prompts.
    for budget in sorted(budgets,reverse=True):
     group=[p for p in batch if p['max_completion_tokens']==budget]
     for p in group:
      assert len(tokenizer.encode(p['chat_prompt'],add_special_tokens=False))==p['prompt_tokens']
      if not plan['native_thinking']:assert '<|im_start|>' not in p['chat_prompt'] and '<think>' not in p['chat_prompt']
     runner.sampling_params=SamplingParams(**plan['sampling'],max_tokens=budget,stop=plan.get('stop'),stop_token_ids=[151645,151643],ignore_eos=False,skip_special_tokens=False)
     write(out/'generation_progress.json',dict(status='generating_official_batch',generated=len(cached),batch_size=len(group),total=len(data),updated_at=time.time()))
     outputs=runner.run_batch([p['chat_prompt'] for p in group]);assert len(outputs)==len(captured)==len(group)
     for p,text,result in zip(group,outputs,captured):
      completion=result.outputs[0];assert text==[completion.text]
      value=dict(id=p['id'],benchmark=p['benchmark'],raw_prediction=completion.text,thinking_prefill='<think>\n' if plan['native_thinking'] else '',finish_reason=completion.finish_reason,stop_reason=completion.stop_reason,prompt_tokens=p['prompt_tokens'],completion_tokens=len(completion.token_ids),max_completion_tokens=budget,sampling=plan['sampling'],official_extraction_style=plan['official_extraction_style'],last_token_ids=list(completion.token_ids[-8:]))
      assert value['prompt_tokens']+value['completion_tokens']<=32768 and value['completion_tokens']<=16384
      target.write(json.dumps(value,ensure_ascii=False)+'\n');cached[p['id']]=value
     target.flush();os.fsync(target.fileno())
     write(out/'generation_progress.json',dict(status='generating',generated=len(cached),total=len(data),updated_at=time.time()))
     waiter=read(out/'generation_handoff_request.json')
     if tp==1 and len(cached)<len(data) and live(waiter):
      write(out/'single_gpu_handoff.json',dict(status='yielded_after_durable_batch',generated=len(cached),waiting_process=waiter,time=time.time()))
      print('GENERATION_HANDED_OFF',name,len(cached),flush=True)
      return
 assert set(cached)==set(plan['problem_ids'])
 write(out/'generation_complete.json',dict(status='complete',rows=len(data),generation_sha256=sha(raw),data_sha256=sha(plan['data_path']),finished_at=time.time()))
 print('OFFICIAL_GENERATION_COMPLETE',name,len(cached),flush=True)
if __name__=='__main__':
 out=ROOT/sys.argv[1]
 with (out/'generation.lock').open('a') as lock:
  try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  except BlockingIOError:
   write(out/'generation_handoff_request.json',dict(**identity(os.getpid()),requested_at=time.time()))
   fcntl.flock(lock,fcntl.LOCK_EX)
  try:main(sys.argv[1])
  except BaseException as e:write(out/'generation_failure.json',dict(error=repr(e),time=time.time()));raise
