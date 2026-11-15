import pytest
from loopai.skills.ObtainerCLI.math_distill.student_filter import aggregate_trials, score_student_response
from loopai.skills.ObtainerCLI.math_distill.common import write_jsonl
from loopai.skills.ObtainerCLI.math_distill.pipeline import MathDistillationPipeline

def trials(correct_count):
    return [dict(sample=i,seed=100+i,correct=i<correct_count) for i in range(8)]

@pytest.mark.parametrize('correct_count',range(9))
def test_remove_exactly_all_eight_correct(correct_count):
    result=aggregate_trials(trials(correct_count))
    assert result['keep'] == (correct_count<8)
    assert result['correct_count']==correct_count

def test_missing_duplicate_or_infrastructure_failure_cannot_be_a_completed_trial_set():
    for invalid in [trials(8)[:7],trials(8)[:7]+[trials(8)[0]],
                    trials(7)[:7]+[dict(sample=7,seed=107,correct=None)]]:
        with pytest.raises(ValueError):aggregate_trials(invalid)
    reused=trials(8);reused[7]['seed']=100
    with pytest.raises(ValueError):aggregate_trials(reused)

def test_student_correctness_uses_final_math_and_does_not_require_teacher_thinking_format():
    assert score_student_response(r'Final: \boxed{0.5}','stop',r'\frac{1}{2}')['correct']
    assert not score_student_response(r'<think>Try \boxed{42}</think>\boxed{41}','stop','42')['correct']
    assert not score_student_response(r'\boxed{42}','length','42')['correct']
    assert not score_student_response(r'\boxed{\{1,2\}}','stop','(1,2)')['correct']
    with pytest.raises(ValueError):score_student_response(r'\boxed{42}',None,'42')

class Serving:
    def __init__(self,outputs):self.outputs=outputs
    def generate_from_input(self,user_inputs,**kwargs):return self.outputs
    def evidence(self,prompt):return dict(request_sha256='test',finish_reason='stop',usage={})

def test_difficulty_stage_sees_only_teacher_verified_answers_and_accounts_for_removal(tmp_path):
    rows=[dict(id='a',source='math_train',question='Compute 6 times 7.',quality_payload='a',**{'gold answer':'42'}),
          dict(id='b',source='gsm8k',question='Compute 2 plus 3.',quality_payload='b',**{'gold answer':'5'})]
    path=tmp_path/'input.jsonl';write_jsonl(path,rows)
    class Difficulty:
        verdicts=[]
        def run(self,storage):
            frame=storage.read('dataframe')
            assert list(frame['id'])==['a']
            self.verdicts=[dict(id='a',source='math_train',correct_count=8,rollout_count=8,keep=False)]
            storage.write(frame.iloc[:0].copy())
    pipeline=MathDistillationPipeline(path,tmp_path/'run',
        Serving([r'<think>Six groups.</think>\boxed{42}',r'<think>Add.</think>\boxed{4}']),
        Serving(['{"judgement_test":true}']*2),student_filter=Difficulty())
    report=pipeline.forward()
    assert report['accepted']==0 and report['rejected']==2
    assert report['rejection_reasons']['student_all8_correct']==1
