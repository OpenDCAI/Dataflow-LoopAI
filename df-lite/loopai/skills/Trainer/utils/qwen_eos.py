"""Qwen3 metadata normalization shared by LLaMA-Factory and Verl paths.

Lite deployments often use a local base model directory. The old Trainer
runtime imported this helper from an omitted module, making even status and
prepare commands fail before training began. Keep the operation idempotent and
local: it only normalizes JSON metadata already present beside the model.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _read(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def _write(path: Path, value: dict[str, Any]) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def normalize_qwen3_eos_metadata(model_path: str | Path) -> str:
    """Normalize known Qwen3 tokenizer/config metadata in place and return path."""
    root = Path(model_path).expanduser().resolve()
    if not root.is_dir():
        return str(root)
    config_path = root / "config.json"
    tokenizer_path = root / "tokenizer_config.json"
    config = _read(config_path)
    tokenizer = _read(tokenizer_path)
    model_type = str(config.get("model_type") or "").lower()
    if model_type != "qwen3" and "Qwen3" not in str(config.get("architectures") or ""):
        return str(root)
    # HF tokenizers normally store eos_token as text, not eos_token_id.
    # Resolve it before consulting the base config, which may still use
    # <|endoftext|> even though SFT emits <|im_end|>.
    eos_text = tokenizer.get("eos_token")
    if isinstance(eos_text, dict):
        eos_text = eos_text.get("content")
    eos = next((int(key) for key, value in tokenizer.get("added_tokens_decoder", {}).items()
                if value.get("content") == eos_text), None)
    if eos is None:
        eos = tokenizer.get("eos_token_id", config.get("eos_token_id"))
    if isinstance(eos, list):
        eos = eos[0] if eos else None
    if eos is not None:
        stop_ids = [eos]
        # Preserve other configured stop IDs instead of silently dropping them.
        previous = config.get("eos_token_id")
        if isinstance(previous, list):
            stop_ids.extend(item for item in previous if item not in stop_ids)
        config_eos = stop_ids if len(stop_ids) > 1 else eos
        config_changed = config.get("eos_token_id") != config_eos
        tokenizer_changed = tokenizer.get("eos_token_id") != eos
        config["eos_token_id"] = config_eos
        tokenizer["eos_token_id"] = eos
        if config_path.is_file() and config_changed:
            _write(config_path, config)
        if tokenizer_path.is_file() and tokenizer_changed:
            _write(tokenizer_path, tokenizer)
        generation_path = root / "generation_config.json"
        if generation_path.is_file():
            generation = _read(generation_path)
            if generation.get("eos_token_id") != config_eos:
                generation["eos_token_id"] = config_eos
                _write(generation_path, generation)
    return str(root)


def prepare_qwen3_model_snapshot(model_path: str | Path, output_dir: str | Path) -> str:
    """Leave input weights/metadata read-only; the SFT template sets chat EOS.

    Saved checkpoints are normalized after training. Mutating the shared base
    directory here cannot repair output rows and affects unrelated callers.
    """
    return str(model_path)


__all__ = ["normalize_qwen3_eos_metadata", "prepare_qwen3_model_snapshot"]
