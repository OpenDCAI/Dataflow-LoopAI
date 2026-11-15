"""Durable asynchronous dataset-acquisition jobs backed by ``codex exec``.

The MCP process owns dispatch only. Each attempt runs in a detached supervisor
with its own Codex home, process group, conversation and file-backed mailbox.
No in-memory task or MCP connection is needed to keep a job alive.
"""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Iterator

from .worker_runtime import _install_skill, _json_write, _resolve_provider, _workspace

TERMINAL = {"success", "failed", "cancelled"}
ACTIVE = {"queued", "running"}
RESULT_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["status", "summary", "details_path", "questions", "error"],
    "properties": {
        "status": {"type": "string", "enum": ["success", "failed", "needs_input", "cancelled"]},
        "summary": {"type": "string"},
        "details_path": {"type": "string"},
        "questions": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["id", "question", "options"],
            "properties": {"id": {"type": "string"}, "question": {"type": "string"},
                           "options": {"type": "array", "items": {"type": "string"}}},
        }},
        "error": {"type": ["string", "null"]},
    },
}


def _read(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object: {path}")
    return value


@contextlib.contextmanager
def _lock(path: Path) -> Iterator[None]:
    with path.open("a", encoding="utf-8") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def _ticks(pid: int) -> str:
    try:
        # comm may contain spaces or parentheses; fields after its final ')' are stable.
        fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        return fields[19] if fields[0] != "Z" else ""
    except (OSError, IndexError):
        return ""


def _alive(state: dict[str, Any]) -> bool:
    pid = state.get("worker_pid")
    return bool(pid and state.get("worker_ticks") and _ticks(int(pid)) == state["worker_ticks"])


def _stop_group(pid: int) -> None:
    """Stop a process group whose ownership was verified by the caller."""
    with contextlib.suppress(ProcessLookupError):
        os.killpg(pid, signal.SIGTERM)
    deadline = time.monotonic() + 1
    while time.monotonic() < deadline:
        try:
            os.killpg(pid, 0)
        except ProcessLookupError:
            return
        time.sleep(0.05)
    with contextlib.suppress(ProcessLookupError):
        os.killpg(pid, signal.SIGKILL)


def _recover_thread(directory: Path, state: dict[str, Any]) -> None:
    events = directory / f"attempt_{state['attempt']:03d}.events.jsonl"
    if not events.is_file():
        return
    with events.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if event.get("type") == "thread.started" and event.get("thread_id"):
                state["thread_id"] = event["thread_id"]
                return


def _provider_contract(provider: dict[str, Any]) -> dict[str, str]:
    return {name: str(provider.get(name) or "") for name in ("model", "base_url", "wire_api")}


def _cli(workspace: Path) -> str:
    binary = os.environ.get("LOOPAI_CODEX_CLI") or shutil.which("codex")
    if not binary:
        raise RuntimeError("Codex CLI unavailable: set LOOPAI_CODEX_CLI or put codex on PATH")
    return str(Path(binary).expanduser().resolve())


def _safe_error(exc: object) -> str:
    text = str(exc)
    for key, value in os.environ.items():
        if ("KEY" in key or "TOKEN" in key or "SECRET" in key) and len(value) >= 8:
            text = text.replace(value, "<redacted>")
    return text[-1500:]


class AcquisitionJobs:
    label = "Acquisition"
    tool_prefix = "acquisition"
    worker_module = __name__
    warehouse_lock = ".acquisition-mcp.lock"

    def __init__(self, root: str | Path | None = None, workspace: str | Path | None = None):
        self.workspace = Path(workspace).resolve() if workspace else _workspace()
        self.root = Path(root or os.environ.get("LOOPAI_ACQUISITION_JOBS_DIR")
                         or self.workspace / "outputs/obtainer/mcp_jobs").expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)

    def _directory(self, job_id: str) -> Path:
        if not re.fullmatch(r"[0-9a-f]{32}", job_id):
            raise ValueError(f"Invalid job_id; use the id returned by {self.tool_prefix}_start")
        directory = self.root / job_id
        if not (directory / "job.json").is_file():
            raise ValueError(f"{self.label} job not found: {job_id}")
        return directory

    @staticmethod
    def _save(directory: Path, state: dict[str, Any]) -> None:
        state["updated_at"] = time.time()
        _json_write(directory / "job.json", state)
        # MCP replies stay small; this file is the full, inspectable task record.
        _json_write(directory / "details.json", {
            **state,
            "final_report_path": str(directory / "final_report.json"),
            "acceptance_report_path": str(directory / "acceptance_report.json"),
        })

    @staticmethod
    def _reply(directory: Path, state: dict[str, Any]) -> dict[str, Any]:
        task_state = state["task_state"]
        return {
            "job_id": state["job_id"],
            "status": task_state if task_state in TERMINAL | {"needs_input"} else "success",
            "task_state": task_state,
            "summary": state.get("summary", "")[:900] + f" Artifacts: {directory}.",
            "details_path": str(directory / "details.json"),
            "questions": state.get("questions", []),
            "input_request_id": state.get("input_request_id"),
            "error": state.get("error"),
        }

    def _launch(self, directory: Path, state: dict[str, Any], message: str) -> None:
        """Caller holds job lock; worker cannot enter until its PID is persisted."""
        attempt = int(state.get("attempt", 0)) + 1
        prompt_path = directory / f"attempt_{attempt:03d}.prompt.md"
        prompt_path.write_text(message, encoding="utf-8")
        state.update(task_state="queued", attempt=attempt, questions=[], input_request_id=None,
                     error=None, summary=f"{self.label} attempt accepted; poll {self.tool_prefix}_status.")
        log_path = directory / f"attempt_{attempt:03d}.supervisor.log"
        env = dict(os.environ)
        # The caller may use an isolated workspace (tests and embedded MCP
        # deployments commonly do). Keep the installed/source LoopAI package
        # importable by the detached supervisor in that case.
        package_root = Path(__file__).resolve().parents[3]
        python_paths = [str(self.workspace), str(package_root)]
        existing_pythonpath = env.get("PYTHONPATH", "")
        if existing_pythonpath:
            python_paths.append(existing_pythonpath)
        env["PYTHONPATH"] = os.pathsep.join(python_paths)
        command = [sys.executable, "-m", self.worker_module, "--jobs-dir", str(self.root),
                   "--workspace", str(self.workspace), "--worker", state["job_id"]]
        self._save(directory, state)
        try:
            with log_path.open("ab") as log:
                proc = subprocess.Popen(command, cwd=str(self.workspace), env=env,
                                        stdout=log, stderr=log, start_new_session=True)
            state.update(worker_pid=proc.pid, worker_ticks=_ticks(proc.pid),
                         supervisor_log=str(log_path))
        except Exception as exc:
            state.update(task_state="failed", error={"code": "LAUNCH_FAILED", "reason": _safe_error(exc)},
                         summary=f"Could not launch {self.label} supervisor: " + _safe_error(exc))
        self._save(directory, state)

    def start(self, *, warehouse: str, objective: str, keywords: str = "",
              analysis_reports: list[str] | None = None, target_datasets: int = 3,
              max_rows_per_dataset: int = 100000, max_bytes_per_dataset: int = 1073741824,
              model: str = "", timeout_seconds: int = 21600, message: str = "",
              request_id: str = "") -> dict[str, Any]:
        from . import dataset_acquisition_agent as acquisition

        if not objective.strip():
            raise ValueError("objective must describe the requested datasets")
        if target_datasets < 2 or not 1 <= max_rows_per_dataset <= 100000:
            raise ValueError("target_datasets must be >= 2; max_rows_per_dataset must be 1..100000")
        if not 1 <= max_bytes_per_dataset <= acquisition.DEFAULT_MAX_BYTES_PER_DATASET:
            raise ValueError(f"max_bytes_per_dataset must be 1..{acquisition.DEFAULT_MAX_BYTES_PER_DATASET}")
        if not 1 <= timeout_seconds <= 86400:
            raise ValueError("timeout_seconds must be 1..86400 (per attempt)")
        lake = Path(warehouse).expanduser().resolve()
        if not (lake / "datamixer.toml").is_file():
            raise ValueError(f"LAKE_NOT_LOADED: initialize or load warehouse first: {lake}")
        reports = [str(Path(p).expanduser().resolve()) for p in analysis_reports or []]
        for report in reports:
            if not Path(report).is_file():
                raise ValueError(f"Analysis report not found: {report}")
        contract = dict(warehouse=str(lake), objective=objective, keywords=keywords,
                        analysis_reports=reports, target_datasets=target_datasets,
                        max_rows_per_dataset=max_rows_per_dataset, max_bytes_per_dataset=max_bytes_per_dataset,
                        model=model, timeout_seconds=timeout_seconds, message=message)
        digest = hashlib.sha256(json.dumps(contract, sort_keys=True).encode()).hexdigest()
        # A caller-supplied key prevents duplicate workers after an MCP reconnect.
        with _lock(self.root / ".dispatch.lock"):
            key_path = self.root / ("request_" + hashlib.sha256(request_id.encode()).hexdigest() + ".json")
            if request_id and key_path.is_file():
                saved = _read(key_path)
                if saved["contract"] != digest:
                    raise ValueError("request_id already exists with different acquisition inputs")
                return self.status(saved["job_id"])
            provider, _ = _resolve_provider(lake, model or None)
            binary = _cli(self.workspace)
            job_id = uuid.uuid4().hex
            directory = self.root / job_id
            directory.mkdir(mode=0o700)
            state = {"job_id": job_id, "created_at": time.time(), "task_state": "queued",
                     "contract": contract, "provider_contract": _provider_contract(provider),
                     "cli": binary, "workspace": str(self.workspace), "thread_id": None,
                     "history": [], "attempt": 0}
            _json_write(directory / "thread.json", {"resolved_model": provider["model"],
                        "model_source": "mcp_subagent", "warehouse": str(lake)})
            prompt = acquisition.build_start_prompt(
                warehouse=lake, run_dir=directory, analysis_reports=reports, objective=objective,
                keywords=keywords, target_datasets=target_datasets,
                max_rows_per_dataset=max_rows_per_dataset, max_bytes_per_dataset=max_bytes_per_dataset,
                extra_message=message, python_executable=sys.executable, include_policy=False)
            with _lock(directory / ".lock"):
                self._save(directory, state)
                if request_id:
                    _json_write(key_path, {"job_id": job_id, "contract": digest})
                self._launch(directory, state, prompt)
            return self._reply(directory, state)

    def status(self, job_id: str) -> dict[str, Any]:
        directory = self._directory(job_id)
        with _lock(directory / ".lock"):
            state = _read(directory / "job.json")
            if state["task_state"] in ACTIVE and not _alive(state):
                self._stop_recorded_cli(state)
                _recover_thread(directory, state)
                state.update(task_state="failed", summary=f"{self.label} supervisor exited unexpectedly; inspect logs and retry.",
                             error={"code": "WORKER_LOST", "reason": "The recorded supervisor process is no longer alive."})
                self._save(directory, state)
            return self._reply(directory, state)


    @staticmethod
    def _stop_recorded_cli(state: dict[str, Any]) -> None:
        pid = state.get("cli_pid")
        if pid and state.get("cli_ticks") and _ticks(int(pid)) == state["cli_ticks"]:
            with contextlib.suppress(ProcessLookupError):
                if os.getpgid(int(pid)) == int(pid):
                    _stop_group(int(pid))

    def respond(self, job_id: str, input_request_id: str, answers: dict[str, str]) -> dict[str, Any]:
        directory = self._directory(job_id)
        with _lock(directory / ".lock"):
            state = _read(directory / "job.json")
            # Repeated delivery of the same answer must not start another worker.
            for entry in state["history"]:
                if entry.get("input_request_id") == input_request_id:
                    if entry["answers"] != answers:
                        raise ValueError("This input_request_id has already been answered differently")
                    return self._reply(directory, state)
            if state["task_state"] != "needs_input" or state["input_request_id"] != input_request_id:
                raise ValueError(f"No matching pending input request; read {self.tool_prefix}_status first")
            expected = {item["id"] for item in state["questions"]}
            if set(answers) != expected or any(not isinstance(v, str) or not v.strip() for v in answers.values()):
                raise ValueError("Provide one non-empty text answer for every pending question id")
            entry = {"input_request_id": input_request_id, "questions": state["questions"],
                     "answers": answers, "answered_at": time.time()}
            state["history"].append(entry)
            self._launch(directory, state, f"Continue this {self.label} task after the coordinator answered:\n"
                         + json.dumps(entry, ensure_ascii=False))
            return self._reply(directory, state)

    def retry(self, job_id: str, message: str = "") -> dict[str, Any]:
        # Reconcile a dead worker before acquiring the mutation lock.
        self.status(job_id)
        directory = self._directory(job_id)
        with _lock(directory / ".lock"):
            state = _read(directory / "job.json")
            if state["task_state"] != "failed":
                raise ValueError("Only failed jobs can be retried; respond to needs_input jobs instead")
            state["history"].append({"retry_at": time.time(), "error": state.get("error"), "message": message})
            self._launch(directory, state, f"Resume the failed {self.label} task from its last consistent artifacts.\n" + message)
            return self._reply(directory, state)

    def cancel(self, job_id: str) -> dict[str, Any]:
        directory = self._directory(job_id)
        with _lock(directory / ".lock"):
            state = _read(directory / "job.json")
            if state["task_state"] in TERMINAL:
                return self._reply(directory, state)
            owned_pid = int(state["worker_pid"]) if _alive(state) else None
            state.update(task_state="cancelled", questions=[], input_request_id=None, error=None,
                         summary=f"{self.label} cancelled. Partial artifacts and logs are retained.")
            self._save(directory, state)
            self._stop_recorded_cli(state)
            if owned_pid:
                # The supervisor handles cleanup of its separately owned CLI group.
                # Never signal a PID unless its recorded start time still matches.
                try:
                    if os.getpgid(owned_pid) == owned_pid:
                        os.killpg(owned_pid, signal.SIGTERM)
                except ProcessLookupError:
                    owned_pid = None
        if owned_pid:
            deadline = time.monotonic() + 1.0
            while time.monotonic() < deadline:
                try:
                    os.killpg(owned_pid, 0)
                except ProcessLookupError:
                    break
                time.sleep(0.05)
            else:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(owned_pid, signal.SIGKILL)
        return self._reply(directory, state)

    def _finish(self, directory: Path, attempt: int, **changes: Any) -> None:
        with _lock(directory / ".lock"):
            state = _read(directory / "job.json")
            if state["attempt"] != attempt or state["task_state"] == "cancelled":
                return
            state.update(changes)
            self._save(directory, state)

    def _prepare(self, directory, state, provider):
        home = directory / "codex_home"
        work = directory / "workspace"
        home.mkdir(exist_ok=True)
        work.mkdir(exist_ok=True)
        # A per-job home avoids concurrent jobs overwriting provider/session state.
        config = (f'model_provider = "acquisition"\nmodel = {json.dumps(provider["model"])}\n'
                  'approval_policy = "never"\nsandbox_mode = "danger-full-access"\n'
                  '[features]\nmulti_agent = true\n'
                  '[model_providers.acquisition]\nname = "LoopAI acquisition"\n'
                  f'base_url = {json.dumps(provider["base_url"])}\nenv_key = "CODEX_API_KEY"\n'
                  f'wire_api = {json.dumps(provider.get("wire_api") or "responses")}\n'
                  'supports_websockets = false\n')
        (home / "config.toml").write_text(config, encoding="utf-8")
        skill_target = _install_skill(self.workspace, home, "DatasetAcquisition")
        instructions = f"Read {skill_target} before acting.\n\n" + """
You are the dataset-acquisition coordinator controlled by an outer MCP agent.
Follow the acquisition skill, including its database-assets exception.
Do not launch nested Codex CLI processes or MCP services. Do not run DataFlow,
export or training.
Success requires final_report.json with ok=true, at least two ingested datasets
and a completed index build.
If a required decision cannot be inferred, return needs_input with unique
question ids and options, then end this turn. The outer agent will answer and
resume the same conversation; never guess or wait on interactive stdin.
Use the final JSON schema, with questions=[] unless needs_input and an explicit
error reason on failure. Keep summary short and details in files under this run.
"""
        (home / "AGENTS.md").write_text(instructions, encoding="utf-8")
        return "Complete acquisition using the original objective and constraints."

    def _environment(self, directory, state):
        return {}

    def _accept(self, directory, state):
        from .dataset_acquisition_agent import _validate_successful_run_artifacts
        acceptance = _validate_successful_run_artifacts(directory)
        if not acceptance["ok"]:
            raise ValueError("Acquisition acceptance failed: " + json.dumps(acceptance["issues"]))

    def worker(self, job_id: str) -> None:
        os.umask(0o077)
        directory = self._directory(job_id)
        stopped = False

        def on_stop(_signum: int, _frame: Any) -> None:
            nonlocal stopped
            stopped = True

        signal.signal(signal.SIGTERM, on_stop)
        proc: subprocess.Popen | None = None
        lake_lock = None
        attempt = 0
        try:
            with _lock(directory / ".lock"):
                state = _read(directory / "job.json")
                attempt = state["attempt"]
                if state["task_state"] != "queued" or state["worker_pid"] != os.getpid():
                    return
                state.update(summary=f"Waiting for exclusive {self.label} access to the warehouse.")
                self._save(directory, state)
            contract = state["contract"]
            # Jobs may run on different MCP servers. A lock in the warehouse
            # serializes MCP acquisition/index writers across their jobs roots.
            lake_lock = (Path(contract["warehouse"]) / self.warehouse_lock).open("a")
            while True:
                if stopped:
                    self._finish(directory, attempt, task_state="cancelled", summary=f"{self.label} cancelled.")
                    return
                try:
                    fcntl.flock(lake_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    time.sleep(0.1)
            with _lock(directory / ".lock"):
                state = _read(directory / "job.json")
                if state["task_state"] == "cancelled" or stopped:
                    return
                state.update(task_state="running", summary=f"Codex CLI is running the {self.label} task.")
                self._save(directory, state)
            provider, _ = _resolve_provider(contract["warehouse"], contract["model"] or None)
            if _provider_contract(provider) != state["provider_contract"]:
                raise ValueError("Provider/model routing changed since dispatch; start a new job instead")
            task_prompt = self._prepare(directory, state, provider)
            home = directory / "codex_home"
            work = directory / "workspace"
            schema = directory / "result.schema.json"
            _json_write(schema, RESULT_SCHEMA)
            final = directory / f"attempt_{attempt:03d}.result.json"
            events = directory / f"attempt_{attempt:03d}.events.jsonl"
            stderr = directory / f"attempt_{attempt:03d}.stderr.log"
            prompt = (f"Run directory: {directory}\nWarehouse: {contract['warehouse']}\n"
                      f"LoopAI source workspace: {self.workspace}. Resolve repository-relative scripts, "
                      "examples and implementation paths against that workspace. "
                      "Use absolute artifact paths for this job.\n"
                      f"Read previous evidence and answers in {directory / 'details.json'}.\n"
                      f"Original constraints:\n{json.dumps(contract, ensure_ascii=False)}\n\n"
                      + task_prompt + "\n"
                      + (directory / f"attempt_{attempt:03d}.prompt.md").read_text())
            args = [state["cli"], "exec"]
            if state.get("thread_id"):
                args.append("resume")
            args += ["--json", "--output-schema", str(schema), "--output-last-message", str(final),
                     "--skip-git-repo-check", "--model", provider["model"]]
            if state.get("thread_id"):
                args.append(state["thread_id"])
            args.append("-")
            env = dict(os.environ, CODEX_HOME=str(home), CODEX_API_KEY=provider.get("api_key") or "",
                       LOOPAI_PYTHON_EXECUTABLE=sys.executable)
            for name in ("CODEX_THREAD_ID", "CODEX_USE_PROJECT_CONFIG", "TASK_ID", "task_id", "DB_PATH"):
                env.pop(name, None)
            package_root = Path(__file__).resolve().parents[3]
            python_paths = [str(self.workspace), str(package_root)]
            if env.get("PYTHONPATH"):
                python_paths.append(env["PYTHONPATH"])
            env["PYTHONPATH"] = os.pathsep.join(python_paths)
            env.update(self._environment(directory, state))
            input_path = directory / f"attempt_{attempt:03d}.stdin.md"
            input_path.write_text(prompt, encoding="utf-8")
            with _lock(directory / ".lock"):
                latest = _read(directory / "job.json")
                if latest["task_state"] == "cancelled" or stopped:
                    return
                with input_path.open("rb") as source, events.open("wb") as stdout, stderr.open("wb") as err:
                    proc = subprocess.Popen(args, cwd=str(work), env=env, stdin=source, stdout=stdout,
                                            stderr=err, start_new_session=True)
                latest.update(cli_pid=proc.pid, cli_ticks=_ticks(proc.pid),
                              events_path=str(events), stderr_path=str(stderr))
                self._save(directory, latest)
            deadline = time.monotonic() + contract["timeout_seconds"]
            timed_out = False
            while proc.poll() is None:
                if stopped or time.monotonic() >= deadline:
                    timed_out = not stopped
                    _stop_group(proc.pid)
                    proc.wait()
                    break
                time.sleep(0.1)
            _recover_thread(directory, state)
            thread_id = state.get("thread_id")
            if thread_id:
                self._finish(directory, attempt, thread_id=thread_id)
            if timed_out:
                raise TimeoutError(f"Codex CLI exceeded {contract['timeout_seconds']} seconds")
            if stopped:
                self._finish(directory, attempt, task_state="cancelled", summary=f"{self.label} cancelled.", error=None)
                return
            if proc.returncode:
                tail = stderr.read_text(encoding="utf-8", errors="replace")[-1000:]
                raise RuntimeError(f"Codex CLI exited with code {proc.returncode}: {tail}")
            result = _read(final)
            _validate_result(result)
            task_state = result["status"]
            report = result["details_path"]
            if report:
                report_path = Path(report)
                report_path = report_path if report_path.is_absolute() else work / report_path
                report_path = report_path.resolve()
                run_output = Path(str(contract.get("output_dir") or directory)).resolve()
                allowed_roots = (directory.resolve(), run_output)
                if not any(report_path.is_relative_to(root) for root in allowed_roots) or not report_path.is_file():
                    raise ValueError(
                        "Child details_path must point to an existing report inside its run directory "
                        "or explicitly requested output_dir"
                    )
                report = str(report_path)
            if task_state == "success":
                self._accept(directory, state)
            self._finish(directory, attempt, task_state=task_state, summary=result["summary"],
                         questions=result["questions"],
                         input_request_id=uuid.uuid4().hex if task_state == "needs_input" else None,
                         child_details_path=report or None,
                         error={"code": self.tool_prefix.upper() + "_FAILED", "reason": result["error"]}
                         if task_state == "failed" else None)
        except Exception as exc:
            self._finish(directory, attempt, task_state="failed", summary=f"{self.label} failed: " + _safe_error(exc),
                         error={"code": "TIMEOUT" if isinstance(exc, TimeoutError) else "WORKER_ERROR",
                                "reason": _safe_error(exc)}, questions=[], input_request_id=None)
        finally:
            if proc is not None:
                # Also reap shell/download children when CLI exits or parsing fails.
                _stop_group(proc.pid)
                proc.wait()
            if lake_lock is not None:
                lake_lock.close()


def _validate_result(result: dict[str, Any]) -> None:
    if set(result) != set(RESULT_SCHEMA["required"]):
        raise ValueError("Child result does not match the required sub-agent result fields")
    if result["status"] not in TERMINAL | {"needs_input"}:
        raise ValueError("Invalid child status")
    if not isinstance(result["summary"], str) or not result["summary"].strip():
        raise ValueError("Child summary must be non-empty text")
    if not isinstance(result["details_path"], str) or not isinstance(result["questions"], list):
        raise ValueError("Invalid child details_path or questions")
    ids = set()
    for item in result["questions"]:
        if (not isinstance(item, dict) or set(item) != {"id", "question", "options"}
                or not isinstance(item["id"], str) or not item["id"].strip() or item["id"] in ids
                or not isinstance(item["question"], str) or not item["question"].strip()
                or not isinstance(item["options"], list) or not all(isinstance(v, str) for v in item["options"])):
            raise ValueError("Invalid or duplicate child question")
        ids.add(item["id"])
    if bool(ids) != (result["status"] == "needs_input"):
        raise ValueError("Only needs_input results must contain questions")
    if result["error"] is not None and not isinstance(result["error"], str):
        raise ValueError("Child error must be text or null")
    if result["status"] == "failed" and not (result["error"] or "").strip():
        raise ValueError("Failed child must include an explicit error reason")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs-dir", required=True)
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--worker", required=True)
    args = parser.parse_args()
    AcquisitionJobs(args.jobs_dir, args.workspace).worker(args.worker)


if __name__ == "__main__":
    main()
