import pytest

from loopai.skills.ObtainerCLI.code_distill.common import extract_code, native_answer, prompt_for, split_answer
from loopai.skills.ObtainerCLI.code_distill.prepare import NearDuplicateIndex, platform_keys, validate_structure


def example():
    return dict(id='taco:1',source='taco',split='train',question='Read two numbers and print their sum.',
        starter_code='',test_type='stdio',tests={'inputs':['1 2','2 4','8 9'],'outputs':['3','6','17']},
        reference_solutions=['print(sum(map(int,input().split())))'])


def test_native_reasoning_and_final_code_remain_verbatim():
    message={'reasoning_content':'  Reasoning\nwith whitespace.  ',
        'content':'\n```python\nprint(1)\n```\n'}
    result=native_answer(message,'stop')
    assert split_answer(result)==(message['reasoning_content'],message['content'])
    assert extract_code(result)=='print(1)\n'


@pytest.mark.parametrize('message,finish',[
    ({'reasoning_content':'think','content':'```python\nprint(1)\n```'},'length'),
    ({'content':'```python\nprint(1)\n```'},'stop'),
    ({'reasoning_content':'x','reasoning':'y','content':'a'},'stop'),
    ({'reasoning_content':'x','content':'<think>y</think>z'},'stop'),
])
def test_incomplete_or_conflicting_reasoning_is_rejected(message,finish):
    with pytest.raises(ValueError):
        native_answer(message,finish)


@pytest.mark.parametrize('final',[
    '```python\nprint(1)',
    '```python\nprint(1)\n```\n```python\nprint(2)\n```',
    '```cpp\nint main(){}\n```',
    '```python\ndef bad(\n```',
])
def test_extraction_rejects_partial_multiple_or_wrong_language(final):
    with pytest.raises((ValueError,SyntaxError)):
        extract_code('<think>reason</think>'+final)


def test_hidden_tests_and_reference_are_absent_from_prompt():
    row=example()
    row['reference_solutions']=['secret_reference_body_xyz']
    row['tests']['outputs']=['secret_gold_output_xyz']*3
    prompt=prompt_for(row)
    assert row['question'] in prompt
    assert 'secret_' not in prompt


def test_unique_implementation_can_be_extracted_without_rewriting_answer():
    answer='<think>reason</think>```python\ndef f(x):\n    return x+1\n```\nExample:\n```python\nprint(f(1))\n```'
    assert extract_code(answer)=='def f(x):\n    return x+1\n'
    assert answer.endswith('print(f(1))\n```')
    with pytest.raises(ValueError):
        extract_code(answer+'\n```python\ndef f(x):\n    return x+2\n```')
    with pytest.raises(ValueError):
        extract_code(answer+'\n```python\nf = lambda x: 3\n```')
    with pytest.raises(ValueError):
        extract_code(answer,{'test_type':'stdio'})


def test_distinct_case_gate_rejects_duplicate_or_conflicting_tests():
    row=example()
    row['tests']={'inputs':['1','1','1'],'outputs':['2','2','2']}
    assert validate_structure(row)=='fewer_than_three_distinct_tests'
    row['tests']={'inputs':['1','1','1'],'outputs':['2','3','2']}
    assert validate_structure(row)=='conflicting_test_outputs'


def test_special_checker_and_test_split_fail_closed():
    row=example()
    row['tests']['checker']='print(1)'
    assert validate_structure(row)=='unsupported_checker_or_test_format'
    row['split']='test'
    assert validate_structure(row)=='not_authorized_train_source'


def test_original_platform_aliases_and_url_match():
    row=example()
    row.update(source='codeforces',source_problem_id='1951/F',metadata={'aliases':['1952/E']})
    assert platform_keys(row)=={'codeforces:1951/f','codeforces:1952/e'}
    assert 'codeforces:1951/f' in platform_keys({'url':'https://codeforces.com/contest/1951/problem/F'})


def test_benchmark_containment_detects_prompt_wrappers():
    text='Write a Python function that returns the length of the longest strictly increasing subsequence in a given list of integers.'
    index=NearDuplicateIndex();index.add(text,'eval-task')
    assert index.match('Problem statement: '+text+' Return the required result.',0.86,containment=True)=='eval-task'
    assert index.match('Read a matrix and print the sum of each row.',0.86,containment=True) is None


def test_long_wrappers_do_not_hide_benchmark_behind_rare_shingles():
    target=' '.join('unique'+str(i) for i in range(20))
    index=NearDuplicateIndex();index.add(target,'benchmark');index.add(target,'duplicate')
    distractors=[' '.join('distractor'+str(i)+'word'+str(j) for j in range(4)) for i in range(60)]
    for text in distractors:
        index.add(text,'short')
    assert index.match(target+' '+' '.join(distractors),0.86,containment=True)=='benchmark'


def test_dataflow_cache_preserves_exact_float_tests_and_large_integers(tmp_path):
    import pandas as pd
    from loopai.skills.ObtainerCLI.code_distill.common import read_jsonl
    from loopai.skills.ObtainerCLI.code_distill.operators import ExactJSONFileStorage
    original={'question':'Keep the original test values.','tests':{'outputs':[3.141592653589793,10**30+1,True,'001']}}
    storage=ExactJSONFileStorage(first_entry_file_name=str(tmp_path/'input.jsonl'),
        cache_path=str(tmp_path/'cache'),file_name_prefix='test',cache_type='jsonl')
    path=storage.write(pd.DataFrame([original]))
    assert list(read_jsonl(path))==[original]


def test_float_output_cannot_crash_or_match_arbitrary_precision_integer_gold():
    from loopai.skills.ObtainerCLI.code_distill.judge import _equal
    enormous=10**1000
    assert _equal(enormous,enormous)
    assert not _equal(1.0,enormous)
    assert not _equal(enormous,1.0)
