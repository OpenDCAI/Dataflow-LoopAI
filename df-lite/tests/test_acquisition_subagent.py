"""Exercise real detached jobs with a fake CLI, and the actual MCP stdio protocol."""
import asyncio
import json
import os
import signal
import sys
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from loopai.skills.ObtainerCLI.acquisition_subagent import AcquisitionJobs, _ticks


FAKE_CODEX = r'''
import json, os, signal, subprocess, sys, time
from pathlib import Path
run = Path(os.environ['CODEX_HOME']).parent
state = json.loads((run / 'job.json').read_text())
mode = state['contract']['objective']
attempt = state['attempt']
prompt = sys.stdin.read()
(run / f'invocation_{attempt}.json').write_text(json.dumps({
    'args': sys.argv[1:], 'home': os.environ['CODEX_HOME'], 'prompt': prompt}))
thread = 'session-' + state['job_id']
print(json.dumps({'type': 'thread.started', 'thread_id': thread}), flush=True)
if 'slow' in mode:
    child = subprocess.Popen([sys.executable, '-c',
        'import signal,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(300)'])
    (run / 'child.pid').write_text(str(child.pid))
    time.sleep(300)
if mode == 'exit' or (mode == 'retry' and attempt == 1):
    print('intentional download failure', file=sys.stderr)
    sys.exit(17)
result = {'status': 'success', 'summary': 'Acquired two sources; report: ' + str(run/'final_report.json'),
          'details_path': str(run/'report.md'), 'questions': [], 'error': None}
(run / 'report.md').write_text('Full acquisition evidence')
if (mode == 'ask' and attempt == 1) or (mode == 'ask_twice' and attempt <= 2):
    result.update(status='needs_input', summary='Need source scope.', questions=[
        {'id': 'scope', 'question': 'Which source scope?', 'options': ['public', 'all']}])
elif mode == 'failed':
    result.update(status='failed', error='No accessible licensed datasets', summary='Acquisition blocked.')
elif mode == 'bad_result':
    result.pop('error')
elif mode == 'bad_path':
    result['details_path'] = '/etc/passwd'
elif mode == 'cancelled':
    result.update(status='cancelled', summary='Child cancelled acquisition.')
else:
    report = {'ok': True, 'datasets_ingested': ['source_a', 'source_b'], 'index_built': True}
    if mode == 'one_source': report['datasets_ingested'] = ['source_a']
    if mode == 'no_index': report.pop('index_built')
    if mode != 'no_report': (run/'final_report.json').write_text(json.dumps(report))
final = Path(sys.argv[sys.argv.index('--output-last-message') + 1])
final.write_text(json.dumps(result))
'''


@pytest.fixture
def jobs(tmp_path, monkeypatch):
    binary = tmp_path / 'codex'
    binary.write_text('#!' + sys.executable + '\n' + FAKE_CODEX)
    binary.chmod(0o700)
    monkeypatch.setenv('LOOPAI_CODEX_CLI', str(binary))
    monkeypatch.setenv('LOOPAI_CODEX_API_URL', 'http://127.0.0.1:1/v1')
    monkeypatch.setenv('LOOPAI_CODEX_MODEL', 'test-model')
    monkeypatch.setenv('LOOPAI_CODEX_API_KEY', 'test-key-do-not-leak')
    monkeypatch.setenv('LOOPAI_PYTHON_EXECUTABLE', sys.executable)
    lake = tmp_path / 'lake'
    lake.mkdir()
    (lake / 'datamixer.toml').write_text('')
    service = AcquisitionJobs(tmp_path / 'jobs')
    yield service, lake
    for path in service.root.glob('*/job.json'):
        service.cancel(path.parent.name)


def start(jobs, objective, **kwargs):
    service, lake = jobs
    return service.start(warehouse=str(lake), objective=objective, **kwargs)


def settled(service, job_id, timeout=20):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = service.status(job_id)
        if value['task_state'] not in {'queued', 'running'}:
            return value
        time.sleep(0.05)
    pytest.fail(f'Job did not settle: {service.status(job_id)}')


def wait_for(path, timeout=20):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.is_file():
            return
        time.sleep(0.05)
    pytest.fail(f'File not created: {path}')


def test_async_success_persistence_and_idempotency(jobs):
    service, lake = jobs
    result = start(jobs, 'normal', request_id='outer-task-1')
    assert result['task_state'] == 'queued'
    assert start(jobs, 'normal', request_id='outer-task-1')['job_id'] == result['job_id']
    with pytest.raises(ValueError, match='different'):
        start(jobs, 'different', request_id='outer-task-1')
    recovered = AcquisitionJobs(service.root, service.workspace)
    result = settled(recovered, result['job_id'])
    assert result['status'] == result['task_state'] == 'success'
    directory = Path(result['details_path']).parent
    config = tomllib.loads((directory / 'codex_home' / 'config.toml').read_text())
    assert config['features']['multi_agent'] is True
    assert config['model_providers']['acquisition']['env_key'] == 'CODEX_API_KEY'
    assert json.loads((directory / 'acceptance_report.json').read_text())['ok']
    assert 'test-key-do-not-leak' not in Path(result['details_path']).read_text()
    assert service.cancel(result['job_id'])['status'] == 'success'


def test_database_assets_objective_reaches_policy_and_native_children(jobs):
    service, lake = jobs
    accepted = service.start(warehouse=str(lake), objective='Acquire database assets for Text2SQL')
    result = settled(service, accepted['job_id'])
    assert result['status'] == 'success', result
    directory = Path(result['details_path']).parent
    instructions = (directory / 'codex_home/AGENTS.md').read_text()
    skill = (directory / 'codex_home/skills/DatasetAcquisition/SKILL.md').read_text()
    invocation = json.loads((directory / 'invocation_1.json').read_text())
    assert 'skills/DatasetAcquisition/SKILL.md' in instructions
    assert 'database assets or other non-SFT material' in skill
    assert 'Do not fabricate Alpaca answers for assets' in ' '.join(skill.split())
    assert 'native `spawn_agent`' in skill
    assert not (directory / 'codex_home/skills/obtainer/SKILL.md').exists()
    assert 'DatasetAcquisition skill' in invocation['prompt']
    assert 'Acquire database assets for Text2SQL' in invocation['prompt']


@pytest.mark.parametrize('mode,rounds', [('ask', 1), ('ask_twice', 2)])
def test_questions_resume_same_session_and_idempotent_answers(jobs, mode, rounds):
    service, _ = jobs
    result = start(jobs, mode)
    job_id = result['job_id']
    for index in range(rounds):
        result = settled(service, job_id)
        assert result['status'] == 'needs_input'
        request = result['input_request_id']
        with pytest.raises(ValueError, match='every pending'):
            service.respond(job_id, request, {})
        with pytest.raises(ValueError, match='matching pending'):
            service.respond(job_id, 'stale-request', {'scope': 'public'})
        result = service.respond(job_id, request, {'scope': 'public'})
        assert result['task_state'] == 'queued'
        assert service.respond(job_id, request, {'scope': 'public'})['job_id'] == job_id
        with pytest.raises(ValueError, match='differently'):
            service.respond(job_id, request, {'scope': 'all'})
        directory = Path(result['details_path']).parent
        invocation = directory / f'invocation_{index + 2}.json'
        wait_for(invocation)
        data = json.loads(invocation.read_text())
        assert data['args'][:2] == ['exec', 'resume']
        assert 'session-' + job_id in data['args']
        assert 'public' in data['prompt']
    assert settled(service, job_id)['status'] == 'success'


@pytest.mark.parametrize('mode,reason', [
    ('exit', 'code 17'), ('failed', 'No accessible licensed datasets'),
    ('bad_result', 'required sub-agent result fields'), ('bad_path', 'existing report'),
    ('one_source', 'multiple_datasets_missing'), ('no_index', 'index_build_missing'),
    ('no_report', 'final_report_missing'),
])
def test_failures_have_concrete_reasons(jobs, mode, reason):
    service, _ = jobs
    result = settled(service, start(jobs, mode)['job_id'])
    assert result['status'] == 'failed'
    assert reason in result['error']['reason']
    assert Path(result['details_path']).is_file()


def test_retry_resumes_failed_session(jobs):
    service, _ = jobs
    job_id = start(jobs, 'retry')['job_id']
    assert settled(service, job_id)['status'] == 'failed'
    assert service.retry(job_id, 'try another source')['task_state'] == 'queued'
    assert settled(service, job_id)['status'] == 'success'
    invocation = json.loads((service.root / job_id / 'invocation_2.json').read_text())
    assert 'resume' in invocation['args']
    with pytest.raises(ValueError, match='Only failed'):
        service.retry(job_id)


@pytest.mark.parametrize('action', ['cancel', 'timeout', 'worker_lost'])
def test_process_cleanup_and_no_resurrection(jobs, action):
    service, _ = jobs
    result = start(jobs, 'slow', timeout_seconds=1 if action == 'timeout' else 30)
    job_id = result['job_id']
    directory = service.root / job_id
    wait_for(directory / 'child.pid')
    child_pid = int((directory / 'child.pid').read_text())
    state = json.loads((directory / 'job.json').read_text())
    if action == 'cancel':
        assert service.cancel(job_id)['status'] == 'cancelled'
        assert service.cancel(job_id)['status'] == 'cancelled'
    elif action == 'worker_lost':
        os.kill(state['worker_pid'], signal.SIGKILL)
        deadline = time.monotonic() + 5
        while _ticks(state['worker_pid']) and time.monotonic() < deadline:
            time.sleep(0.05)
    result = settled(service, job_id)
    expected = 'cancelled' if action == 'cancel' else 'failed'
    assert result['status'] == expected
    if action != 'cancel':
        assert result['error']['code'] == ('TIMEOUT' if action == 'timeout' else 'WORKER_LOST')
    deadline = time.monotonic() + 5
    while _ticks(child_pid) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not _ticks(child_pid), 'download child survived cancellation/failure'
    assert not _ticks(state['cli_pid']), 'CLI survived cancellation/failure'
    assert service.status(job_id)['status'] == expected


def test_cancel_pending_input_and_child_cancel(jobs):
    service, _ = jobs
    job_id = start(jobs, 'ask')['job_id']
    assert settled(service, job_id)['status'] == 'needs_input'
    assert service.cancel(job_id)['status'] == 'cancelled'
    result = settled(service, start(jobs, 'cancelled')['job_id'])
    assert result['status'] == 'cancelled'


def test_parallel_jobs_use_separate_homes_without_collaboration_limit(jobs):
    service, lake = jobs
    lakes = []
    for index in range(5):
        other = lake.parent / f'lake_{index}'
        other.mkdir()
        (other / 'datamixer.toml').write_text('')
        lakes.append(other)
    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(lambda root: service.start(warehouse=str(root), objective='slow'), lakes))
    homes = set()
    for result in results:
        invocation = service.root / result['job_id'] / 'invocation_1.json'
        wait_for(invocation)
        assert service.status(result['job_id'])['task_state'] == 'running'
        data = json.loads(invocation.read_text())
        homes.add(data['home'])
    assert len(homes) == 5


def test_same_warehouse_writers_queue_and_can_be_cancelled(jobs):
    service, lake = jobs
    first = start(jobs, 'slow')['job_id']
    wait_for(service.root / first / 'child.pid')
    # A different MCP jobs root must honor the same warehouse lock too.
    other = AcquisitionJobs(service.root / 'other', service.workspace)
    queued = other.start(warehouse=str(lake), objective='normal')['job_id']
    cancelled = other.start(warehouse=str(lake), objective='normal')['job_id']
    try:
        time.sleep(0.3)
        assert other.status(queued)['task_state'] == 'queued'
        assert not (other.root / queued / 'invocation_1.json').exists()
        assert other.cancel(cancelled)['status'] == 'cancelled'
        service.cancel(first)
        assert settled(other, queued)['status'] == 'success'
        assert other.status(cancelled)['status'] == 'cancelled'
    finally:
        other.cancel(queued)
        other.cancel(cancelled)


def test_mcp_stdio_protocol_and_restart(jobs):
    pytest.importorskip('mcp')
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    service, lake = jobs

    async def run():
        params = StdioServerParameters(command=sys.executable, args=[
            '-m', 'loopai.mcp.acquisition', '--jobs-dir', str(service.root),
            '--workspace', str(service.workspace)], env=dict(os.environ))
        async with stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                assert {tool.name for tool in (await session.list_tools()).tools} == {
                    'acquisition_start', 'acquisition_status', 'acquisition_respond',
                    'acquisition_cancel', 'acquisition_retry'}
                failure = await session.call_tool('acquisition_start', {
                    'warehouse': str(lake / 'missing'), 'objective': 'normal'})
                assert failure.isError is True
                assert failure.structuredContent['status'] == 'failed'
                assert 'LAKE_NOT_LOADED' in failure.structuredContent['error']['reason']
                assert Path(failure.structuredContent['details_path']).is_file()
                accepted = await session.call_tool('acquisition_start', {
                    'warehouse': str(lake), 'objective': 'ask'})
                assert accepted.isError is False
                job_id = accepted.structuredContent['job_id']
        # A new MCP process can recover an in-flight job and resume its mailbox.
        async with stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()

                async def poll(job_id):
                    for _ in range(200):
                        reply = await session.call_tool('acquisition_status', {'job_id': job_id})
                        if reply.structuredContent['task_state'] not in {'queued', 'running'}:
                            return reply
                        await asyncio.sleep(0.05)
                    pytest.fail('MCP job did not settle')

                pending = await poll(job_id)
                assert pending.isError is False
                assert pending.structuredContent['status'] == 'needs_input'
                reply = await session.call_tool('acquisition_respond', {
                    'job_id': job_id, 'input_request_id': pending.structuredContent['input_request_id'],
                    'answers': {'scope': 'public'}})
                assert reply.isError is False
                assert (await poll(job_id)).structuredContent['task_state'] == 'success'
                failed = await session.call_tool('acquisition_start', {
                    'warehouse': str(lake), 'objective': 'failed'})
                failure = await poll(failed.structuredContent['job_id'])
                assert failure.isError is True
                assert failure.structuredContent['error']['reason'] == 'No accessible licensed datasets'
                invalid = await session.call_tool('acquisition_status', {'job_id': '../../etc'})
                assert invalid.isError is True

    asyncio.run(run())
