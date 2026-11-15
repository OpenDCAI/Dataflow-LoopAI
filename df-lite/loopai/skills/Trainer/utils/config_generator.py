"""Materialize the training YAML chosen by the Codex Trainer worker."""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any
import yaml
from loopai.common.tracking import force_local_training_metrics

class ConfigGenerator:
    def generate_config(self, task_description, dataset_path, model_name=None,
                        output_dir="./output", template_path=None):
        path = Path(template_path) if template_path else Path(__file__).resolve().parent.parent / "templates" / "sft.yaml"
        config = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(config, dict):
            raise ValueError("Training template must be a YAML mapping")
        if not str(model_name or "").strip():
            raise ValueError("train_input_model_name is required")
        config.update(model_name_or_path=model_name, dataset=Path(dataset_path).stem,
                      output_dir=str(Path(output_dir).expanduser().resolve()))
        return force_local_training_metrics(config)

    def save_config_as_yaml(self, config, output_path):
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8")
        return True

def generate_config_explanation(config: dict[str, Any], task_description: str) -> str:
    return task_description + "\n\n" + yaml.safe_dump(config, allow_unicode=True, sort_keys=False)
