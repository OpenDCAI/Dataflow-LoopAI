"""Prepare local official data with pinned prompts, never downloading a dataset."""
import boot
from pathlib import Path
from types import SimpleNamespace
import json,sys
from common import ROOT,read,write,rows,sha
from official_imports import load_exports
load_exports()
from lcb_runner.lm_styles import LMStyle
from lcb_runner.prompts.code_execution import format_prompt_execution_cot,make_cot_output_prompt
from lcb_runner.prompts.test_output_prediction import format_prompt_test_output
from lcb_runner.prompts.code_generation import format_prompt_generation


def main():
    from transformers import AutoTokenizer
    contract=read(ROOT/'contract.json');scenario=contract['scenario'];native=contract['native_thinking']
    tokenizer=AutoTokenizer.from_pretrained(contract['model'],local_files_only=True)
    source=rows(ROOT/'data/source.jsonl');prepared=[];index={}
    def chat(messages):
        return tokenizer.apply_chat_template(messages,tokenize=False,add_generation_prompt=True)+'<think>\n'
    raw_path=ROOT/'data/codegeneration_raw.jsonl'
    with raw_path.open('wb') as raw:
        for item in source:
            question=SimpleNamespace(**item)
            if scenario=='codeexecution':
                ident='codeexecution:'+str(item['id'])
                prompt=chat(format_prompt_execution_cot(question,LMStyle.OpenAIChat)) if native else make_cot_output_prompt((item['code'],item['input']))
                extra=dict(reference=item)
            elif scenario=='testoutputprediction':
                question.test=[SimpleNamespace(**case) for case in json.loads(item['test'])]
                ident=f'testoutputprediction:{item["question_id"]}:{item["test_id"]}'
                formatted=format_prompt_test_output(question,LMStyle.OpenAIChat if native else LMStyle.StarCoderInstruct)
                prompt=chat(formatted) if native else formatted
                extra=dict(reference=item)
            else:
                ident=f'livecodebench:{item["platform"]}:{item["question_id"]}'
                formatted=format_prompt_generation(question,LMStyle.OpenAIChat if native else LMStyle.GenericBase)
                prompt=chat(formatted) if native else formatted
                body=(json.dumps(item,ensure_ascii=False)+'\n').encode()
                index[ident]=dict(file=str(raw_path),offset=raw.tell(),length=len(body));raw.write(body)
                extra=dict(question=item['question_content'],starter_code=item.get('starter_code',''))
            count=len(tokenizer.encode(prompt,add_special_tokens=False))
            if count>=32768:raise ValueError('Official prompt exceeds context: '+ident)
            prepared.append(dict(id=ident,benchmark=scenario if scenario in ('codeexecution','testoutputprediction') else 'livecodebench',
                chat_prompt=prompt,prompt_tokens=count,max_completion_tokens=min(16384,32768-count),**extra))
    assert len({p['id'] for p in prepared})==len(prepared),'Duplicate benchmark IDs'
    data=ROOT/'data/problems.jsonl';data.write_text(''.join(json.dumps(p,ensure_ascii=False)+'\n' for p in prepared))
    write(ROOT/'data/lcb_test_index.json',index);(ROOT/'data/small_tests.jsonl').write_text('')
    phase='predictions' if scenario in ('codeexecution','testoutputprediction') else 'codegeneration'
    for name in (['model_'+phase,'model_selfrepair'] if scenario=='selfrepair' else ['model_'+phase]):
        folder=ROOT/name;folder.mkdir(exist_ok=True)
        path=ROOT/'model/repair_problems.jsonl' if name=='model_selfrepair' else data
        write(folder/'eval_plan.json',dict(id=name,model_id='model',model=contract['model'],native_thinking=native,
            data_path=str(path),problem_ids=[p['id'] for p in prepared],sampling=contract['profile']['sampling'],
            stop=None if native else ['###'],official_extraction_style='OpenAIChat' if native or phase=='predictions' else 'GenericBase',
            total_context=32768,max_generation_tokens=16384))
    (ROOT/'model').mkdir(exist_ok=True)
    write(ROOT/'preparation.json',dict(status='complete',rows=len(prepared),data_sha256=sha(data),ids=[p['id'] for p in prepared]))

if __name__=='__main__':main()
