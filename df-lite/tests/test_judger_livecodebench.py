"""Regression coverage for the protocol errors found in the live experiment."""
import asyncio
import json
import os
from pathlib import Path
import sys

import pytest

from loopai.skills.Judger.catalog import evaluators
from loopai.skills.Judger.livecodebench import evaluate


def write_rows(path, records):
    path.write_text(''.join(json.dumps(row)+'\n' for row in records))
    return path


@pytest.fixture
def model():
    value=os.getenv('LCB_TEST_MODEL')
    if not value:pytest.skip('LCB_TEST_MODEL supplies an existing local tokenizer for confined CPU integration tests')
    return value


def execution_row(ident):
    return dict(id=ident,code='def f(x): return x * 2',input='f(3)',output='6')


def answer(ident, text):
    return dict(id=ident,raw_prediction=text,finish_reason='stop',completion_tokens=30,thinking_prefill='<think>\n')


def test_catalog_includes_existing_bird_and_four_lcb_scenarios():
    data=evaluators()
    assert data[0]['id']=='bird-text2sql-official-ex'
    lcb=[entry for entry in data if entry['benchmark']=='livecodebench']
    assert {entry['scenario'] for entry in lcb}=={'codeexecution','testoutputprediction','codegeneration','selfrepair'}
    assert all(entry['defaults']['enable_prefix_caching'] is False for entry in lcb)


def test_full_reasoning_is_preserved_before_official_execution_extraction(tmp_path, model):
    data=write_rows(tmp_path/'data.jsonl',[execution_row('good'),execution_row('bad')])
    predictions=write_rows(tmp_path/'predictions.jsonl',[
        answer('good','[ANSWER]\nassert f(3) == 6\n[/ANSWER]\n</think>\n6'),
        answer('bad','[ANSWER]\nassert f(3) == 7\n[/ANSWER]\n</think>\n7')])
    report=evaluate(scenario='codeexecution',model=model,data_path=data,predictions=predictions,
                    output_dir=tmp_path/'result',diagnostic_limit=2)
    assert report['passed']==1 and report['rows']==2 and report['diagnostic'] is True
    assert report['mode']=='score_existing' and report['generation_profile_verified'] is False
    scores=[json.loads(line) for line in Path(report['scores_path']).read_text().splitlines()]
    assert all(row['extraction_profile']=='official_full_output_v2' for row in scores)
    assert all(row['sandbox']['seccomp'] and row['sandbox']['uid']!=0 for row in scores)
    assert evaluate(scenario='codeexecution',model=model,data_path=data,predictions=predictions,
                    output_dir=tmp_path/'result',diagnostic_limit=2)==report
    predictions.write_text(predictions.read_text().replace('== 7','== 6'))
    with pytest.raises(ValueError,match='Resume contract changed'):
        evaluate(scenario='codeexecution',model=model,data_path=data,predictions=predictions,
                 output_dir=tmp_path/'result',diagnostic_limit=2)


def test_test_output_uses_structural_values_not_character_equality(tmp_path, model):
    row=dict(question_id='q',test_id=1,question_content='Return a list',starter_code='def f(x):\n    pass',
             test=json.dumps([dict(input='0',output='[1, 2]',testtype='functional')]))
    data=write_rows(tmp_path/'data.jsonl',[row])
    predictions=write_rows(tmp_path/'predictions.jsonl',[
        answer('testoutputprediction:q:1','assert f(0) == [1,2]\n</think>\n[1,2]')])
    report=evaluate(scenario='testoutputprediction',model=model,data_path=data,predictions=predictions,
                    output_dir=tmp_path/'result',diagnostic_limit=1)
    assert report['passed']==report['rows']==1


def code_row(ident):
    return dict(platform='atcoder',question_id=ident,question_title='Add',
                question_content='Read two integers from stdin and print their sum.',starter_code='',
                public_test_cases=json.dumps([dict(input='1 2\n',output='3\n',testtype='stdin')]),
                private_test_cases='[]',metadata='{}')


def test_codegen_and_selfrepair_use_real_tests_and_carry_successful_original(tmp_path, model):
    data=write_rows(tmp_path/'data.jsonl',[code_row('good'),code_row('bad')])
    correct='</think>\n```python\na,b=map(int,input().split());print(a+b)\n```'
    initial=write_rows(tmp_path/'initial.jsonl',[
        answer('livecodebench:atcoder:good',correct),answer('livecodebench:atcoder:bad','```python\nprint(0)\n```')])
    original=evaluate(scenario='codegeneration',model=model,data_path=data,predictions=initial,
                      output_dir=tmp_path/'first',diagnostic_limit=2)
    assert original['passed']==1
    repairs=write_rows(tmp_path/'repairs.jsonl',[answer('livecodebench:atcoder:bad',correct)])
    report=evaluate(scenario='selfrepair',model=model,data_path=data,initial_predictions=initial,predictions=repairs,
                    output_dir=tmp_path/'repair',diagnostic_limit=2)
    assert report['passed']==2 and report['initial_passed']==1 and report['newly_repaired']==1
    assert report['repair_attempts']==1 and report['selfrepair_denominator']==2
    generated={row['id']:row for row in (json.loads(line) for line in Path(report['predictions_path']).read_text().splitlines())}
    assert generated['livecodebench:atcoder:good']['raw_prediction']==correct
    assert generated['livecodebench:atcoder:good']['reused_first_attempt'] is True


@pytest.mark.parametrize('kind',['duplicate','inference_error'])
def test_invalid_predictions_do_not_publish_benchmark_metrics(tmp_path, model, kind):
    data=write_rows(tmp_path/'data.jsonl',[execution_row('q')])
    item=answer('q','[ANSWER] assert f(3) == 6 [/ANSWER]')
    predictions=write_rows(tmp_path/'predictions.jsonl',[item,item] if kind=='duplicate' else [dict(item,error='backend unavailable')])
    output=tmp_path/'result'
    with pytest.raises(ValueError if kind=='duplicate' else RuntimeError,
                       match='Duplicate prediction ID' if kind=='duplicate' else 'inference failure'):
        evaluate(scenario='codeexecution',model=model,data_path=data,predictions=predictions,
                 output_dir=output,diagnostic_limit=1)
    assert not (output/'final_report.json').exists()
    assert json.loads((output/'failure.json').read_text())['metrics_published'] is False


def test_mcp_catalog_is_read_only_and_unknown_evaluator_fails(tmp_path):
    pytest.importorskip('mcp')
    from loopai.mcp.judger import create_server
    from loopai.skills.Judger.mcp_subagent import JudgerJobs
    async def run():
        server=create_server(JudgerJobs(tmp_path/'jobs',Path(__file__).resolve().parents[1]))
        result=await server.call_tool('judger_evaluators',{})
        assert not result.isError and len(result.structuredContent['evaluators'])==5
        unknown=await server.call_tool('judger_start',dict(evaluator='does-not-exist'))
        assert unknown.isError and 'Unknown Judger evaluator' in unknown.structuredContent['error']['reason']
    asyncio.run(run())
