"""Trainer's opt-in Text2SQL training cards and backend-specific preparation."""
from __future__ import annotations

import json
import math
from pathlib import Path
import re
import sys


_ROOT = Path(__file__).resolve().parent
_REASONING = "text2sql_reasoning_16epoch"
_COMPLETION = "text2sql_completion_3epoch"
_CARDS = {
    _REASONING: dict(
        title="Text2SQL 推理数据 · 16 epoch",
        data_profile="reasoning", data_profile_label="推理数据",
        backend="llamafactory", model_family="Qwen3-8B-Base",
        method="lora_all_plus_full_lm_head", epochs=16, learning_rate=2e-5,
        dropout=0.0, devices=2, micro_batch=2, accumulation=4, effective_batch=16,
        max_length=16384, template="qwen3", eos_token_id=151645,
        target="Qwen3 chat: native reasoning trace and SQL; supervise chat EOS",
        input_format="Alpaca JSON/JSONL (instruction, input, output)",
        recipe=_REASONING + ".yaml",
    ),
    _COMPLETION: dict(
        title="Text2SQL 非推理数据 · 3 epoch",
        data_profile="non_reasoning", data_profile_label="非推理数据",
        backend="pytorch_fsdp", model_family="Qwen3-8B-Base",
        method="full_parameter_sft", epochs=3, learning_rate=1e-5,
        dropout=0.0, devices=2, micro_batch=1, accumulation=6, effective_batch=12,
        max_length=32768, template="plain_completion", eos_token_id=151643,
        target="Plain SQL and native EOS; no prompt loss or thinking markers",
        input_format="JSONL (sample_id, prompt, response); plain SQL completion",
        recipe=_COMPLETION + ".json",
    ),
}


def get_training_preset(preset_id):
    if preset_id not in _CARDS:
        raise ValueError(f"Unknown Trainer preset {preset_id!r}; choose from {', '.join(_CARDS)}")
    card = dict(_CARDS[preset_id], id=preset_id)
    card["recipe_path"] = str(_ROOT / "templates" / card["recipe"])
    return card


def list_training_presets():
    return [get_training_preset(key) for key in _CARDS]


def prepare_training_preset(preset_id, *, dataset_path, model_path, run_dir,
                            devices="0,1", python_executable=None):
    """Resolve one card without starting training or claiming devices.

    LLaMA-Factory cards return a Trainer state fragment for prepare/run_prepared.
    The FSDP card writes the verified tokenized dataset and exact worker command.
    """
    card = get_training_preset(preset_id)
    ids = devices.split(",")
    if len(ids) != card["devices"] or len(set(ids)) != len(ids) or not all(i.isdecimal() for i in ids):
        raise ValueError("This card requires exactly two distinct GPU indices")
    dataset = Path(dataset_path).expanduser().resolve(strict=True)
    if card["backend"] == "llamafactory":
        return {"card": card, "state": {"trainer": {
            "train_framework": "llamafactory", "train_stage": "sft",
            "train_input_dataset_path": str(dataset),
            "train_input_model_name": str(model_path),
            "train_input_config_template_path": card["recipe_path"],
            "CUDA_VISIBLE_DEVICES": devices,
        }}}

    import pyarrow as pa
    import pyarrow.parquet as pq
    from transformers import AutoConfig, AutoTokenizer
    from .completion_sft.artifacts import sha256, write_json

    run = Path(run_dir).expanduser().resolve()
    config_path = run / "train_config.json"
    if config_path.exists() or (run / "training").exists():
        raise FileExistsError(f"Existing Trainer configuration or checkpoints: {run}")
    model = Path(model_path).expanduser().resolve(strict=True)
    cfg = json.loads(Path(card["recipe_path"]).read_text(encoding="utf-8"))
    config = AutoConfig.from_pretrained(model, local_files_only=True)
    tokenizer = AutoTokenizer.from_pretrained(model, local_files_only=True)
    eos = cfg["eos_token_id"]
    if (config.model_type != "qwen3" or tokenizer.eos_token_id != eos or
            config.attention_dropout != cfg["attention_dropout"]):
        raise ValueError("The base model must match the Qwen3 native EOS and dropout contract")
    forbidden = {eos, 151644, 151645, 151667, 151668}
    rows, sample_ids = [], set()
    data_sha = sha256(dataset)
    with dataset.open(encoding="utf-8") as source:
        for i, line in enumerate(source):
            row = json.loads(line)
            key, prompt, response = row["sample_id"], row["prompt"], row["response"]
            if not isinstance(key, str) or not key or key in sample_ids:
                raise ValueError(f"Duplicate or invalid sample ID at line {i + 1}")
            if not prompt.strip() or not response.strip() or re.search(r"<\s*/?think\b", response, re.I):
                raise ValueError(f"Expected a plain prompt and SQL-only target: {key}")
            pids = tokenizer.encode(prompt, add_special_tokens=False)
            aids = tokenizer.encode(response, add_special_tokens=False)
            if (not pids or not aids or forbidden.intersection(pids + aids)
                    or tokenizer.decode(pids) != prompt or tokenizer.decode(aids) != response):
                raise ValueError(f"Special tokens or lossy tokenization: {key}")
            ids = pids + aids + [eos]
            if len(ids) > cfg["max_length"]:
                raise ValueError(f"Sequence exceeds {cfg['max_length']} tokens: {key}")
            rows.append(dict(row_index=i, sample_id=key, input_ids=ids,
                             prompt_length=len(pids), is_padding=False))
            sample_ids.add(key)
    if len(rows) < cfg["effective_batch_size"]:
        raise ValueError("The dataset needs at least one full optimizer batch")
    if sha256(dataset) != data_sha:
        raise ValueError("Training source changed during tokenization")
    real_rows = len(rows)
    lengths = sorted(len(r["input_ids"]) for r in rows)
    targets = [len(r["input_ids"]) - r["prompt_length"] for r in rows]
    # One zero-loss row for an odd data size; no repetition of real supervision.
    if real_rows % cfg["world_size"]:
        smallest = min(rows, key=lambda r: len(r["input_ids"]))
        rows.append(dict(smallest, row_index=len(rows), is_padding=True))
    step_count = math.ceil(len(rows) / cfg["effective_batch_size"])
    token_file = run / "data/train_tokens.parquet"
    token_file.parent.mkdir(parents=True, exist_ok=True)
    temp = token_file.with_suffix(".tmp")
    pq.write_table(pa.Table.from_pylist(rows), temp)
    temp.replace(token_file)
    cfg.update(preset_id=preset_id, model=str(model), train_file=str(token_file),
               train_sha256=sha256(token_file), expected_rows=len(rows),
               padding_rows=len(rows) - real_rows, devices=devices,
               output_dir=str(run / "training"))
    write_json(config_path, cfg)
    manifest = dict(real_rows=real_rows, padding_rows=cfg["padding_rows"],
                    steps_per_epoch=step_count, expected_total_steps=step_count * cfg["epochs"],
                    source=str(dataset), source_sha256=data_sha,
                    tokens_sha256=cfg["train_sha256"], eos_token_id=eos,
                    truncated=0, all_real_rows_supervise_native_eos=True,
                    no_chat_or_think_tokens=True, token_roundtrip_verified=True,
                    sequence_lengths=dict(min=lengths[0], max=lengths[-1],
                                          mean=sum(lengths)/real_rows,
                                          p95=lengths[math.ceil(.95*real_rows)-1]),
                    supervised_lengths=dict(min=min(targets), max=max(targets),
                                            mean=sum(targets)/real_rows))
    write_json(run / "data/tokenization_manifest.json", manifest)
    command = [str(python_executable or sys.executable), "-u", "-m", "torch.distributed.run",
               "--standalone", "--nnodes=1", "--nproc_per_node=2",
               str(_ROOT / "completion_sft/train.py"), "--config", str(config_path)]
    return dict(card=card, manifest=manifest, config_path=str(config_path),
                config_sha256=sha256(config_path), command=command,
                environment={"CUDA_DEVICE_ORDER": "PCI_BUS_ID", "CUDA_VISIBLE_DEVICES": devices})
