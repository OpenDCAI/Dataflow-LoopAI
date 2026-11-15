import json

import pytest

from loopai.skills.ObtainerCLI.math_distill.common import final_answer, math_equal, write_jsonl
from loopai.skills.ObtainerCLI.math_distill.operators import OriginalQuestionPrompt, StrictReasoningQuestionFilter
from loopai.skills.ObtainerCLI.math_distill.pipeline import MathDistillationPipeline
from loopai.skills.ObtainerCLI.math_distill.serving import serialize_native


def test_only_final_response_can_satisfy_reference():
    assert final_answer(r'<think>First try \boxed{42}.</think>Final: \boxed{41}') == '41'
    assert not math_equal('42', final_answer(r'<think>Try \boxed{42}.</think>\boxed{41}'))
    assert math_equal(r'\frac{1}{2}', '0.5')
    assert not math_equal('1,2', '1')
    assert not math_equal('x=2,y=3', 'x=2')


def test_conic_expression_symbols_do_not_become_latin_variable_products():
    assert math_equal('pm*sqrt(2)',r'\pm\sqrt{2}','conic10k')
    assert not math_equal('pm*sqrt(2)',r'p*m*\sqrt{2}','conic10k')
    assert not math_equal('pm*sqrt(2)',r'\sqrt{2}','conic10k')
    assert math_equal('pi/2',r'\frac{\pi}{2}','conic10k')
    assert not math_equal('pi/2','p*i/2','conic10k')
    assert math_equal('x**2+y**2=1','x^2+y^2=1','conic10k')


def test_answer_containers_and_assignment_bindings_must_survive():
    assert not math_equal('(1,2)',r'\{1,2\}')
    assert not math_equal('(1,2)','1,2')
    assert not math_equal('[1,2]','(1,2)')
    assert not math_equal('(1,2,3)','(3,2,1)')
    assert not math_equal('x=2,y=3','2,3')
    assert not math_equal('x=2,y=3','3,2')
    assert math_equal('(1,2)','(1,2)')
    assert math_equal('{1,2}','{2,1}')
    assert math_equal('x=2,y=3','y=3,x=2')
    assert not math_equal('x=2','2')
    assert not math_equal('x+y=4','4')
    assert not math_equal('y=2*x+3','2*x+3')
    assert math_equal('x+y=4','2*x+2*y=8')


@pytest.mark.parametrize('answer', [
    r'<think>Working</think>\boxed{\frac{1}{2}',
    r'<think>Working</think>\boxed{}',
    r'<think>Working \boxed{2}</think>No final answer.',
    r'<think></think>\boxed{2}',
    r'<think>Working</think>\boxed{2} or \boxed{3}',
    r'<think>Working</think>\boxed{2} unfinished...',
])
def test_rejects_incomplete_or_ambiguous_training_targets(answer):
    with pytest.raises(ValueError):
        final_answer(answer)


def test_truncated_api_response_is_never_repaired_into_training_target():
    with pytest.raises(ValueError, match='incomplete_completion'):
        serialize_native({'reasoning_content':'valid reasoning', 'content':r'\boxed{2}'}, 'length')
    message = {'reasoning_content':'Verbatim reasoning.\n', 'content':r'Final: \boxed{2}'}
    assert serialize_native(message, 'stop') == '<think>Verbatim reasoning.\n</think>Final: \\boxed{2}'


def test_quality_parser_fails_closed_on_malformed_true_substrings():
    operator = StrictReasoningQuestionFilter(prompt_template=OriginalQuestionPrompt())
    assert not operator.ResolveResponse('This is not true; judgement_test: false')
    assert not operator.ResolveResponse('{"judgement_test":"true"}')
    assert operator.ResolveResponse('{"judgement_test":true,"reason":"complete"}')


class FakeServing:
    def __init__(self, outputs):
        self.outputs, self.seen = outputs, []

    def generate_from_input(self, user_inputs, **kwargs):
        self.seen.extend(user_inputs)
        assert len(user_inputs) == len(self.outputs)
        return self.outputs

    def evidence(self, prompt):
        return {'request_sha256':'test', 'finish_reason':'stop', 'usage':{'total_tokens':200}}


def test_pipeline_hides_gold_and_rejects_wrong_native_answer(tmp_path):
    rows = [dict(id='a', source='math_train', question='Compute 6 times 7.', **{'gold answer':'42'}),
            dict(id='b', source='gsm8k', question='Compute 2 plus 3.', **{'gold answer':'5'})]
    for row in rows:
        row['quality_payload'] = json.dumps({'question':row['question'], 'reference_answer':row['gold answer']})
    path = tmp_path / 'input.jsonl'
    write_jsonl(path, rows)
    teacher = FakeServing([r'<think>Six groups of seven.</think>\boxed{42}',
                           r'<think>Add them.</think>\boxed{4}'])
    judge = FakeServing(['{"judgement_test":true}']*2)
    report = MathDistillationPipeline(path, tmp_path / 'run', teacher, judge).forward()
    assert teacher.seen == [row['question'] for row in rows]
    assert 'reference_answer' in judge.seen[0]
    assert report['accepted'] == 1 and report['rejected'] == 1
    result = json.loads((tmp_path / 'run/final.jsonl').read_text())
    assert set(result) == {'question','gold answer','answer'}
    assert result['gold answer'] == '42'
    assert result['answer'] == teacher.outputs[0]


def test_resume_recovers_partial_tail_without_regenerating_completed_response(tmp_path,monkeypatch):
    from types import SimpleNamespace
    import loopai.skills.ObtainerCLI.math_distill.serving as module
    entry = SimpleNamespace(model_name='test-model',base_url='http://unused/v1',maxworker=64,
                            resolved_api_key=lambda:'test-key')
    pool = SimpleNamespace(resolve_role_entry=lambda role:(entry,None,None))
    monkeypatch.setattr(module,'StarterModelPool',lambda config:pool)
    monkeypatch.setattr(module,'load_starter_system_config_sync',lambda **kwargs:None)
    monkeypatch.setattr(module,'tokenizer',lambda:SimpleNamespace(apply_chat_template=lambda *args,**kwargs:[1,2,3]))
    serving = module.MathServing(tmp_path,mode='quality',max_workers=1)
    response = SimpleNamespace(status_code=200,json=lambda:{'choices':[
        {'message':{'content':'{"judgement_test":true}'},'finish_reason':'stop'}],
        'usage':{'prompt_tokens':3,'completion_tokens':8,'total_tokens':11}})
    monkeypatch.setattr(serving.session,'post',lambda *args,**kwargs:response)
    assert serving.generate_from_input(['A complete question']) == ['{"judgement_test":true}']
    with serving.log.open('ab') as stream:
        stream.write(b'{"interrupted')
    resumed = module.MathServing(tmp_path,mode='quality',max_workers=1)
    def no_network(*args,**kwargs):
        raise AssertionError('Completed response was regenerated')
    monkeypatch.setattr(resumed.session,'post',no_network)
    assert resumed.generate_from_input(['A complete question']) == ['{"judgement_test":true}']
    assert resumed.log.read_bytes().endswith(b'\n')
    assert list(tmp_path.glob('*.interrupted-*.bin'))
