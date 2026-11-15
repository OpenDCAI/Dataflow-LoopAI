from __future__ import annotations
import os, json, sqlite3
from pathlib import Path
from typing import Any
from loopai.schema.model_pool import StarterModelPool
from .errors import ObtainerCliError
from .worker_runtime import _workspace

def _first_non_empty(*values: Any) -> Any:
    for value in values:
        if value is not None and value != "":
            return value
    return None


def _starter_config_candidates() -> list[Path]:
    candidates: list[Path] = []
    explicit = os.getenv("STARTER_CONFIG") or os.getenv("STARTER_CONFIG_PATH")
    if explicit:
        candidates.append(Path(explicit))
    workspace = _workspace()
    candidates.extend([
        Path.cwd() / "starter.yaml",
        workspace / "starter.yaml",
        workspace / "examples" / "config" / "starter.yaml",
    ])
    deduped: list[Path] = []
    seen: set[str] = set()
    for path in candidates:
        key = str(path.expanduser().resolve()) if path.exists() else str(path)
        if key not in seen:
            seen.add(key)
            deduped.append(path)
    return deduped


def _load_yaml_config(path: Path) -> dict[str, Any]:
    try:
        try:
            from omegaconf import OmegaConf

            loaded = OmegaConf.to_container(OmegaConf.load(str(path)), resolve=True)
        except ImportError:
            import yaml

            loaded = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}
    return loaded if isinstance(loaded, dict) else {}


def _load_starter_system_from_db() -> dict[str, Any]:
    if not os.getenv("DB_PATH"):
        return {}
    db_path = Path(os.environ["DB_PATH"])
    if not db_path.exists():
        return {}
    try:
        con = sqlite3.connect(str(db_path))
        try:
            row = con.execute(
                "select config from starterconfig where name=?",
                ("starter",),
            ).fetchone()
        finally:
            con.close()
    except sqlite3.Error:
        return {}
    if not row or not row[0]:
        return {}
    try:
        payload = json.loads(row[0])
    except json.JSONDecodeError:
        return {}
    system = payload.get("system", {}) if isinstance(payload, dict) else {}
    return system if isinstance(system, dict) else {}


def _load_starter_system_from_yaml() -> dict[str, Any]:
    for path in _starter_config_candidates():
        if not path.exists():
            continue
        loaded = _load_yaml_config(path)
        system = loaded.get("system", {}) if isinstance(loaded, dict) else {}
        if isinstance(system, dict) and system:
            return system
    return {}


def _explicit_starter_config_set() -> bool:
    return bool(os.getenv("STARTER_CONFIG") or os.getenv("STARTER_CONFIG_PATH"))


def _starter_system_sources(*, model_pool: bool = False) -> list[tuple[str, dict[str, Any]]]:
    db_source = "starter_db:system.model" if model_pool else "starter_db:system"
    yaml_source = "starter_yaml:system.model" if model_pool else "starter_yaml:system"
    db_item = (db_source, _load_starter_system_from_db())
    yaml_item = (yaml_source, _load_starter_system_from_yaml())
    return [yaml_item] if _explicit_starter_config_set() else [db_item, yaml_item]


def _has_explicit_starter_pool(system: dict[str, Any]) -> bool:
    model_value = system.get("model")
    return (
        isinstance(model_value, list)
        or (isinstance(model_value, dict) and isinstance(model_value.get("pool") or model_value.get("models"), list))
    )


def _provider_from_starter_model_pool(model: str | None) -> tuple[dict, dict] | None:
    requested_model = str(model or "").strip() or None
    for source, system in _starter_system_sources(model_pool=True):
        if not _has_explicit_starter_pool(system):
            continue
        pool = StarterModelPool(system)
        codex_entry, _, _ = pool.resolve_role_entry("codex")
        if requested_model and (codex_entry is None or requested_model not in codex_entry.aliases()):
            # A stale Starter DB may coexist with an explicitly configured
            # YAML pool. Keep looking so an operator-selected model can bind
            # to the requested provider instead of failing on the first,
            # unrelated database entry.
            continue
        provider = pool.resolve_role_provider("codex", requested=requested_model)
        if provider is None:
            continue
        return provider.as_provider(), {
            **provider.meta(),
            "source": source,
            "requested_model": requested_model or pool.codex_model or system.get("codex_model") or provider.name,
        }
    return None


def _resolve_provider(root: Path, model: str | None) -> tuple[dict, dict]:
    pooled = _provider_from_starter_model_pool(model)
    if pooled is not None:
        return pooled

    if model:
        raise ObtainerCliError(
            "OBTAINERCLI_MODEL_NOT_FOUND",
            f"model {model!r} is not registered in Starter model pool",
            hint=(
                "Register it in system.model.pool and select the Codex default "
                "with system.codex_model/codex_model_name/codex_model_pool_name."
            ),
            exit_code=2,
        )
    else:
        raise ObtainerCliError(
            "OBTAINERCLI_MODEL_REQUIRED",
            "ObtainerCLI worker requires a Starter model pool provider",
            hint=(
                "Configure system.model.pool in Starter and set the Codex default "
                "with system.codex_model/codex_model_name/codex_model_pool_name."
            ),
            exit_code=2,
        )
