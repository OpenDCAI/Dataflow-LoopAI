"""Durable Trainer jobs driven by an isolated ``codex exec`` process.

The MCP server is a dispatcher only.  A detached supervisor owns the Codex
conversation and persists its mailbox, so a client may disconnect while
prepare/run_prepared or the persistent Trainer worker is running.
"""
from __future__ import annotations

import argparse
import json
import os
import time
import uuid
from pathlib import Path
from typing import Any

from loopai.mcp.workflow import redact as _redact
from loopai.skills.ObtainerCLI.acquisition_subagent import (
    AcquisitionJobs,
    _lock,
    _provider_contract,
    _read,
    _cli,
)
from loopai.skills.ObtainerCLI.worker_runtime import _install_skill, _json_write, _resolve_provider, _workspace
from loopai.skills.Trainer.mcp_process import stop_training, training_states


class TrainerJobs(AcquisitionJobs):
    """File-backed Trainer MCP jobs using the shared Codex supervisor."""

    label = "Trainer"
    tool_prefix = "trainer"
    worker_module = __name__
    warehouse_lock = ".trainer-mcp.lock"

    def __init__(self, root: str | Path | None = None, workspace: str | Path | None = None):
        workspace = Path(workspace).resolve() if workspace else _workspace()
        super().__init__(root or os.environ.get("LOOPAI_TRAINER_JOBS_DIR")
                         or workspace / "outputs/trainer/mcp_jobs", workspace)

    def start(
        self,
        *,
        state: dict[str, Any] | None = None,
        config_path: str | None = None,
        output_dir: str | None = None,
        task_id: str = "",
        model: str = "",
        timeout_seconds: int = 86400,
        message: str = "",
        request_id: str = "",
    ) -> dict[str, Any]:
        if not isinstance(state, dict):
            state = {}
        state = _redact(state)
        if config_path:
            config = Path(config_path).expanduser().resolve()
            if not config.is_file():
                raise ValueError(f"Trainer config not found: {config}")
        else:
            config = None
        if not 1 <= timeout_seconds <= 172800:
            raise ValueError("timeout_seconds must be 1..172800 (per attempt)")
        requested_output = Path(output_dir).expanduser().resolve() if output_dir else None
        contract = {
            "state": state,
            "config_path": str(config) if config else "",
            "output_dir": str(requested_output) if requested_output else "",
            "task_id": task_id,
            "model": model,
            "timeout_seconds": timeout_seconds,
            "message": _redact(message),
        }
        request_digest = __import__("hashlib").sha256(
            json.dumps(contract, sort_keys=True, ensure_ascii=False, default=str).encode()
        ).hexdigest()
        with _lock(self.root / ".dispatch.lock"):
            key_path = self.root / ("request_" + __import__("hashlib").sha256(request_id.encode()).hexdigest() + ".json")
            if request_id and key_path.is_file():
                saved = _read(key_path)
                if saved["contract"] != request_digest:
                    raise ValueError("request_id already exists with different Trainer inputs")
                return self.status(saved["job_id"])
            provider, _ = _resolve_provider(requested_output or self.root, model or None)
            binary = _cli(self.workspace)
            job_id = uuid.uuid4().hex
            directory = self.root / job_id
            directory.mkdir(mode=0o700)
            run_output = requested_output or (directory / "trainer_output")
            run_output.mkdir(parents=True, exist_ok=True)
            contract["output_dir"] = str(run_output)
            contract["task_id"] = task_id or str(state.get("task_id") or job_id)
            # The shared Codex worker uses this field for its per-job writer
            # lock and prompt context. Trainer has no warehouse, so its output
            # directory is the isolated resource being protected.
            contract["warehouse"] = str(run_output)
            state_record = {
                "job_id": job_id, "created_at": time.time(), "task_state": "queued",
                "contract": contract, "provider_contract": _provider_contract(provider),
                "cli": binary, "workspace": str(self.workspace), "thread_id": None,
                "history": [], "attempt": 0,
            }
            _json_write(directory / "trainer_state.json", state)
            _json_write(directory / "thread.json", {
                "resolved_model": provider["model"], "model_source": "mcp_subagent",
                "trainer_output_dir": str(run_output),
            })
            with _lock(directory / ".lock"):
                self._save(directory, state_record)
                if request_id:
                    _json_write(key_path, {"job_id": job_id, "contract": request_digest})
                self._launch(directory, state_record, self._start_prompt(directory, state_record))
            return self._reply(directory, state_record)

    @staticmethod
    def _start_prompt(directory: Path, state: dict[str, Any]) -> str:
        contract = state["contract"]
        return (
            f"Trainer job directory: {directory}\n"
            f"Read the complete input state from {directory / 'trainer_state.json'}.\n"
            f"Trainer output directory: {contract['output_dir']}\n"
            f"Starter config path: {contract['config_path'] or '(use state/config resolution)'}\n"
            f"Task id: {contract['task_id'] or '(derive a stable id)'}\n\n"
            "Pass the job task id as thread_id and job output directory as output_dir to Trainer APIs. "
            "Use the loaded skills/Trainer/SKILL.md and execute the Trainer workflow. "
            "For a new run call Trainer.prepare first; never call the legacy Trainer.run "
            "for this MCP task. After prepare call Trainer.run_prepared with that exact path "
            "and version id. "
            "Use the Trainer persistent worker, and inspect events/status/analyze artifacts before "
            "reporting success. Write a concise report under the job directory or trainer output. "
            "Return the required result JSON with status, summary, details_path, questions and error.\n"
            + (contract.get("message") or "")
        )

    def _prepare(self, directory: Path, state: dict[str, Any], provider: dict[str, Any]) -> str:
        contract = state["contract"]
        home = directory / "codex_home"
        work = directory / "workspace"
        home.mkdir(exist_ok=True)
        work.mkdir(exist_ok=True)
        config = (
            f'model_provider = "trainer"\nmodel = {json.dumps(provider["model"])}\n'
            'approval_policy = "never"\nsandbox_mode = "danger-full-access"\n'
            '[features]\nmulti_agent = true\n[model_providers.trainer]\n'
            'name = "LoopAI trainer"\n'
            f'base_url = {json.dumps(provider["base_url"])}\nenv_key = "CODEX_API_KEY"\n'
            f'wire_api = {json.dumps(provider.get("wire_api") or "responses")}\n'
            'supports_websockets = false\n'
        )
        (home / "config.toml").write_text(config, encoding="utf-8")
        skill_target = _install_skill(self.workspace, home, "Trainer")

        instructions = (
            f"You are the delegated LoopAI Trainer agent. Read {skill_target}.\n"
            "Use native Codex sub-agents only when the skill calls for independent review.\n"
            "The outer MCP coordinator owns user interaction; never wait on stdin.\n"
            "Mandatory sequence: prepare, then run_prepared. Use persistent_worker and return a structured result.\n"
        )
        (home / "AGENTS.md").write_text(instructions, encoding="utf-8")
        return self._start_prompt(directory, state)

    def _environment(self, directory: Path, state: dict[str, Any]) -> dict[str, str]:
        return {"TRAINER_MCP_JOB_DIR": str(directory)}

    def _accept(self, directory: Path, state: dict[str, Any]) -> None:
        runs = training_states(directory)
        if not runs:
            raise ValueError("Trainer acceptance failed: no persistent training run was recorded")
        path, run = runs[-1]
        if run.get("status") != "completed":
            raise ValueError(f"Trainer acceptance failed: training status is {run.get('status')}")
        from loopai.skills.Trainer.utils.persistent_worker import load_worker_result
        result = load_worker_result(path.parent / "worker_result.pkl")
        trainer = (result.get("state") or {}).get("trainer") or {}
        if result.get("ok") is not True or trainer.get("trainer_training_success") is not True:
            raise ValueError("Trainer acceptance failed: persistent worker did not report training success")

    def cancel(self, job_id: str) -> dict[str, Any]:
        directory = self._directory(job_id)
        # training_launch holds the same job lock and refuses new processes
        # after the shared cancel path persists the cancelled state.
        result = super().cancel(job_id)
        if result["task_state"] == "cancelled":
            with _lock(directory / ".lock"):
                stopped = stop_training(directory)
                state = _read(directory / "job.json")
                state["stopped_training_groups"] = sorted(set(
                    state.get("stopped_training_groups", []) + stopped))
                self._save(directory, state)
                result = self._reply(directory, state)
        return result

    def worker(self, job_id: str) -> None:
        try:
            super().worker(job_id)
        finally:
            directory = self._directory(job_id)
            with _lock(directory / ".lock"):
                state = _read(directory / "job.json")
                if state["task_state"] in {"failed", "cancelled"}:
                    stop_training(directory)

    def status(self, job_id: str) -> dict[str, Any]:
        result = super().status(job_id)
        if result["task_state"] in {"failed", "cancelled"}:
            directory = self._directory(job_id)
            with _lock(directory / ".lock"):
                stop_training(directory)
        return result

    def events(self, job_id: str) -> dict[str, Any]:
        # Read the Codex JSONL stream persisted by the shared workflow runtime.
        # This keeps MCP event inspection usable in minimal deployments that do
        # not install Trainer's optional database/event dependencies.
        directory = self._directory(job_id)
        records: list[dict[str, Any]] = []
        paths = sorted(directory.glob("attempt_*.events.jsonl"))
        for path in paths:
            with path.open(encoding="utf-8", errors="replace") as handle:
                for line in handle:
                    try:
                        value = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(value, dict):
                        records.append(value)
        current = _read(directory / "job.json")
        task_state = str(current.get("task_state") or "running")
        # Keep every MCP operation on the common result envelope.  In
        # particular, the transport wrapper uses this field to set isError;
        # omitting it makes a successful events read raise KeyError.
        status = task_state if task_state in {"success", "failed", "needs_input", "cancelled"} else "success"
        return {"job_id": job_id, "status": status, "task_state": task_state,
                "summary": f"Loaded {len(records)} persisted Trainer events.",
                "events": records, "events_paths": [str(path) for path in paths],
                "details_path": str(directory / "details.json"), "questions": current.get("questions", []),
                "input_request_id": current.get("input_request_id"),
                "error": current.get("error")}

    def analyze(self, job_id: str) -> dict[str, Any]:
        directory = self._directory(job_id)
        state = _read(directory / "job.json")
        contract = state["contract"]
        from loopai.skills import Trainer
        runs = training_states(directory)
        training_dir = runs[-1][0].parent if runs else Path(contract["output_dir"])
        analysis = Trainer.analyze_results(
            task_id=str(contract.get("task_id") or job_id),
            output_dir=contract["output_dir"],
            trainer_task_id=str(contract.get("task_id") or job_id),
            training_output_dir=str(training_dir),
        )
        ok = bool(isinstance(analysis, dict) and analysis.get("ok") is True)
        error = None
        if not ok:
            reason = ((analysis.get("error") or analysis.get("message"))
                      if isinstance(analysis, dict) else None)
            if isinstance(reason, dict):
                reason = reason.get("reason") or reason.get("detail") or reason.get("message") or json.dumps(reason)
            error = {"code": "ANALYSIS_FAILED",
                     "reason": str(reason or "Trainer analysis did not return a successful result.")}
        report = directory / "analysis.json"
        _json_write(report, analysis if isinstance(analysis, dict) else {"error": "invalid analysis result"})
        return {"job_id": job_id, "status": "success" if ok else "failed",
                "task_state": "success" if ok else "failed",
                "summary": "Trainer artifacts analyzed." if ok else "Trainer artifact analysis failed.",
                "analysis": analysis, "details_path": str(report),
                "questions": [], "input_request_id": None,
                "error": error}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs-dir", type=Path)
    parser.add_argument("--workspace", type=Path)
    parser.add_argument("--worker", type=str)
    args = parser.parse_args()
    jobs = TrainerJobs(args.jobs_dir, args.workspace)
    if args.worker:
        jobs.worker(args.worker)
    else:
        raise SystemExit("Trainer MCP workers require --worker")


if __name__ == "__main__":
    main()
