"""Discoverable, dependency-light built-in Judger evaluators."""
from __future__ import annotations

from copy import deepcopy

from .reasoning_benchmarks import BENCHMARKS, SAMPLING

LCB_DEFAULTS = {
    "total_context": 32768, "max_generation_tokens": 16384,
    "sampling": {"temperature": .6, "top_p": .95, "top_k": 20, "min_p": 0.,
                 "n": 1, "seed": 42, "repetition_penalty": 1.,
                 "presence_penalty": 0., "frequency_penalty": 0.},
    "generation_class": "lcb_runner.runner.vllm_runner.VLLMRunner",
    "generation_method": "run_batch", "enable_prefix_caching": False,
    "tensor_parallel_size": 1, "enforce_eager": True,
    "vllm_version": "0.10.2", "transformers_version": "4.57.1",
    "extraction_profile": "official_full_output_v2", "cot_code_execution": True,
    "selfrepair_rounds": 1,
}
LCB_COMMIT = "28fef95ea8c9f7a547c8329f2cd3d32b92c1fa24"
LCB_ROWS = {"codeexecution": 479, "testoutputprediction": 442,
            "codegeneration": 1055, "selfrepair": 1055}


def evaluators() -> list[dict]:
    entries = [{"id": "bird-text2sql-official-ex", "benchmark": "bird",
                "name": "BIRD official SQL execution accuracy",
                "entrypoint": "loopai.skills.Judger.bird_text2sql.evaluate",
                "backend": "external OpenAI-compatible endpoint + isolated SQLite",
                "required": ["data_path", "db_root", "url", "model", "output_dir"]}]
    for scenario, count in LCB_ROWS.items():
        entries.append({"id": "livecodebench-" + scenario + "-official-v2",
                        "benchmark": "livecodebench", "scenario": scenario,
                        "name": "LiveCodeBench " + scenario,
                        "entrypoint": "loopai.skills.Judger.livecodebench.evaluate",
                        "backend": "pinned official vLLM runner + isolated official scoring",
                        "required": ["scenario", "model", "data_path", "output_dir"],
                        "generation_requires": "explicit GPUs, or supplied predictions for scoring only",
                        "initial_predictions_required": scenario == "selfrepair",
                        "expected_rows": count, "source_commit": LCB_COMMIT,
                        "default_timeout_seconds": 86400,
                        "defaults": deepcopy(LCB_DEFAULTS)})
    for scenario, (name, count) in BENCHMARKS.items():
        entries.append({"id": f"reasoning-{scenario}-math32k-v1", "benchmark": scenario,
                        "scenario": scenario, "name": name,
                        "entrypoint": "loopai.skills.Judger.reasoning_benchmarks.evaluate",
                        "backend": "Qwen native thinking + benchmark-specific scoring",
                        "required": ["scenario", "model", "data_path", "output_dir", "gpus"],
                        "generation_requires": "two explicitly assigned free GPUs",
                        "expected_rows": count, "default_timeout_seconds": 172800,
                        "defaults": {"total_context": 32768, "max_generation_tokens": 16384,
                                     "thinking": True, "tensor_parallel_size": 2,
                                     "sampling": deepcopy(SAMPLING)}})
    return entries


def get_evaluator(evaluator_id: str) -> dict:
    for entry in evaluators():
        if entry["id"] == evaluator_id:
            return entry
    raise ValueError("Unknown Judger evaluator: " + evaluator_id)
