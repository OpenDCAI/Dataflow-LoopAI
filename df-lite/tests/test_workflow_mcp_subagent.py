"""Protocol coverage for skill-backed Analyzer and Judger MCP jobs."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pytest

from loopai.skills.Analyzer.mcp_subagent import AnalyzerJobs
from loopai.skills.Judger.mcp_subagent import JudgerJobs


FAKE_CODEX = r'''
import json, os, sys
from pathlib import Path
run = Path(os.environ["CODEX_HOME"]).parent
state = json.loads((run / "job.json").read_text())
attempt = state["attempt"]
print(json.dumps({"type": "thread.started", "thread_id": "workflow-" + state["job_id"]}), flush=True)
report = run / "final_report.json"
report.write_text(json.dumps({"ok": True, "attempt": attempt}))
if state["contract"].get("message") == "fail":
    result = {"status": "failed", "summary": "The workflow failed.",
              "details_path": str(report), "questions": [], "error": "synthetic failure"}
elif attempt == 1 and state["contract"].get("message") == "ask":
    result = {"status": "needs_input", "summary": "A workflow choice is required.",
              "details_path": str(report), "questions": [{"id": "choice", "question": "Which input?", "options": ["a", "b"]}], "error": None}
else:
    result = {"status": "success", "summary": "Workflow completed.",
              "details_path": str(report), "questions": [], "error": None}
Path(sys.argv[sys.argv.index("--output-last-message") + 1]).write_text(json.dumps(result))
'''


@pytest.fixture(params=[AnalyzerJobs, JudgerJobs])
def jobs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, request):
    binary = tmp_path / "codex"
    binary.write_text("#!" + sys.executable + "\n" + FAKE_CODEX, encoding="utf-8")
    binary.chmod(0o700)
    monkeypatch.setenv("LOOPAI_CODEX_CLI", str(binary))
    monkeypatch.setenv("LOOPAI_CODEX_API_URL", "http://127.0.0.1:1/v1")
    monkeypatch.setenv("LOOPAI_CODEX_MODEL", "test-model")
    monkeypatch.setenv("LOOPAI_CODEX_API_KEY", "test-key")
    return request.param(tmp_path / "jobs", Path(__file__).resolve().parents[1])


def settled(service, job_id: str, timeout: float = 15):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = service.status(job_id)
        if value["task_state"] not in {"queued", "running"}:
            return value
        time.sleep(0.03)
    pytest.fail(f"workflow job did not settle: {service.status(job_id)}")


def test_workflow_needs_input_resumes_and_persists_events(jobs):
    accepted = jobs.start(state={"input": "x"}, task_id="workflow-1", message="ask", request_id="r1")
    assert accepted["task_state"] == "queued"
    pending = settled(jobs, accepted["job_id"])
    assert pending["status"] == "needs_input"
    resumed = jobs.respond(accepted["job_id"], pending["input_request_id"], {"choice": "a"})
    assert resumed["task_state"] == "queued"
    done = settled(jobs, accepted["job_id"])
    assert done["status"] == "success"
    skill_name = "Analyzer" if isinstance(jobs, AnalyzerJobs) else "Judger"
    assert (jobs.root / accepted["job_id"] / "codex_home" / "skills" / skill_name / "SKILL.md").is_file()
    events = jobs.events(accepted["job_id"])
    assert events["events"]
    assert len(events["events_paths"]) == 2
    assert Path(done["details_path"]).is_file()


def test_workflow_failure_can_retry(jobs):
    accepted = jobs.start(state={}, message="fail")
    failed = settled(jobs, accepted["job_id"])
    assert failed["status"] == "failed"
    assert failed["error"]["reason"] == "synthetic failure"
    retried = jobs.retry(accepted["job_id"], "retry once")
    assert retried["task_state"] == "queued"
    assert settled(jobs, accepted["job_id"])["status"] == "failed"


def test_workflow_cancel_is_terminal(jobs):
    accepted = jobs.start(state={}, message="ask")
    cancelled = jobs.cancel(accepted["job_id"])
    assert cancelled["status"] == "cancelled"
    assert jobs.status(accepted["job_id"])["status"] == "cancelled"


def test_workflow_mcp_transport_starts_and_reports_errors(jobs):
    import asyncio
    pytest.importorskip("mcp")
    from loopai.mcp.analyzer import create_server as analyzer_server
    from loopai.mcp.judger import create_server as judger_server

    async def run():
        server = (analyzer_server if isinstance(jobs, AnalyzerJobs) else judger_server)(jobs)
        prefix = jobs.tool_prefix
        started = await server.call_tool(prefix + "_start", {
            "benchmark": "demo", "model": "test-model", "message": "ask",
            "state": {"max_tokens": 8192, "tokenizer": "/models/base", "api_key": "private"},
        })
        assert started.isError is False, started
        job_id = started.structuredContent["job_id"]
        saved = json.loads((jobs.root / job_id / "workflow_state.json").read_text())
        assert saved == {"max_tokens": 8192, "tokenizer": "/models/base", "api_key": "<redacted>"}
        pending = await asyncio.to_thread(settled, jobs, job_id)
        assert pending["status"] == "needs_input"
        await server.call_tool(prefix + "_respond", {"job_id": job_id,
            "input_request_id": pending["input_request_id"], "answers": {"choice": "a"}})
        await asyncio.to_thread(settled, jobs, job_id)
        done = await server.call_tool(prefix + "_status", {"job_id": job_id})
        assert done.isError is False
        assert done.structuredContent["task_state"] == "success"
        failed = await server.call_tool(prefix + "_status", {"job_id": "0" * 32})
        assert failed.isError is True
        assert failed.structuredContent["error"]["reason"]
        assert Path(failed.structuredContent["details_path"]).is_file()

    asyncio.run(run())
