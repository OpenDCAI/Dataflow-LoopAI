"""Reusable Codex CLI job dispatch for skill-backed workflow sub-agents."""
from __future__ import annotations

import hashlib
import json
import time
import uuid
from pathlib import Path
from typing import Any

from loopai.skills.ObtainerCLI.acquisition_subagent import (
    AcquisitionJobs,
    _cli,
    _lock,
    _provider_contract,
    _read,
)
from loopai.skills.ObtainerCLI.worker_runtime import _json_write, _resolve_provider, _workspace


def redact(value: Any, key: str = "") -> Any:
    """Prevent credentials in workflow state from reaching job artifacts."""
    name = key.lower()
    if (any(marker in name for marker in ("api_key", "apikey", "secret", "password"))
            or name in {"token", "access_token", "refresh_token", "auth_token", "bearer_token",
                        "hf_token", "huggingface_token"}):
        return "<redacted>" if value not in (None, "") else value
    if isinstance(value, dict):
        return {str(k): redact(v, str(k)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(item, key) for item in value]
    return value


class WorkflowJobs(AcquisitionJobs):
    """A skill-specific facade over the durable acquisition job runtime.

    Subclasses provide the skill prompt, skill-specific Codex home, and artifact
    acceptance check. The inherited worker owns process groups, locks, mailbox,
    reconnect, cancellation, retry, and child-result validation.
    """

    skill_name = "workflow"

    def __init__(self, root: str | Path | None = None, workspace: str | Path | None = None):
        workspace = Path(workspace).resolve() if workspace else _workspace()
        super().__init__(root or workspace / "outputs" / self.skill_name / "mcp_jobs", workspace)

    def start(
        self,
        *,
        state: dict[str, Any] | None = None,
        output_dir: str | None = None,
        task_id: str = "",
        model: str = "",
        timeout_seconds: int = 3600,
        message: str = "",
        request_id: str = "",
        **inputs: Any,
    ) -> dict[str, Any]:
        state = redact(state if isinstance(state, dict) else {})
        if not 1 <= timeout_seconds <= 172800:
            raise ValueError("timeout_seconds must be 1..172800 (per attempt)")
        requested_output = Path(output_dir).expanduser().resolve() if output_dir else None
        contract = {
            "state": state,
            "output_dir": str(requested_output) if requested_output else "",
            "task_id": task_id,
            "model": model,
            "timeout_seconds": timeout_seconds,
            "message": redact(message),
            **redact(inputs),
        }
        digest = hashlib.sha256(json.dumps(contract, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()
        with _lock(self.root / ".dispatch.lock"):
            key_path = self.root / ("request_" + hashlib.sha256(request_id.encode()).hexdigest() + ".json")
            if request_id and key_path.is_file():
                saved = _read(key_path)
                if saved["contract"] != digest:
                    raise ValueError("request_id already exists with different workflow inputs")
                return self.status(saved["job_id"])
            provider, _ = _resolve_provider(requested_output or self.root, model or None)
            binary = _cli(self.workspace)
            job_id = uuid.uuid4().hex
            directory = self.root / job_id
            directory.mkdir(mode=0o700)
            run_output = requested_output or directory / f"{self.skill_name}_output"
            run_output.mkdir(parents=True, exist_ok=True)
            contract["output_dir"] = str(run_output)
            # The shared worker serializes its resource through ``warehouse``;
            # for non-lake workflows the isolated output is that resource.
            # Exporters and other lake-backed workflows may provide an
            # explicit warehouse so independent MCP servers serialize writes
            # to the same DataMixer catalog.
            resource = inputs.get("warehouse") or inputs.get("lake")
            contract["warehouse"] = str(Path(resource).expanduser().resolve()) if resource else str(run_output)
            record = {
                "job_id": job_id, "created_at": time.time(), "task_state": "queued",
                "contract": contract, "provider_contract": _provider_contract(provider),
                "cli": binary, "workspace": str(self.workspace), "thread_id": None,
                "history": [], "attempt": 0,
            }
            _json_write(directory / "workflow_state.json", state)
            _json_write(directory / "thread.json", {
                "resolved_model": provider["model"], "model_source": "mcp_subagent",
                "workflow": self.skill_name, "output_dir": str(run_output),
            })
            with _lock(directory / ".lock"):
                self._save(directory, record)
                if request_id:
                    _json_write(key_path, {"job_id": job_id, "contract": digest})
                self._launch(directory, record, self._start_prompt(directory, record))
            return self._reply(directory, record)

    def _start_prompt(self, directory: Path, record: dict[str, Any]) -> str:
        contract = record["contract"]
        return (
            f"Workflow job directory: {directory}\n"
            f"Read input state from {directory / 'workflow_state.json'}.\n"
            f"Output directory: {contract['output_dir']}\n"
            f"Task id: {contract.get('task_id') or '(derive a stable id)'}\n\n"
            f"Load the {self.skill_name} skill and execute the requested workflow.\n"
            "Do not wait for stdin. Write complete evidence under the job/output directory.\n"
            "Return the required result JSON with status, summary, details_path, questions and error.\n"
            + (contract.get("message") or "")
        )

    def _prepare(self, directory: Path, state: dict[str, Any], provider: dict[str, Any]) -> str:
        raise NotImplementedError

    def _environment(self, directory: Path, state: dict[str, Any]) -> dict[str, str]:
        return {}

    def _accept(self, directory: Path, state: dict[str, Any]) -> None:
        return None

    def events(self, job_id: str) -> dict[str, Any]:
        """Return the raw persisted Codex stream for a workflow job.

        The Codex JSON stream is the durable source available in every
        deployment, including minimal installations without the optional
        Configer/Tortoise event backend.  Keep the records intact so callers
        can inspect provider and tool events themselves.
        """
        directory = self._directory(job_id)
        records: list[dict[str, Any]] = []
        for path in sorted(directory.glob("attempt_*.events.jsonl")):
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
        status = task_state if task_state in {"success", "failed", "needs_input", "cancelled"} else "success"
        return {
            "job_id": job_id,
            "status": status,
            "task_state": task_state,
            "summary": f"Loaded {len(records)} persisted {self.skill_name} events.",
            "events": records,
            "events_paths": [str(path) for path in sorted(directory.glob("attempt_*.events.jsonl"))],
            "details_path": str(directory / "details.json"),
            "questions": current.get("questions", []),
            "input_request_id": current.get("input_request_id"),
            "error": current.get("error"),
        }
