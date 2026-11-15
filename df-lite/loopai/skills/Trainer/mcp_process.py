"""Ownership and launch coordination for detached MCP training processes."""
from __future__ import annotations

import contextlib
import json
import os
import signal
from pathlib import Path

from loopai.skills.ObtainerCLI.acquisition_subagent import _lock, _ticks
from loopai.skills.ObtainerCLI.worker_runtime import _json_write


@contextlib.contextmanager
def training_launch(run_dir: str | Path | None = None):
    """Serialize process creation with cancellation of its owning MCP job."""
    owner = os.environ.get("TRAINER_MCP_JOB_DIR")
    if not owner:
        yield
        return
    directory = Path(owner).resolve()
    with _lock(directory / ".lock"):
        job = json.loads((directory / "job.json").read_text())
        if job["task_state"] not in {"queued", "running"}:
            raise RuntimeError("Trainer MCP job is no longer active; refusing to launch training")
        if run_dir:
            registry = directory / "training_runs.json"
            paths = json.loads(registry.read_text()) if registry.is_file() else {"state_paths": []}
            state_path = str(Path(run_dir).resolve() / "run_state.json")
            if state_path not in paths["state_paths"]:
                paths["state_paths"].append(state_path)
                _json_write(registry, paths)
        yield


def training_states(directory: Path) -> list[tuple[Path, dict]]:
    registry = directory / "training_runs.json"
    if not registry.is_file():
        return []
    result = []
    for item in json.loads(registry.read_text()).get("state_paths", []):
        path = Path(item)
        if path.is_file():
            state = json.loads(path.read_text())
            if state.get("mcp_job_dir") == str(directory.resolve()):
                result.append((path, state))
    return result


def record_training_process(pid: int) -> None:
    path = os.environ.get("LOOPAI_TRAINER_RUN_STATE")
    if not path or not os.environ.get("TRAINER_MCP_JOB_DIR"):
        return
    from loopai.skills.Trainer.utils.persistent_worker import update_run_state
    update_run_state(path, {"training_pid": pid,
                            "training_process_group_id": pid if os.name == "posix" else None,
                            "training_ticks": _ticks(pid)})


def stop_training(directory: Path) -> list[int]:
    """Stop only process groups with a matching recorded Linux start time."""
    import time

    stopped = []
    for path, state in training_states(directory):
        for prefix in ("training", "worker"):
            pgid = state.get(prefix + "_process_group_id")
            ticks = state.get(prefix + "_ticks")
            if not isinstance(pgid, int) or pgid <= 1 or pgid in stopped or not ticks:
                continue
            if _ticks(pgid) != ticks:
                continue
            try:
                if os.getpgid(pgid) != pgid:
                    continue
                os.killpg(pgid, signal.SIGTERM)
            except ProcessLookupError:
                continue
            stopped.append(pgid)
            deadline = time.monotonic() + 1
            while _ticks(pgid) == ticks and time.monotonic() < deadline:
                time.sleep(0.05)
            # The original leader may be a zombie while its children ignore
            # TERM. Do not signal a group now led by a reused PID.
            current = _ticks(pgid)
            if not current or current == ticks:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(pgid, signal.SIGKILL)
                # killpg schedules termination; wait for the owned leader to
                # exit before a terminal MCP reply releases its resources.
                deadline = time.monotonic() + 1
                while _ticks(pgid) == ticks and time.monotonic() < deadline:
                    time.sleep(0.01)
        if state.get("status") in {"queued", "running"}:
            from loopai.skills.Trainer.utils.persistent_worker import update_run_state, utc_now_iso
            update_run_state(path, {"status": "cancelled", "finished_at": utc_now_iso()})
    return stopped
