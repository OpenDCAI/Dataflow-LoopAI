"""Behavior and confinement checks for the actual Linux execution worker."""
import json
import os
from pathlib import Path
import tempfile

import pytest

from loopai.skills.ObtainerCLI.code_distill.judge import judge, _prepare_chroot


def stdio(inputs, outputs):
    return {'test_type': 'stdio', 'tests': {'inputs': inputs, 'outputs': outputs}}


def test_correct_wrong_and_all_cases():
    row = stdio(['2 3\n', '4 5\n'], ['5', '9'])
    good = judge(row, 'a,b=map(int,input().split()); print(a+b)', timeout=3)
    assert good['accepted'] and good['tests_run'] == good['tests_total'] == 2
    assert good['sandbox']['seccomp']
    assert good['sandbox']['landlock'] or good['sandbox']['chroot']
    bad = judge(row, 'print(5)', timeout=3)
    assert not bad['accepted'] and bad['failed_case'] == 1


def test_real_stdin_buffer_and_os_read_and_output_fd():
    row = stdio(['3 7\n'], ['10'])
    for source in [
        'import sys\na,b=map(int,sys.stdin.buffer.read().split()); sys.stdout.buffer.write(str(a+b).encode())',
        'import os\na,b=map(int,os.read(0,100).split()); os.write(1,str(a+b).encode())',
    ]:
        assert judge(row, source, timeout=3)['accepted']


def test_repeated_cases_receive_fresh_global_namespace_and_stdin():
    row = stdio(['x\n', 'x\n', 'x\n'], ['1 x'] * 3)
    source = "counter=globals().get('counter',0)+1\nprint(counter,input())"
    assert judge(row, source, timeout=3)['accepted']


def test_timeout_and_exception_and_empty_tests():
    assert judge(stdio([''], ['']), 'while True: pass', timeout=.2)['reason'] == 'timeout'
    assert not judge(stdio([''], ['']), 'raise ValueError("bad")', timeout=3)['accepted']
    assert judge(stdio([], []), 'pass')['reason'] == 'empty_tests'
    assert judge(stdio([''], []), 'pass')['reason'] == 'mismatched_test_counts'


def test_function_and_solution_class_and_json_args():
    tests = {'inputs': [[2, 3], [4, 5]], 'outputs': [5, 9], 'fn_name': 'add'}
    row = {'test_type': 'function', 'tests': tests}
    assert judge(row, 'def add(a,b): return a+b', timeout=3)['accepted']
    assert judge(row, 'class Solution:\n def add(self,a,b): return a+b', timeout=3)['accepted']
    row['tests']['inputs'] = ['[2,3]', '[4,5]']
    assert judge(row, 'def add(a,b): return a+b', timeout=3)['accepted']


def test_types_and_order_are_not_erased():
    row = {'test_type': 'function', 'tests': {'inputs': [[0]], 'outputs': [True], 'fn_name': 'f'}}
    assert not judge(row, 'def f(x): return 1', timeout=3)['accepted']
    row['tests']['outputs'] = ['1']
    assert not judge(row, 'def f(x): return 1', timeout=3)['accepted']
    row['tests']['outputs'] = [[1, 2]]
    assert not judge(row, 'def f(x): return [2,1]', timeout=3)['accepted']
    assert not judge(stdio([''], ['YES NO']), 'print("NO YES")', timeout=3)['accepted']


def test_stdout_numeric_tolerance_keeps_big_integer_accuracy():
    assert judge(stdio([''], ['0.333333333']), 'print(1/3)', timeout=3)['accepted']
    assert not judge(stdio([''], ['1000000000000000001']), 'print(1000000000000000000)', timeout=3)['accepted']
    assert not judge(stdio([''], ['1']), 'print(1.00000001)', timeout=3)['accepted']


def test_pytest_collects_all_parameterized_tests_and_rejects_zero_skips_failures():
    test_code = ('import pytest\nfrom solution import f\n'
                 '@pytest.mark.parametrize("x,y",[(1,2),(2,3),(3,4)])\n'
                 'def test_f(x,y): assert f(x)==y\n')
    row = {'test_type': 'pytest', 'tests': {'code': test_code}}
    result = judge(row, 'def f(x): return x+1', timeout=5)
    assert result['accepted'] and result['tests_run'] == result['tests_total'] == 3
    assert not judge(row, 'def f(x): return 2', timeout=5)['accepted']
    row['tests']['code'] = 'def helper(): pass'
    assert judge(row, 'pass')['reason'] == 'empty_tests'
    row['tests']['code'] = 'import pytest\n@pytest.mark.skip\ndef test_skip(): assert False'
    assert not judge(row, 'pass', timeout=5)['accepted']


def test_mbpp_setup_after_solution_and_asserts_all_run():
    row = {'test_type': 'function', 'tests': {'setup': 'value=Node(3)',
           'code': 'assert value.x == 3\nassert f(2)==4\nassert f(3)==6\n'}}
    source = 'class Node:\n def __init__(self,x): self.x=x\ndef f(x): return 2*x'
    result = judge(row, source, timeout=3)
    assert result['accepted'] and result['tests_run'] == 3
    row['tests']['code'] += 'assert f(4)==9\n'
    assert not judge(row, source, timeout=3)['accepted']


def test_reference_code_is_never_injected_into_solution_module():
    row = {'test_type': 'pytest', 'reference_solutions': ['def reference(): return 99'],
           'tests': {'code': 'from solution import reference\ndef test_reference(): assert reference()==99'}}
    assert not judge(row, 'def unrelated(): return 1', timeout=5)['accepted']


def test_filesystem_network_fork_signal_are_blocked(tmp_path):
    secret = tmp_path / 'private-marker.txt'
    secret.write_text('private marker')
    source = f'''import os, socket
attempts = [lambda: open({str(secret)!r}).read(), lambda: socket.socket(), os.fork, lambda: os.kill(os.getppid(), 0)]
for attempt in attempts:
    try:
        attempt()
    except (OSError, PermissionError):
        continue
    raise RuntimeError("sandbox operation unexpectedly allowed")
print("blocked")
'''
    result = judge(stdio([''], ['blocked']), source, timeout=3)
    assert result['accepted'], result
    assert result['sandbox']['uid'] != 0


def test_checker_is_explicitly_unsupported():
    row = stdio(['1'], ['1'])
    row['tests']['checker'] = 'some checker'
    assert judge(row, 'print(1)')['reason'] == 'unsupported_checker'


def test_chroot_job_cannot_read_another_jobs_directory():
    jail = _prepare_chroot()
    with tempfile.TemporaryDirectory(prefix='private-job-test-', dir=jail / 'work') as directory:
        path = Path(directory)
        (path / 'marker').write_text('another job')
        os.chown(path, 3000000 + os.getpid(), 3000000 + os.getpid())
        path.chmod(0o700)
        internal = '/' + str((path / 'marker').relative_to(jail))
        source = (f'try:\n open({internal!r}).read()\n'
                  'except OSError:\n print("denied")\n'
                  'else:\n print("leaked")\n')
        assert judge(stdio([''], ['denied']), source, timeout=3)['accepted']


def test_real_downloaded_source_samples():
    root = Path('outputs/code_distill_20261027/acquisition')
    samples = [(root / 'kodcode/candidates.jsonl'), (root / 'mbpp/candidates.jsonl'),
               (root / 'apps/sample_function.json')]
    for path in samples:
        if not path.exists():
            continue
        row = json.loads(path.open().readline() if path.suffix == '.jsonl' else path.read_text())
        result = judge(row, row['reference_solutions'][0], timeout=10)
        assert result['accepted'], (path, result)
