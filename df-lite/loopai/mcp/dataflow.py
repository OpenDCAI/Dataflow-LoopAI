"""Standalone MCP transport for durable Codex CLI DataFlow trial delivery."""
from __future__ import annotations

import argparse
import asyncio
import json
import time
import uuid
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from mcp.types import CallToolResult, TextContent, ToolAnnotations

from loopai.skills.ObtainerCLI.acquisition_subagent import _safe_error
from loopai.skills.ObtainerCLI.dataflow_subagent import DataFlowJobs
from loopai.skills.ObtainerCLI.worker_runtime import _json_write


def create_server(jobs: DataFlowJobs, server: FastMCP | None = None) -> FastMCP:
    server = server or FastMCP(
        "LoopAI DataFlow agent",
        instructions=(
            "Generate, trial-run and independently review a DataFlow pipeline in a separate Codex CLI job. "
            "Start returns immediately. queued/running mean unfinished even with status=success. "
            "Only task_state=success means a released trial pipeline was verified; full L4 is NOT complete. "
            "Read details_path and final_report.json for deliverables and upstream full-run/apply commands. "
            "For needs_input answer all question IDs with dataflow_respond and input_request_id. "
            "Failed results set isError and provide a concrete reason. Jobs survive MCP restarts "
            "on the same host with the same jobs directory."
        ),
    )

    async def invoke(operation, **kwargs) -> CallToolResult:
        try:
            payload = await asyncio.to_thread(operation, **kwargs)
        except Exception as exc:
            reason = _safe_error(exc)
            path = jobs.root / "errors" / f"{uuid.uuid4().hex}.json"
            payload = {
                "job_id": kwargs.get("job_id"), "status": "failed", "task_state": "failed",
                "summary": "DataFlow tool request failed: " + reason,
                "details_path": str(path), "questions": [], "input_request_id": None,
                "error": {"code": "REQUEST_ERROR", "reason": reason},
            }
            _json_write(path, {**payload, "operation": operation.__name__, "timestamp": time.time()})
        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps(payload, ensure_ascii=False))],
            structuredContent=payload, isError=payload["status"] == "failed",
        )

    @server.tool(annotations=ToolAnnotations(destructiveHint=False, openWorldHint=True))
    async def dataflow_start(
        warehouse: str, target: str, full_input_file: str, field: str = "raw_content",
        trial_rows: int = 20, expected_outputs: str = "", skeleton_path: str = "",
        model: str = "", timeout_seconds: int = 3600, message: str = "", request_id: str = "",
    ) -> CallToolResult:
        """Start an asynchronous DataFlow pipeline planning/trial/review job.

        warehouse must be initialized. full_input_file is the complete recalled candidate
        JSONL, with sample_id per row; the worker snapshots it and takes a bounded trial.
        Do not pass a pre-truncated trial as the full input. Native review subagents run
        inside the independent Codex CLI, without using outer collaboration slots.
        Success verifies a passing trial and all six review dimensions, never full L4.
        Supply request_id for safe reconnects. timeout_seconds applies to each CLI attempt.
        """
        return await invoke(jobs.start, warehouse=warehouse, target=target, full_input_file=full_input_file,
                            field=field, trial_rows=trial_rows, expected_outputs=expected_outputs,
                            skeleton_path=skeleton_path, model=model, timeout_seconds=timeout_seconds,
                            message=message, request_id=request_id)

    @server.tool(annotations=ToolAnnotations(destructiveHint=False, idempotentHint=True))
    async def dataflow_status(job_id: str) -> CallToolResult:
        """Read durable job state, questions and errors; poll with backoff."""
        return await invoke(jobs.status, job_id=job_id)


    @server.tool(annotations=ToolAnnotations(destructiveHint=False, idempotentHint=True, openWorldHint=True))
    async def dataflow_respond(job_id: str, input_request_id: str, answers: dict[str, str]) -> CallToolResult:
        """Answer every pending question ID and asynchronously resume the same Codex session.

        Identical redelivery is safe; stale requests, incomplete or conflicting answers fail.
        """
        return await invoke(jobs.respond, job_id=job_id, input_request_id=input_request_id, answers=answers)

    @server.tool(annotations=ToolAnnotations(destructiveHint=False, idempotentHint=True))
    async def dataflow_cancel(job_id: str) -> CallToolResult:
        """Cancel the job and its owned process groups, retaining logs and partial artifacts.

        Completed jobs retain their result. This never cancels an outer full-run process.
        """
        return await invoke(jobs.cancel, job_id=job_id)

    @server.tool(annotations=ToolAnnotations(destructiveHint=False, openWorldHint=True))
    async def dataflow_retry(job_id: str, message: str = "") -> CallToolResult:
        """Retry a failed job in the same session with its input snapshot and repair artifacts.

        Use message for review findings or corrective instructions; needs_input requires respond.
        """
        return await invoke(jobs.retry, job_id=job_id, message=message)

    return server


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs-dir", type=Path, help="Durable task records; reuse across server restarts")
    parser.add_argument("--workspace", type=Path, help="LoopAI checkout")
    args = parser.parse_args()
    create_server(DataFlowJobs(args.jobs_dir, args.workspace)).run(transport="stdio")


if __name__ == "__main__":
    main()
