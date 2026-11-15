import json
import threading
from types import SimpleNamespace

import pytest

from loopai.skills.ObtainerCLI.code_distill import serving


def teacher(tmp_path,status=200,finish='stop'):
    value=serving.CodeServing.__new__(serving.CodeServing)
    value.log=tmp_path/'requests.jsonl'
    value.lock=threading.Lock()
    value.cache,value.records={},{}
    value.headers={};value.timeout=(1,1);value.api_url='http://unused.local/v1/chat/completions'
    value.max_workers=2;value.model_name='test-teacher'
    value.body=lambda payload:({'model':value.model_name,'messages':payload,'max_tokens':16252},100)
    response=SimpleNamespace(ok=status==200,status_code=status,json=lambda:{'choices':[{
        'finish_reason':finish,'message':{'reasoning_content':'Reason carefully.','content':'```python\nprint(1)\n```'}}],
        'usage':{'total_tokens':200}})
    value.calls=0
    def post(*args,**kwargs):
        value.calls+=1
        return response
    value.session=SimpleNamespace(post=post)
    return value


def test_outage_does_not_commit_rejection_and_recovery_can_resume(tmp_path,monkeypatch):
    monkeypatch.setattr(serving.time,'sleep',lambda seconds:None)
    value=teacher(tmp_path,status=503)
    with pytest.raises(RuntimeError,match='infrastructure failed'):
        value.generate_from_input(['question'])
    records=[json.loads(line) for line in value.log.open()]
    assert len(records)==4 and not any(record['terminal'] for record in records)
    assert value.cache=={}
    value.session=teacher(tmp_path).session
    output=value.generate_from_input(['question'])
    assert output==['<think>Reason carefully.</think>```python\nprint(1)\n```']


def test_truncated_completion_is_rejected_without_a_second_rollout(tmp_path):
    value=teacher(tmp_path,finish='length')
    assert value.generate_from_input(['question'])==['']
    assert value.generate_from_input(['question'])==['']
    assert value.calls==1
    assert json.loads(value.log.read_text())['terminal'] is True


def test_authentication_failure_stays_pending(tmp_path):
    value=teacher(tmp_path,status=401)
    with pytest.raises(RuntimeError):
        value.generate_from_input(['question'])
    assert value.calls==1 and value.cache=={}
    assert json.loads(value.log.read_text())['terminal'] is False
