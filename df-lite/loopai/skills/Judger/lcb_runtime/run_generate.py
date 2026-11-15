"""Instrument the frozen generator for model verification, with its sampling intact."""
import boot
import sys
from common import ROOT,read,write
from official_imports import load_exports


def main(name):
    from importlib.metadata import version
    if version('vllm')!='0.10.2' or version('transformers')!='4.57.1':
        raise RuntimeError('Validated generation requires vllm0.10.2 and transformers4.57.1')
    load_exports()
    import lcb_runner.runner.vllm_runner as official
    original=official.LLM
    def checked_llm(*args,**kwargs):
        if kwargs.get('enable_prefix_caching') is not False:
            raise RuntimeError('The validated Judger preset requires prefix caching disabled')
        if kwargs.get('tensor_parallel_size')!=1:raise RuntimeError('One GPU per model is required')
        kwargs['worker_cls']='verified_worker.VerifiedWorker'
        llm=original(*args,**kwargs)
        proof=llm.collective_rpc('verify_output_head',args=(read(ROOT/name/'eval_plan.json')['model'],))
        if not all(v['full_lm_head_verified'] for v in proof):raise RuntimeError('Model verification failed')
        write(ROOT/name/'model_validation.json',dict(status='passed',proof=proof))
        return llm
    official.LLM=checked_llm
    from generate import main as generate
    generate(name)


if __name__=='__main__':main(sys.argv[1])
