"""Standalone MCP transport for durable Codex CLI Judger sub-agents."""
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

from loopai.skills.Judger.mcp_subagent import JudgerJobs
from loopai.skills.Judger.catalog import evaluators
from loopai.skills.ObtainerCLI.acquisition_subagent import _safe_error
from loopai.skills.ObtainerCLI.worker_runtime import _json_write


def create_server(jobs: JudgerJobs, server: FastMCP | None = None) -> FastMCP:
    server = server or FastMCP(
        "LoopAI Judger agent",
        instructions=(
            "Delegate benchmark evaluation to an isolated Codex CLI Judger skill worker. "
            "Start is asynchronous; poll task_state and read details_path. Failed results set isError."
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
                "summary": "Judger tool request failed: " + reason,
                "details_path": str(path), "questions": [], "input_request_id": None,
                "error": {"code": "REQUEST_ERROR", "reason": reason},
            }
            _json_write(path, {**payload, "operation": operation.__name__, "timestamp": time.time()})
        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps(payload, ensure_ascii=False, default=str))],
            structuredContent=payload, isError=payload.get("status") == "failed",
        )

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True))
    async def judger_evaluators() -> CallToolResult:
        """List built-in evaluator entrypoints, supported scenarios and frozen presets."""
        payload = {"status": "success", "evaluators": evaluators()}
        return CallToolResult(content=[TextContent(type="text", text=json.dumps(payload, ensure_ascii=False))],
                              structuredContent=payload, isError=False)

    @server.tool(annotations=ToolAnnotations(destructiveHint=False, openWorldHint=True))
    async def judger_start(
        state: dict | None = None, output_dir: str | None = None, task_id: str = "",
        benchmark: str = "", dataset: str = "", model: str = "", run_dir: str = "",
        lake: str = "", db_root: str = "", eval_url: str = "", predictions: str = "",
        references: str = "", timeout_seconds: int | None = None, message: str = "", request_id: str = "",
        evaluator: str = "", eval_config: dict | None = None,
    ) -> CallToolResult:
        """Start an asynchronous Judger benchmark job."""
        inputs = {"benchmark": benchmark, "dataset": dataset, "run_dir": run_dir,
                  "lake": lake, "db_root": db_root, "eval_url": eval_url,
                  "predictions": predictions, "references": references,
                  "evaluator": evaluator, "eval_config": eval_config or {}}
        if timeout_seconds is None:
            timeout_seconds = next((entry.get("default_timeout_seconds", 3600)
                                    for entry in evaluators() if entry["id"] == evaluator), 3600)
        return await invoke(jobs.start, state=state, output_dir=output_dir, task_id=task_id,
                            model=model, timeout_seconds=timeout_seconds, message=message,
                            request_id=request_id, **inputs)

    @server.tool(annotations=ToolAnnotations(destructiveHint=False, idempotentHint=True))
    async def judger_status(job_id: str) -> CallToolResult:
        """Read durable Judger job state and report paths."""
        return await invoke(jobs.status, job_id=job_id)

    @server.tool(annotations=ToolAnnotations(destructiveHint=False, idempotentHint=True))
    async def judger_events(job_id: str) -> CallToolResult:
        """Load the raw persisted Codex stream for a Judger job."""
        return await invoke(jobs.events, job_id=job_id)

    @server.tool(annotations=ToolAnnotations(destructiveHint=False, idempotentHint=True, openWorldHint=True))
    async def judger_respond(job_id: str, input_request_id: str, answers: dict[str, str]) -> CallToolResult:
        """Answer pending Judger questions and resume the same Codex session."""
        return await invoke(jobs.respond, job_id=job_id, input_request_id=input_request_id, answers=answers)

    @server.tool(annotations=ToolAnnotations(destructiveHint=False, idempotentHint=True))
    async def judger_cancel(job_id: str) -> CallToolResult:
        """Cancel a Judger job and retain partial artifacts."""
        return await invoke(jobs.cancel, job_id=job_id)

    @server.tool(annotations=ToolAnnotations(destructiveHint=False, openWorldHint=True))
    async def judger_retry(job_id: str, message: str = "") -> CallToolResult:
        """Retry a failed Judger job from its persisted artifacts."""
        return await invoke(jobs.retry, job_id=job_id, message=message)

    return server


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs-dir", type=Path)
    parser.add_argument("--workspace", type=Path)
    args = parser.parse_args()
    create_server(JudgerJobs(args.jobs_dir, args.workspace)).run(transport="stdio")


if __name__ == "__main__":
    main()
