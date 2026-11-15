"""Small runtime primitives shared by the lite Obtainer workers.

The full Obtainer worker used to provide these helpers from a larger runtime
package.  The lite branch still needs the durable file and provider contract,
but does not need the retired worker graph.  Keep this module deliberately
small and fail closed when a provider is not configured.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any


def _install_skill(workspace: Path, home: Path, name: str) -> Path:
    """Install a complete role skill, including its relative resources.

    Keep the workspace as the source of truth: a missing skill must fail the
    attempt rather than silently reuse a stale copy from a previous attempt.
    """
    source = workspace / "skills" / name
    if not (source / "SKILL.md").is_file():
        raise ValueError(f"{name} skill not found: {source / 'SKILL.md'}")
    target = home / "skills" / name
    shutil.copytree(source, target, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    # Skill links such as ../../docs/ACQUISITION_MCP.md resolve from
    # <home>/skills/<role>; retain that layout without copying the repository.
    docs = home / "docs"
    if (workspace / "docs").is_dir() and not docs.exists():
        docs.symlink_to((workspace / "docs").resolve(), target_is_directory=True)
    return target / "SKILL.md"


def _workspace() -> Path:
    """Return the repository root containing the ``loopai`` package."""
    explicit = os.environ.get("LOOPAI_WORKSPACE", "").strip()
    if explicit:
        root = Path(explicit).expanduser().resolve()
        if (root / "loopai").is_dir() and (root / "skills" / "loopai-loop" / "SKILL.md").is_file():
            return root
        raise RuntimeError(f"LOOPAI_WORKSPACE is not a LoopAI repository: {root}")
    for parent in Path(__file__).resolve().parents:
        if (parent / "loopai").is_dir() and (parent / "skills" / "loopai-loop" / "SKILL.md").is_file():
            return parent
    raise RuntimeError("could not locate the LoopAI workspace")


def _json_read(path: str | Path) -> dict[str, Any]:
    """Read a JSON object, treating an absent/empty file as an empty state."""
    target = Path(path)
    try:
        value = json.loads(target.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def _json_write(path: str | Path, value: dict[str, Any]) -> None:
    """Atomically persist a JSON object so status readers never see partial state."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{target.name}.", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def _resolve_provider(root: str | Path, model: str | None = None) -> tuple[dict, dict]:
    """Resolve the configured Codex provider through the Starter model pool.

    Importing lazily avoids loading Codex dependencies for status-only commands.
    The delegated resolver already rejects unregistered model names and missing
    pool configuration; no local or Starter fallback is introduced here.
    """
    # A loop controller may pass one task-scoped Codex provider to its
    # acquisition subprocess.  Honor that explicit tuple before consulting a
    # Starter model pool; never substitute a local/default provider.
    explicit_url = os.environ.get("LOOPAI_CODEX_API_URL", "").strip()
    explicit_model = os.environ.get("LOOPAI_CODEX_MODEL", "").strip()
    explicit_key = os.environ.get("LOOPAI_CODEX_API_KEY", "").strip()
    if explicit_url or explicit_model or explicit_key:
        missing = [name for name, value in (("LOOPAI_CODEX_API_URL", explicit_url),
                                             ("LOOPAI_CODEX_MODEL", explicit_model),
                                             ("LOOPAI_CODEX_API_KEY", explicit_key)) if not value]
        if missing:
            raise RuntimeError(
                "explicit acquisition Codex provider is incomplete; missing "
                + ", ".join(missing)
            )
        provider = {
            "api_key": explicit_key,
            "base_url": explicit_url.rstrip("/"),
            "model": explicit_model,
            "wire_api": "responses",
            "provider_name": "loop_task_provider",
            "model_provider": "explicit_task_provider",
            "supports_websockets": False,
            "use_project_config": False,
        }
        meta = {
            "source": "loop_task_provider",
            "requested_model": str(model or ""),
            "resolved_model": explicit_model,
            "model_source": "loop_task_provider",
            "provider_name": "loop_task_provider",
            "base_url": explicit_url.rstrip("/"),
        }
        return provider, meta

    from .provider import _resolve_provider as resolve

    return resolve(Path(root), model)


__all__ = ["_install_skill", "_json_read", "_json_write", "_resolve_provider", "_workspace"]
