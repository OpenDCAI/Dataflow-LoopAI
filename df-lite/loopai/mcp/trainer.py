"""Standalone MCP transport for durable Codex CLI Trainer sub-agents."""
from __future__ import annotations

import argparse
import asyncio
import json
import time
import uuid
from pathlib import Path
from typing import Callable

from mcp.server.fastmcp import FastMCP
from mcp.types import CallToolResult, TextContent, ToolAnnotations

from loopai.skills.ObtainerCLI.acquisition_subagent import _safe_error
from loopai.skills.ObtainerCLI.worker_runtime import _json_write
from loopai.skills.Trainer.mcp_subagent import TrainerJobs


async def invoke(jobs: TrainerJobs, operation: Callable, **kwargs) -> CallToolResult:
    """Use the same result/error contract on standalone and embedded transports."""
    try:
        payload = await asyncio.to_thread(operation, **kwargs)
    except Exception as exc:
        reason = _safe_error(exc)
        path = jobs.root / "errors" / f"{uuid.uuid4().hex}.json"
        payload = {
            "job_id": kwargs.get("job_id"), "status": "failed", "task_state": "failed",
            "summary": "Trainer tool request failed: " + reason,
            "details_path": str(path), "questions": [], "input_request_id": None,
            "error": {"code": "REQUEST_ERROR", "reason": reason},
        }
        _json_write(path, {**payload, "operation": operation.__name__, "timestamp": time.time()})
    return CallToolResult(
        content=[TextContent(type="text", text=json.dumps(payload, ensure_ascii=False))],
        structuredContent=payload, isError=payload["status"] == "failed",
    )


def create_server(jobs: TrainerJobs, server: FastMCP | None = None) -> FastMCP:
    server = server or FastMCP(
        "LoopAI Trainer agent",
        instructions=(
            "Delegate model training to an isolated Codex CLI Trainer skill. Start returns immediately; "
            "poll task_state until success, failed, needs_input or cancelled. Use trainer_events or "
            "trainer_analyze for persisted events and checkpoint analysis. The child must use "
            "prepare then exact run_prepared and the persistent Trainer worker. Read details_path for "
            "full YAML, events, metrics and reports. Failed results set isError and explain why. "
            "Jobs survive MCP restarts with the same jobs directory."
        ),
    )

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True))
    async def trainer_presets() -> dict:
        """List opt-in Trainer cards with data profiles, exact recipe paths and backend."""
        from loopai.skills.Trainer.presets import list_training_presets
        return {"presets": list_training_presets()}

    @server.tool(annotations=ToolAnnotations(destructiveHint=False, openWorldHint=True))
    async def trainer_start(
        state: dict | None = None, config_path: str | None = None,
        output_dir: str | None = None, task_id: str = "", model: str = "",
        timeout_seconds: int = 86400, message: str = "", request_id: str = "",
    ) -> CallToolResult:
        """Start an asynchronous Codex Trainer job.

        The delegated agent loads skills/Trainer/SKILL.md, prepares and presents the
        exact YAML, then runs only the approved config through the persistent worker.
        """
        return await invoke(jobs, jobs.start, state=state, config_path=config_path,
                            output_dir=output_dir, task_id=task_id, model=model,
                            timeout_seconds=timeout_seconds, message=message,
                            request_id=request_id)

    @server.tool(annotations=ToolAnnotations(destructiveHint=False, idempotentHint=True))
    async def trainer_status(job_id: str) -> CallToolResult:
        """Read durable Trainer state, questions, event paths and errors."""
        return await invoke(jobs, jobs.status, job_id=job_id)

    @server.tool(annotations=ToolAnnotations(destructiveHint=False, idempotentHint=True))
    async def trainer_events(job_id: str) -> CallToolResult:
        """Load persisted Trainer stream events for this MCP job."""
        return await invoke(jobs, jobs.events, job_id=job_id)

    @server.tool(annotations=ToolAnnotations(destructiveHint=False, idempotentHint=True))
    async def trainer_analyze(job_id: str) -> CallToolResult:
        """Analyze completed Trainer artifacts and select the best checkpoint."""
        return await invoke(jobs, jobs.analyze, job_id=job_id)

    @server.tool(annotations=ToolAnnotations(destructiveHint=False, idempotentHint=True, openWorldHint=True))
    async def trainer_respond(job_id: str, input_request_id: str, answers: dict[str, str]) -> CallToolResult:
        """Answer every pending Trainer question and resume the same Codex session."""
        return await invoke(jobs, jobs.respond, job_id=job_id, input_request_id=input_request_id, answers=answers)

    @server.tool(annotations=ToolAnnotations(destructiveHint=False, idempotentHint=True))
    async def trainer_cancel(job_id: str) -> CallToolResult:
        """Cancel the Trainer supervisor and owned training process groups, retaining artifacts."""
        return await invoke(jobs, jobs.cancel, job_id=job_id)

    @server.tool(annotations=ToolAnnotations(destructiveHint=False, openWorldHint=True))
    async def trainer_retry(job_id: str, message: str = "") -> CallToolResult:
        """Retry a failed Trainer job using its existing session and artifacts."""
        return await invoke(jobs, jobs.retry, job_id=job_id, message=message)

    return server


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs-dir", type=Path)
    parser.add_argument("--workspace", type=Path)
    args = parser.parse_args()
    create_server(TrainerJobs(args.jobs_dir, args.workspace)).run(transport="stdio")


if __name__ == "__main__":
    main()
