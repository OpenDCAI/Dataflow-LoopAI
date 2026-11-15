"""Real detached DataFlow jobs and stdio MCP with a deterministic Codex executable."""
import asyncio
import json
import os
import signal
import sys
import time
import tomllib
from pathlib import Path

import pytest

from loopai.skills.ObtainerCLI.acquisition_subagent import _ticks
from loopai.skills.ObtainerCLI.dataflow_subagent import DataFlowJobs


FAKE_CODEX = r'''
import json, os, subprocess, sys, time
from pathlib import Path
run = Path(os.environ['CODEX_HOME']).parent
state = json.loads((run / 'job.json').read_text())
mode = state['contract']['target']
attempt = state['attempt']
prompt = sys.stdin.read()
(run / f'invocation_{attempt}.json').write_text(json.dumps({
    'args': sys.argv[1:], 'home': os.environ['CODEX_HOME'], 'prompt': prompt,
    'operator_model': os.environ['DATAFLOW_OPERATOR_MODEL'],
    'operator_url': os.environ['DATAFLOW_OPERATOR_API_URL']}))
print(json.dumps({'type': 'thread.started', 'thread_id': 'session-' + state['job_id']}), flush=True)
if mode == 'slow':
    child = subprocess.Popen([sys.executable, '-c',
        'import signal,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(300)'])
    (run / 'child.pid').write_text(str(child.pid))
    time.sleep(300)
if mode == 'exit' or (mode == 'retry' and attempt == 1):
    print('intentional planning failure', file=sys.stderr)
    sys.exit(17)
(run / 'report.md').write_text('Trial and review evidence.')
result = dict(status='success', summary='Reviewed trial pipeline delivered.',
              details_path=str(run / 'report.md'), questions=[], error=None)
if mode == 'ask' and attempt <= 2:
    result.update(status='needs_input', summary='Need target contract.', questions=[
        dict(id='format', question='Which training format?', options=['alpaca', 'messages'])])
elif mode == 'failed':
    result.update(status='failed', error='Operator serving unavailable', summary='Planning blocked.')
elif mode == 'bad_result':
    result.pop('error')
elif mode == 'bad_path':
    result['details_path'] = '/etc/passwd'
else:
    pipeline = run / 'pipeline.py'
    pipeline.write_text('# trial fixture pipeline\n')
    rows = [json.loads(line) for line in (run / 'trial_input.jsonl').read_text().splitlines()]
    if mode == 'changed': rows[0]['raw_content'] = 'rewritten'
    if mode == 'reverse': rows.reverse()
    if mode == 'generated': rows = [dict(instruction='new question', input='', output='new answer')]
    if mode == 'empty': rows = []
    processed = run / 'trial_processed.jsonl'
    processed.write_text(''.join(json.dumps(dict(instruction=row.get('instruction', row.get('raw_content', '')),
        input='', output=row.get('output', 'improved answer'), quality=5)) + '\n' for row in rows))
    weights = dict(D1=15, D2=25, D3=20, D4=12, D5=16, D6=12)
    review = dict(dimensions={name: dict(raw_score=4, weighted_score=weight,
        blocked=False, redlines=[], evidence=['pipeline and trial output']) for name, weight in weights.items()},
        total=100, decision='release')
    if mode == 'review_rejected':
        review['dimensions']['D1']['blocked'] = True
        review['decision'] = 'Blocked'
    if mode == 'bad_arithmetic': review['total'] = 99
    if mode != 'no_review':
        (run / 'pipeline_review.json').write_text(json.dumps(review))
        (run / 'pipeline_review.md').write_text('Six independent review findings.')
    delivery = dict(ok=True, mode='trial_run', pipeline_path=str(pipeline),
        processed_jsonl=str(processed), trial_rows_in=len((run / 'trial_input.jsonl').read_text().splitlines()),
        trial_rows_out=len(rows), full_processed_jsonl=None, full_rows_in=None, full_rows_out=None,
        stdout_tail='', errors=[], summary='Review release; trial delivered.')
    if mode == 'full_run': delivery.update(mode='full_run', full_rows_in=2, full_rows_out=2)
    if mode == 'planned_only': delivery.update(ok=False, mode='planned_only', errors=['review needs repair'])
    if mode == 'snapshot_changed': (run / 'full_input.jsonl').write_text('{}\n')
    if mode != 'no_delivery':
        (run / f'attempt_{attempt:03d}.delivery.json').write_text(json.dumps(delivery))
Path(sys.argv[sys.argv.index('--output-last-message') + 1]).write_text(json.dumps(result))
'''


@pytest.fixture
def jobs(tmp_path, monkeypatch):
    binary = tmp_path / 'codex'
    binary.write_text('#!' + sys.executable + '\n' + FAKE_CODEX)
    binary.chmod(0o700)
    for name, value in {
        'LOOPAI_CODEX_CLI': str(binary), 'LOOPAI_CODEX_API_URL': 'http://127.0.0.1:1/v1',
        'LOOPAI_CODEX_MODEL': 'test-model', 'LOOPAI_CODEX_API_KEY': 'test-secret-do-not-leak',
        'LOOPAI_PYTHON_EXECUTABLE': sys.executable,
        'DATAFLOW_OPERATOR_API_URL': 'http://127.0.0.1:1/v1',
        'DATAFLOW_OPERATOR_MODEL': 'test-operator', 'DF_API_KEY': 'test-operator-secret',
    }.items():
        monkeypatch.setenv(name, value)
    lake = tmp_path / 'lake'
    lake.mkdir()
    (lake / 'datamixer.toml').write_text('')
    source = tmp_path / 'candidates.jsonl'
    source.write_text(''.join(json.dumps(dict(sample_id=str(i), raw_content='training text ' + str(i)))
                              + '\n' for i in range(5)))
    service = DataFlowJobs(tmp_path / 'jobs')
    yield service, lake, source
    for path in service.root.glob('*/job.json'):
        service.cancel(path.parent.name)


def start(jobs, target='normal', **kwargs):
    service, lake, source = jobs
    return service.start(warehouse=str(lake), target=target, full_input_file=str(source),
                         trial_rows=2, **kwargs)


def settled(service, job_id, timeout=30):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = service.status(job_id)
        if result['task_state'] not in {'queued', 'running'}:
            return result
        time.sleep(0.05)
    pytest.fail(f'Job did not settle: {service.status(job_id)}')


def wait_for(path):
    deadline = time.monotonic() + 30
    while not path.is_file() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert path.is_file(), path






def test_async_delivery_persistence_snapshot_and_idempotency(jobs):
    service, _, _ = jobs
    accepted = start(jobs, request_id='round-1')
    assert accepted['task_state'] == 'queued'
    assert start(jobs, request_id='round-1')['job_id'] == accepted['job_id']
    with pytest.raises(ValueError, match='different'):
        start(jobs, 'other', request_id='round-1')
    recovered = DataFlowJobs(service.root, service.workspace)
    result = settled(recovered, accepted['job_id'])
    assert result['status'] == 'success', result
    directory = Path(result['details_path']).parent
    report = json.loads((directory / 'final_report.json').read_text())
    assert report['trial_rows_in'] == 2
    assert report['upstream']['l4_complete'] is False
    assert report['review_gate']['total'] == 100
    assert len((directory / 'full_input.jsonl').read_text().splitlines()) == 5
    assert 'dataflow_chunked_runner' in report['upstream']['chunked_run_command']
    assert '--alpaca' in report['upstream']['chunked_run_command']
    assert 'apply_command' not in report['upstream']
    assert ' ingest ' in report['upstream']['l4_ingest_command']
    assert '--quality-level L4' in report['upstream']['l4_ingest_command']
    assert '--stage sft' in report['upstream']['l4_ingest_command']
    assert report['upstream']['l4_ingest_dataset'].startswith('dataflow_l4_')
    assert not (directory / 'full_processed.jsonl').exists()
    config = tomllib.loads((directory / 'codex_home/config.toml').read_text())
    assert config['features']['multi_agent'] is True
    assert (directory / 'codex_home/skills/DataFlow/SKILL.md').is_file()
    assert not (directory / 'codex_home/skills/obtainer/SKILL.md').exists()
    assert (directory / 'codex_home/skills/reviewing-dataflow-pipeline/SKILL.md').is_file()
    assert 'test-secret-do-not-leak' not in Path(result['details_path']).read_text()
    assert 'test-operator-secret' not in (directory / 'attempt_001.stdin.md').read_text()
    assert 'test-operator-secret' not in (directory / 'final_report.json').read_text()
    assert 'test-operator-secret' not in (directory / 'operator_config.json').read_text()


@pytest.mark.parametrize('row', [
    dict(instruction='question', input='context', output='source answer'),
    dict(db_id='database_a', schema='CREATE TABLE item(id INTEGER)', sqlite_path='/assets/a.sqlite'),
])
def test_direct_training_or_database_input_does_not_require_sample_id(jobs, row):
    service, _, source = jobs
    source.write_text(json.dumps(row) + '\n')
    result = settled(service, start(jobs, 'generated')['job_id'])
    assert result['status'] == 'success', result
    directory = Path(result['details_path']).parent
    assert json.loads((directory / 'full_input.jsonl').read_text()) == row
    assert json.loads((directory / 'final_report.json').read_text())['trial_rows_out'] == 1


@pytest.mark.parametrize('mode', ['changed', 'reverse', 'generated'])
def test_rewritten_and_generated_training_outputs_are_accepted(jobs, mode):
    service, _, _ = jobs
    result = settled(service, start(jobs, mode)['job_id'])
    assert result['status'] == 'success', result


def test_multiround_questions_resume_same_thread_and_preserve_input(jobs):
    service, _, source = jobs
    job_id = start(jobs, 'ask')['job_id']
    for _ in range(2):
        result = settled(service, job_id)
        assert result['status'] == 'needs_input', result
        request = result['input_request_id']
        with pytest.raises(ValueError, match='every pending'):
            service.respond(job_id, request, {})
        with pytest.raises(ValueError, match='matching pending'):
            service.respond(job_id, 'stale', {'format': 'alpaca'})
        source.write_text('{}\n')
        response = service.respond(job_id, request, {'format': 'alpaca'})
        assert response['task_state'] == 'queued'
        assert service.respond(job_id, request, {'format': 'alpaca'})['job_id'] == job_id
        with pytest.raises(ValueError, match='differently'):
            service.respond(job_id, request, {'format': 'messages'})
    result = settled(service, job_id)
    assert result['status'] == 'success', result
    directory = service.root / job_id
    invocation = json.loads((directory / 'invocation_3.json').read_text())
    assert invocation['args'][:2] == ['exec', 'resume']
    assert 'session-' + job_id in invocation['args']
    assert len((directory / 'full_input.jsonl').read_text().splitlines()) == 5


@pytest.mark.parametrize('mode,reason', [
    ('exit', 'code 17'), ('failed', 'Operator serving unavailable'),
    ('bad_result', 'required sub-agent result fields'), ('bad_path', 'existing report'),
    ('no_delivery', 'delivery.json'), ('no_review', 'review is missing'),
    ('review_rejected', 'review has not passed'), ('bad_arithmetic', 'total does not match'),
    ('empty', 'positive integer'), ('full_run', 'released trial_run'),
    ('planned_only', 'released trial_run'), ('snapshot_changed', 'snapshot changed'),
])
def test_failure_and_delivery_acceptance(jobs, mode, reason):
    service, _, _ = jobs
    result = settled(service, start(jobs, mode)['job_id'])
    assert result['status'] == 'failed', result
    assert reason in result['error']['reason']
    assert Path(result['details_path']).is_file()


def test_retry_uses_same_session(jobs, monkeypatch):
    service, _, _ = jobs
    job_id = start(jobs, 'retry')['job_id']
    assert settled(service, job_id)['status'] == 'failed'
    monkeypatch.setenv('DATAFLOW_OPERATOR_MODEL', 'changed-external-model')
    assert service.retry(job_id, 'repair the pipeline')['task_state'] == 'queued'
    result = settled(service, job_id)
    assert result['status'] == 'success', result
    invocation = json.loads((service.root / job_id / 'invocation_2.json').read_text())
    assert invocation['args'][:2] == ['exec', 'resume']
    assert invocation['operator_model'] == 'test-operator'
    report = json.loads((service.root / job_id / 'final_report.json').read_text())
    assert report['upstream']['operator_config']['model_name'] == 'test-operator'
    assert 'DATAFLOW_OPERATOR_MODEL=test-operator' in report['upstream']['chunked_run_command']


@pytest.mark.parametrize('action', ['cancel', 'timeout', 'worker_lost'])
def test_process_cleanup_and_no_resurrection(jobs, action):
    service, _, _ = jobs
    job_id = start(jobs, 'slow', timeout_seconds=1 if action == 'timeout' else 30)['job_id']
    directory = service.root / job_id
    wait_for(directory / 'child.pid')
    state = json.loads((directory / 'job.json').read_text())
    child_pid = int((directory / 'child.pid').read_text())
    if action == 'cancel':
        assert service.cancel(job_id)['status'] == 'cancelled'
    elif action == 'worker_lost':
        os.kill(state['worker_pid'], signal.SIGKILL)
        deadline = time.monotonic() + 5
        while _ticks(state['worker_pid']) and time.monotonic() < deadline:
            time.sleep(0.05)
    result = settled(service, job_id)
    expected = 'cancelled' if action == 'cancel' else 'failed'
    assert result['status'] == expected
    deadline = time.monotonic() + 5
    while _ticks(child_pid) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not _ticks(child_pid)
    assert not _ticks(state['cli_pid'])
    assert service.status(job_id)['status'] == expected


def test_mcp_stdio_restart_questions_and_iserror(jobs):
    pytest.importorskip('mcp')
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    service, lake, source = jobs

    async def run():
        params = StdioServerParameters(command=sys.executable, args=[
            '-m', 'loopai.mcp.dataflow', '--jobs-dir', str(service.root),
            '--workspace', str(service.workspace)], env=dict(os.environ))
        async with stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                assert {tool.name for tool in (await session.list_tools()).tools} == {
                    'dataflow_start', 'dataflow_status', 'dataflow_respond', 'dataflow_cancel', 'dataflow_retry'}
                failure = await session.call_tool('dataflow_start', dict(
                    warehouse=str(lake / 'missing'), target='normal', full_input_file=str(source)))
                assert failure.isError is True
                assert Path(failure.structuredContent['details_path']).is_file()
                accepted = await session.call_tool('dataflow_start', dict(
                    warehouse=str(lake), target='ask', full_input_file=str(source), trial_rows=2))
                assert accepted.isError is False
                job_id = accepted.structuredContent['job_id']
        async with stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()

                async def poll(job_id):
                    for _ in range(600):
                        reply = await session.call_tool('dataflow_status', dict(job_id=job_id))
                        if reply.structuredContent['task_state'] not in {'queued', 'running'}:
                            return reply
                        await asyncio.sleep(0.05)
                    pytest.fail('MCP job did not settle')

                for _ in range(2):
                    pending = await poll(job_id)
                    assert pending.structuredContent['status'] == 'needs_input', pending
                    reply = await session.call_tool('dataflow_respond', dict(
                        job_id=job_id, input_request_id=pending.structuredContent['input_request_id'],
                        answers={'format': 'alpaca'}))
                    assert reply.isError is False
                assert (await poll(job_id)).structuredContent['task_state'] == 'success'
                failed = await session.call_tool('dataflow_start', dict(
                    warehouse=str(lake), target='review_rejected', full_input_file=str(source)))
                failure = await poll(failed.structuredContent['job_id'])
                assert failure.isError is True
                assert 'review has not passed' in failure.structuredContent['error']['reason']
                invalid = await session.call_tool('dataflow_status', dict(job_id='../../etc'))
                assert invalid.isError is True

    asyncio.run(run())
