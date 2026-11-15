"""Standalone MCP transport for durable Codex CLI Analyzer sub-agents."""
from __future__ import annotations

import argparse
import asyncio
import json
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from mcp.server.fastmcp import FastMCP
from mcp.types import CallToolResult, TextContent, ToolAnnotations

from loopai.skills.Analyzer.mcp_subagent import AnalyzerJobs
from loopai.skills.ObtainerCLI.acquisition_subagent import _safe_error
from loopai.skills.ObtainerCLI.worker_runtime import _json_write


def create_server(jobs: AnalyzerJobs, server: FastMCP | None = None) -> FastMCP:
    server = server or FastMCP(
        "LoopAI Analyzer agent",
        instructions=(
            "Delegate Analyzer work to an isolated Codex CLI skill worker. Start is asynchronous; "
            "poll task_state and read details_path. Failed results set isError. Jobs survive restarts "
            "when the same jobs directory is reused."
        ),
    )

    async def invoke(operation: Callable[..., dict[str, Any]], **kwargs: Any) -> CallToolResult:
        try:
            payload = await asyncio.to_thread(operation, **kwargs)
        except Exception as exc:
            reason = _safe_error(exc)
            path = jobs.root / "errors" / f"{uuid.uuid4().hex}.json"
            payload = {
                "job_id": kwargs.get("job_id"), "status": "failed", "task_state": "failed",
                "summary": "Analyzer tool request failed: " + reason,
                "details_path": str(path), "questions": [], "input_request_id": None,
                "error": {"code": "REQUEST_ERROR", "reason": reason},
            }
            _json_write(path, {**payload, "operation": operation.__name__, "timestamp": time.time()})
        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps(payload, ensure_ascii=False, default=str))],
            structuredContent=payload, isError=payload.get("status") == "failed",
        )

    @server.tool(annotations=ToolAnnotations(destructiveHint=False, openWorldHint=True))
    async def analyzer_start(
        state: dict | None = None, output_dir: str | None = None, task_id: str = "",
        benchmark: str = "", judger_report: str = "", lake: str = "", dataset: str = "",
        model: str = "", run_dir: str = "", snapshot_id: str = "", baseline_result_path: str = "",
        timeout_seconds: int = 900, message: str = "", request_id: str = "",
    ) -> CallToolResult:
        """Start an asynchronous Analyzer skill job."""
        inputs = {"benchmark": benchmark, "judger_report": judger_report, "lake": lake,
                  "dataset": dataset, "run_dir": run_dir, "snapshot_id": snapshot_id,
                  "baseline_result_path": baseline_result_path}
        return await invoke(jobs.start, state=state, output_dir=output_dir, task_id=task_id,
                            model=model, timeout_seconds=timeout_seconds, message=message,
                            request_id=request_id, **inputs)

    @server.tool(annotations=ToolAnnotations(destructiveHint=False, idempotentHint=True))
    async def analyzer_status(job_id: str) -> CallToolResult:
        """Read durable Analyzer job state and report paths."""
        return await invoke(jobs.status, job_id=job_id)

    @server.tool(annotations=ToolAnnotations(destructiveHint=False, idempotentHint=True))
    async def analyzer_events(job_id: str) -> CallToolResult:
        """Load persisted Analyzer events for a job."""
        return await invoke(jobs.events, job_id=job_id)

    @server.tool(annotations=ToolAnnotations(destructiveHint=False, idempotentHint=True, openWorldHint=True))
    async def analyzer_respond(job_id: str, input_request_id: str, answers: dict[str, str]) -> CallToolResult:
        """Answer pending Analyzer questions and resume the same Codex session."""
        return await invoke(jobs.respond, job_id=job_id, input_request_id=input_request_id, answers=answers)

    @server.tool(annotations=ToolAnnotations(destructiveHint=False, idempotentHint=True))
    async def analyzer_cancel(job_id: str) -> CallToolResult:
        """Cancel an Analyzer job and retain partial artifacts."""
        return await invoke(jobs.cancel, job_id=job_id)

    @server.tool(annotations=ToolAnnotations(destructiveHint=False, openWorldHint=True))
    async def analyzer_retry(job_id: str, message: str = "") -> CallToolResult:
        """Retry a failed Analyzer job from its persisted artifacts."""
        return await invoke(jobs.retry, job_id=job_id, message=message)

    return server


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs-dir", type=Path)
    parser.add_argument("--workspace", type=Path)
    args = parser.parse_args()
    create_server(AnalyzerJobs(args.jobs_dir, args.workspace)).run(transport="stdio")


if __name__ == "__main__":
    main()
