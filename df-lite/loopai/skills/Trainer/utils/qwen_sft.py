"""Qwen3 SFT contracts, also importable by the standalone training entry point."""
from __future__ import annotations

import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def is_qwen3(config: dict) -> bool:
    model = str(config.get("model_name_or_path") or "")
    try:
        metadata = json.loads((Path(model) / "config.json").read_text())
    except (OSError, ValueError):
        metadata = {}
    return metadata.get("model_type") == "qwen3" or "qwen3" in model.lower()


def _modules(value) -> list[str]:
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return list(value or [])


def ensure_qwen3_sft_config(config: dict, *, repair: bool = False) -> dict:
    """Expose head training in generated YAML; reject unsafe approved YAML."""
    if config.get("stage", "sft") != "sft" or not is_qwen3(config):
        return config
    method = config.get("finetuning_type", "lora")
    field = {"lora": "additional_target", "oft": "additional_target",
             "freeze": "freeze_extra_modules"}.get(method)
    if field:
        modules = _modules(config.get(field))
        if "lm_head" not in modules:
            if not repair:
                raise ValueError(
                    f"Qwen3 SFT requires {field} to include lm_head: "
                    "lora_target=all excludes the output head. Regenerate/review the YAML "
                    "with lm_head trainable so EOS and thinking tokens can separate."
                )
            config[field] = ",".join([*modules, "lm_head"])
    return config


def check_output_head(model, tokenizer) -> None:
    """Check the effective head after full/freeze/PEFT setup, before training."""
    head = model.get_output_embeddings()
    if head is None or not any(p.requires_grad for p in head.parameters()):
        raise ValueError("Qwen3 SFT lm_head is frozen; EOS/thinking output rows cannot learn.")
    eos = tokenizer.eos_token_id
    im_end = tokenizer.convert_tokens_to_ids("<|im_end|>")
    if im_end is None or im_end == tokenizer.unk_token_id:
        raise ValueError("Qwen3 tokenizer is missing the <|im_end|> stop token.")
    # Qwen3-Base commonly keeps <|endoftext|> as tokenizer.eos_token while
    # the chat template emits <|im_end|>. Keep both valid stops.
    configured = []
    for config in (model.config, model.generation_config):
        value = getattr(config, "eos_token_id", None)
        configured.extend(value if isinstance(value, list) else [value])
    stop_ids = list(dict.fromkeys(item for item in (*configured, eos, im_end) if item is not None))
    model.config.eos_token_id = stop_ids
    model.generation_config.eos_token_id = stop_ids
    logger.warning("Qwen3 SFT: lm_head trainable, chat stop IDs=%s", stop_ids)


def check_eos_labels(dataset, tokenizer, sample_limit: int = 128) -> dict:
    """Inspect processed labels, after templating, masking and truncation."""
    count = eos_rows = im_end_rows = think_rows = end_think_rows = 0
    eos = tokenizer.eos_token_id
    im_end = tokenizer.convert_tokens_to_ids("<|im_end|>")
    if im_end is None or im_end == tokenizer.unk_token_id:
        raise ValueError("Qwen3 tokenizer is missing the <|im_end|> stop token.")
    think = tokenizer.convert_tokens_to_ids("<think>")
    end_think = tokenizer.convert_tokens_to_ids("</think>")
    for example in dataset:
        labels = example["labels"]
        count += 1
        eos_rows += int(eos in labels)
        im_end_rows += int(im_end in labels)
        think_rows += int(think in labels)
        end_think_rows += int(end_think in labels)
        if count >= sample_limit:
            break
    result = dict(sampled_rows=count, eos_rows=eos_rows, im_end_rows=im_end_rows,
                  think_rows=think_rows, end_think_rows=end_think_rows)
    if not im_end_rows:
        raise ValueError(
            f"Qwen3 chat SFT has no supervised <|im_end|> in {count} processed rows. "
            "Check cutoff_len, response truncation, template and label masking."
        )
    logger.warning("Qwen3 SFT processed label audit: %s", result)
    if im_end_rows < count:
        logger.warning("%s/%s sampled rows lack supervised chat EOS; inspect truncation/masking.",
                       count - im_end_rows, count)
    return result


def install_qwen3_sft_checks() -> None:
    """Apply checks in this worker only; never edit the LLaMA-Factory install."""
    from llamafactory.train.sft import workflow

    original_model = workflow.load_model
    original_dataset = workflow.get_dataset

    def load_model(tokenizer, model_args, finetuning_args, is_trainable=False, *args, **kwargs):
        model = original_model(tokenizer, model_args, finetuning_args, is_trainable, *args, **kwargs)
        if is_trainable and getattr(model.config, "model_type", None) == "qwen3":
            check_output_head(model, tokenizer)
        return model

    def get_dataset(template, model_args, data_args, training_args, *args, **kwargs):
        result = original_dataset(template, model_args, data_args, training_args, *args, **kwargs)
        if training_args.do_train and is_qwen3({"model_name_or_path": model_args.model_name_or_path}):
            dataset = result.get("train_dataset")
            if dataset is None:
                raise ValueError("Qwen3 SFT has no processed training dataset.")
            check_eos_labels(dataset, kwargs["tokenizer"])
        return result

    workflow.load_model = load_model
    workflow.get_dataset = get_dataset
