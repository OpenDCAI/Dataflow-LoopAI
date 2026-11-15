"""Standalone MCP transport for durable Codex CLI acquisition sub-agents."""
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

from loopai.skills.ObtainerCLI.acquisition_subagent import AcquisitionJobs, _safe_error
from loopai.skills.ObtainerCLI.worker_runtime import _json_write


def create_server(jobs: AcquisitionJobs, server: FastMCP | None = None) -> FastMCP:
    server = server or FastMCP(
        "LoopAI dataset acquisition",
        instructions=(
            "Delegate dataset discovery, download, normalization, DataMixer L3 ingest and indexing. "
            "Start returns immediately. Poll task_state: queued/running mean unfinished even though "
            "status=success means the tool request succeeded. Only task_state=success means acquired. "
            "For needs_input, answer every question via acquisition_respond using input_request_id. "
            "Read details_path for full evidence. Failed results set isError and explain why. "
            "Jobs survive MCP disconnect/restart; use the same jobs directory."
        ),
    )

    async def invoke(operation: Callable, **kwargs) -> CallToolResult:
        try:
            payload = await asyncio.to_thread(operation, **kwargs)
        except Exception as exc:
            reason = _safe_error(exc)
            path = jobs.root / "errors" / f"{uuid.uuid4().hex}.json"
            payload = {
                "job_id": kwargs.get("job_id"), "status": "failed", "task_state": "failed",
                "summary": "Acquisition tool request failed: " + reason,
                "details_path": str(path), "questions": [], "input_request_id": None,
                "error": {"code": "REQUEST_ERROR", "reason": reason},
            }
            _json_write(path, {**payload, "operation": operation.__name__, "timestamp": time.time()})
        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps(payload, ensure_ascii=False))],
            structuredContent=payload, isError=payload["status"] == "failed",
        )

    @server.tool(annotations=ToolAnnotations(destructiveHint=False, openWorldHint=True))
    async def acquisition_start(
        warehouse: str, objective: str, keywords: str = "",
        analysis_reports: list[str] | None = None, target_datasets: int = 3,
        max_rows_per_dataset: int = 100000, max_bytes_per_dataset: int = 1073741824,
        model: str = "", timeout_seconds: int = 21600, message: str = "", request_id: str = "",
    ) -> CallToolResult:
        """Start an asynchronous Codex CLI acquisition job in an initialized DataMixer warehouse.

        Supply request_id to deduplicate reconnects. Each job has a separate Codex home and
        durable run directory; no outer collaboration slot is used. The acquisition CLI
        uses native sub-agents per dataset for download and ordinary SFT Alpaca
        normalization; database-asset objectives retain their intermediate format.
        Per-attempt timeout
        is 1..86400 seconds. Acquisition ingests at least two datasets and builds an index.
        """
        return await invoke(jobs.start, warehouse=warehouse, objective=objective, keywords=keywords,
                            analysis_reports=analysis_reports, target_datasets=target_datasets,
                            max_rows_per_dataset=max_rows_per_dataset,
                            max_bytes_per_dataset=max_bytes_per_dataset, model=model,
                            timeout_seconds=timeout_seconds, message=message, request_id=request_id)

    @server.tool(annotations=ToolAnnotations(destructiveHint=False, idempotentHint=True))
    async def acquisition_status(job_id: str) -> CallToolResult:
        """Read durable state and questions; reconcile a lost worker as failed. Poll with backoff."""
        return await invoke(jobs.status, job_id=job_id)


    @server.tool(annotations=ToolAnnotations(destructiveHint=False, idempotentHint=True, openWorldHint=True))
    async def acquisition_respond(job_id: str, input_request_id: str, answers: dict[str, str]) -> CallToolResult:
        """Answer all pending question IDs and resume the same Codex conversation asynchronously.

        input_request_id comes from status; answers maps each question ID to nonempty text.
        Redelivering identical answers is safe; conflicting or stale answers fail explicitly.
        """
        return await invoke(jobs.respond, job_id=job_id, input_request_id=input_request_id, answers=answers)

    @server.tool(annotations=ToolAnnotations(destructiveHint=False, idempotentHint=True))
    async def acquisition_cancel(job_id: str) -> CallToolResult:
        """Cancel this job and its owned CLI process group; retain partial artifacts and logs.

        Completed jobs retain their result. Cancelled jobs cannot be resumed; start a new job.
        """
        return await invoke(jobs.cancel, job_id=job_id)

    @server.tool(annotations=ToolAnnotations(destructiveHint=False, openWorldHint=True))
    async def acquisition_retry(job_id: str, message: str = "") -> CallToolResult:
        """Retry a failed job using its artifacts and Codex conversation, if available.

        message may contain corrective instructions. needs_input jobs require respond instead.
        """
        return await invoke(jobs.retry, job_id=job_id, message=message)

    return server


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs-dir", type=Path, help="Durable task records; reuse across server restarts")
    parser.add_argument("--workspace", type=Path, help="LoopAI checkout (defaults to this repository)")
    args = parser.parse_args()
    create_server(AcquisitionJobs(args.jobs_dir, args.workspace)).run(transport="stdio")


if __name__ == "__main__":
    main()
