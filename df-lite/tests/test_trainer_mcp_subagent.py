"""Durable Trainer MCP jobs use the Codex CLI and preserve approval questions."""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import pytest

from loopai.skills.Trainer.mcp_subagent import TrainerJobs


FAKE_CODEX = r'''
import json, os, sys, pickle, subprocess, time
from pathlib import Path
run = Path(os.environ['CODEX_HOME']).parent
state = json.loads((run / 'job.json').read_text())
attempt = state['attempt']
mode = state['contract'].get('message', '')
print(json.dumps({'type': 'thread.started', 'thread_id': 'trainer-' + state['job_id']}), flush=True)
if mode == 'fail' or (mode == 'retry' and attempt == 1):
    print('backend unavailable', file=sys.stderr)
    sys.exit(17)
if mode == 'slow':
    from loopai.skills.Trainer.mcp_process import training_launch
    from loopai.skills.ObtainerCLI.acquisition_subagent import _ticks
    version = Path(state['contract']['output_dir']) / state['contract']['task_id'] / 'trainer' / 'v1'
    version.mkdir(parents=True, exist_ok=True)
    processes = []
    with training_launch(version):
        for _ in range(2):
            processes.append(subprocess.Popen([sys.executable, '-c',
                'import signal,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(300)'],
                start_new_session=True))
        record = {'status': 'running', 'mcp_job_dir': str(run)}
        for prefix, proc in zip(('worker', 'training'), processes):
            record[prefix + '_process_group_id'] = proc.pid
            record[prefix + '_ticks'] = _ticks(proc.pid)
        (version / 'run_state.json').write_text(json.dumps(record))
    (run / 'training.pids.json').write_text(json.dumps([p.pid for p in processes]))
    time.sleep(300)
report = run / 'trainer-report.json'
report.write_text(json.dumps({'ok': True, 'attempt': attempt}))
if attempt == 1:
    result = {'status': 'needs_input', 'summary': 'Approval is required.',
              'details_path': str(report), 'questions': [
                  {'id': 'approve', 'question': 'Approve this exact YAML?', 'options': ['yes', 'no']}],
              'error': None}
else:
    if mode != 'empty_success':
        version = Path(state['contract']['output_dir']) / 'task' / 'trainer' / 'v1'
        version.mkdir(parents=True, exist_ok=True)
        (run / 'training_runs.json').write_text(json.dumps({'state_paths': [str(version / 'run_state.json')]}))
        (version / 'run_state.json').write_text(json.dumps({'status': 'completed', 'mcp_job_dir': str(run)}))
        with (version / 'worker_result.pkl').open('wb') as f:
            pickle.dump({'ok': True, 'state': {'trainer': {'trainer_training_success': True}}}, f)
        (version / 'trainer_log.jsonl').write_text(json.dumps({'step': 1, 'loss': 0.5}) + chr(10))
    result = {'status': 'success', 'summary': 'Training completed; report is available.',
              'details_path': str(report), 'questions': [], 'error': None}
Path(sys.argv[sys.argv.index('--output-last-message') + 1]).write_text(json.dumps(result))
'''


@pytest.fixture
def jobs(tmp_path, monkeypatch):
    binary = tmp_path / "codex"
    binary.write_text("#!" + sys.executable + "\n" + FAKE_CODEX)
    binary.chmod(0o700)
    for name, value in {
        "LOOPAI_CODEX_CLI": str(binary),
        "LOOPAI_CODEX_API_URL": "http://127.0.0.1:1/v1",
        "LOOPAI_CODEX_MODEL": "test-model",
        "LOOPAI_CODEX_API_KEY": "secret-for-child",
        "LOOPAI_PYTHON_EXECUTABLE": sys.executable,
    }.items():
        monkeypatch.setenv(name, value)
    service = TrainerJobs(tmp_path / "jobs", Path(__file__).resolve().parents[1])
    yield service
    for path in service.root.glob('*/job.json'):
        service.cancel(path.parent.name)


def settled(service: TrainerJobs, job_id: str, timeout: float = 20):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = service.status(job_id)
        if result["task_state"] not in {"queued", "running"}:
            return result
        time.sleep(0.05)
    pytest.fail(f"Trainer job did not settle: {service.status(job_id)}")


def test_trainer_job_persists_and_resumes_codex_session(jobs):
    state = {"trainer": {"train_input_dataset_path": "/tmp/data.jsonl", "max_tokens": 4096,
                         "tokenizer_name_or_path": "/models/base", "eos_token": "<eos>",
                         "api_key": "private-task-key"}}
    accepted = jobs.start(state=state,
                          task_id="task-1", request_id="round-1", timeout_seconds=10)
    assert accepted["task_state"] == "queued"
    saved = json.loads((jobs.root / accepted["job_id"] / "trainer_state.json").read_text())["trainer"]
    assert saved["max_tokens"] == 4096
    assert saved["tokenizer_name_or_path"] == "/models/base"
    assert saved["eos_token"] == "<eos>"
    assert saved["api_key"] == "<redacted>"
    assert jobs.start(state=state,
                      task_id="task-1", request_id="round-1", timeout_seconds=10)["job_id"] == accepted["job_id"]
    pending = settled(jobs, accepted["job_id"])
    assert pending["status"] == "needs_input"
    assert jobs.events(accepted["job_id"])["questions"] == pending["questions"]
    assert Path(pending["details_path"]).is_file()
    request_id = pending["input_request_id"]
    resumed = jobs.respond(accepted["job_id"], request_id, {"approve": "yes"})
    assert resumed["task_state"] == "queued"
    done = settled(jobs, accepted["job_id"])
    assert done["status"] == "success", done
    directory = Path(done["details_path"]).parent
    assert (directory / "codex_home" / "AGENTS.md").is_file()
    assert "prepare" in (directory / "codex_home" / "AGENTS.md").read_text()
    assert json.loads((directory / "trainer-report.json").read_text())["ok"] is True
    assert (directory / "attempt_002.events.jsonl").is_file()
    event_result = jobs.events(accepted["job_id"])
    assert event_result["events_paths"]
    assert any(item.get("type") == "thread.started" for item in event_result["events"])


def test_trainer_job_rejects_missing_config_and_marks_mcp_failures(jobs):
    with pytest.raises(ValueError, match="config not found"):
        jobs.start(config_path="/does/not/exist", state={})
    with pytest.raises(ValueError, match='not found'):
        jobs.status('0' * 32)


def test_trainer_failure_retry_and_reject_empty_success(jobs):
    accepted = jobs.start(message='retry')
    failed = settled(jobs, accepted['job_id'])
    assert failed['status'] == 'failed'
    assert 'code 17' in failed['error']['reason']
    jobs.retry(accepted['job_id'])
    assert settled(jobs, accepted['job_id'])['status'] == 'success'
    empty = jobs.start(message='empty_success')
    pending = settled(jobs, empty['job_id'])
    jobs.respond(empty['job_id'], pending['input_request_id'], {'approve': 'yes'})
    failed = settled(jobs, empty['job_id'])
    assert failed['status'] == 'failed'
    assert 'no persistent training run' in failed['error']['reason']


@pytest.mark.parametrize('action', ['cancel', 'timeout', 'supervisor_lost'])
def test_trainer_cleans_real_detached_training_groups(jobs, action):
    import signal
    from loopai.skills.ObtainerCLI.acquisition_subagent import _ticks
    accepted = jobs.start(message='slow', timeout_seconds=3 if action == 'timeout' else 30)
    directory = jobs.root / accepted['job_id']
    deadline = time.monotonic() + 15
    while not (directory / 'training.pids.json').is_file() and time.monotonic() < deadline:
        time.sleep(0.03)
    pids = json.loads((directory / 'training.pids.json').read_text())
    if action == 'cancel':
        assert jobs.cancel(accepted['job_id'])['status'] == 'cancelled'
    elif action == 'supervisor_lost':
        state = json.loads((directory / 'job.json').read_text())
        os.kill(state['worker_pid'], signal.SIGKILL)
        while _ticks(state['worker_pid']) and time.monotonic() < deadline:
            time.sleep(0.03)
    result = settled(jobs, accepted['job_id'])
    assert result['status'] == ('cancelled' if action == 'cancel' else 'failed')
    assert all(not _ticks(pid) for pid in pids), 'detached training survived cancellation/failure'


def test_trainer_rejects_launch_after_cancel_and_stale_pid(jobs, monkeypatch):
    import subprocess
    import signal
    from loopai.skills.Trainer.mcp_process import training_launch, stop_training
    accepted = jobs.start()
    jobs.cancel(accepted['job_id'])
    directory = jobs.root / accepted['job_id']
    monkeypatch.setenv('TRAINER_MCP_JOB_DIR', str(directory))
    with pytest.raises(RuntimeError, match='no longer active'):
        with training_launch(directory / 'version'):
            pytest.fail('cancelled job launched training')
    proc = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], start_new_session=True)
    try:
        version = directory / 'stale'
        version.mkdir()
        (directory / 'training_runs.json').write_text(json.dumps({'state_paths': [str(version / 'run_state.json')]}))
        (version / 'run_state.json').write_text(json.dumps({'mcp_job_dir': str(directory),
            'worker_process_group_id': proc.pid, 'worker_ticks': 'stale'}))
        assert stop_training(directory) == []
        assert proc.poll() is None
    finally:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()


def test_trainer_analyze_uses_recorded_version(jobs):
    accepted = jobs.start()
    pending = settled(jobs, accepted['job_id'])
    jobs.respond(accepted['job_id'], pending['input_request_id'], {'approve': 'yes'})
    assert settled(jobs, accepted['job_id'])['status'] == 'success'
    result = jobs.analyze(accepted['job_id'])
    assert result['status'] == 'success'
    assert result['analysis']['data']['summary']['metric_count'] == 1
    assert Path(result['details_path']).name == 'analysis.json'


def test_trainer_analysis_failure_has_mcp_error_and_reason(jobs, monkeypatch):
    import asyncio
    pytest.importorskip('mcp')
    from loopai.skills import Trainer
    from loopai.mcp.trainer import create_server
    accepted = jobs.start()
    settled(jobs, accepted['job_id'])
    monkeypatch.setattr(Trainer, 'analyze_results', lambda **kwargs: {'ok': False})
    failure = asyncio.run(create_server(jobs).call_tool('trainer_analyze', {'job_id': accepted['job_id']}))
    assert failure.isError is True
    assert failure.structuredContent['error']['reason']
    assert Path(failure.structuredContent['details_path']).is_file()


def test_trainer_mcp_stdio_restart_and_errors(jobs):
    import asyncio
    pytest.importorskip('mcp')
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def run():
        params = StdioServerParameters(command=sys.executable, args=[
            '-m', 'loopai.mcp.trainer', '--jobs-dir', str(jobs.root),
            '--workspace', str(jobs.workspace)], env=dict(os.environ))
        async with stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                assert {t.name for t in (await session.list_tools()).tools} == {
                    'trainer_start', 'trainer_status', 'trainer_events', 'trainer_analyze',
                    'trainer_respond', 'trainer_cancel', 'trainer_retry'}
                failure = await session.call_tool('trainer_start', {'config_path': '/missing/starter.yaml'})
                assert failure.isError is True
                assert Path(failure.structuredContent['details_path']).is_file()
                accepted = await session.call_tool('trainer_start', {})
                assert accepted.isError is False
                job_id = accepted.structuredContent['job_id']
        async with stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()

                async def poll(identifier):
                    for _ in range(300):
                        result = await session.call_tool('trainer_status', {'job_id': identifier})
                        if result.structuredContent['task_state'] not in {'queued', 'running'}:
                            return result
                        await asyncio.sleep(0.05)
                    pytest.fail('Trainer MCP did not settle')

                pending = await poll(job_id)
                assert pending.structuredContent['status'] == 'needs_input'
                await session.call_tool('trainer_respond', {'job_id': job_id,
                    'input_request_id': pending.structuredContent['input_request_id'],
                    'answers': {'approve': 'yes'}})
                done = await poll(job_id)
                assert done.isError is False
                assert done.structuredContent['status'] == 'success'
                events = await session.call_tool('trainer_events', {'job_id': job_id})
                assert events.isError is False
                assert events.structuredContent['events']
                analysis = await session.call_tool('trainer_analyze', {'job_id': job_id})
                assert analysis.isError is False
                failed = await session.call_tool('trainer_start', {'message': 'fail'})
                failure = await poll(failed.structuredContent['job_id'])
                assert failure.isError is True
                assert 'code 17' in failure.structuredContent['error']['reason']

    asyncio.run(run())


def test_trainer_embedded_uses_same_protocol_and_errors(jobs):
    import asyncio
    pytest.importorskip('mcp')
    from mcp.server.fastmcp import FastMCP
    from loopai.mcp.trainer import create_server

    async def run():
        embedded = FastMCP('embedded-test')
        assert create_server(jobs, server=embedded) is embedded
        names = {tool.name for tool in await embedded.list_tools()}
        assert names == {'trainer_start', 'trainer_status', 'trainer_events', 'trainer_analyze',
                         'trainer_respond', 'trainer_cancel', 'trainer_retry'}
        failure = await embedded.call_tool('trainer_start', {'config_path': '/missing/starter.yaml'})
        assert failure.isError is True
        assert failure.structuredContent['status'] == 'failed'
        assert Path(failure.structuredContent['details_path']).is_file()
        # Reuse the durable job manager through the embedded tool's closure.
        accepted = await embedded.call_tool('trainer_start', {'message': 'fail'})
        assert accepted.isError is False
        job_id = accepted.structuredContent['job_id']
        await asyncio.to_thread(settled, jobs, job_id)
        failed = await embedded.call_tool('trainer_status', {'job_id': job_id})
        assert failed.isError is True
        assert 'code 17' in failed.structuredContent['error']['reason']

    asyncio.run(run())
