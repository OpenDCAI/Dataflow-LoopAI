"""Run the five supplemental reasoning benchmarks with the existing math generation profile."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys
import time

from .reasoning_runtime import math_runner, math_scoring
from .reasoning_runtime.common import read, rows, sha, write


BENCHMARKS = {
    "olympiadbench": ("OlympiadBench", 674),
    "minerva": ("Minerva Math", 272),
    "mmlu-pro": ("MMLU-Pro", 12032),
    "supergpqa": ("SuperGPQA", 26529),
    "bbeh": ("BBEH", 4520),
}
MATH = {"olympiadbench", "minerva"}
SAMPLING = {
    "temperature": .6, "top_p": .95, "top_k": 20, "min_p": 0.,
    "n": 1, "seed": 42, "repetition_penalty": 1.,
    "presence_penalty": 0., "frequency_penalty": 0.,
}
MATH_PROMPT = (
    "Solve the mathematical problem. Reason carefully in your native thinking channel. "
    "Give the complete final answer in a single \\boxed{...}."
)
CHOICE_PROMPT = (
    "Answer the multiple-choice question. Reason carefully in your native thinking channel. "
    "Give the final answer as a single \\boxed{...} containing only the correct option letter."
)
BBEH_PROMPT = (
    "Follow the question's instructions. Reason carefully in your native thinking channel. "
    "On your final line write The final answer is: followed by your answer in the format requested."
)
MC_FINAL = re.compile(r"(?im)^\s*(?:the\s+)?(?:final\s+)?answer\s+is\s*:?\s*\(?([A-Z])\)?[.\s]*$")
SCIENTIFIC = re.compile(r"([+-]?(?:\d+(?:\.\d*)?|\.\d+))[eE]([+-]?\d+)")


def scoring_files(scenario):
    paths = [Path(__file__), Path(math_scoring.__file__)]
    if scenario == "bbeh":
        paths.append(Path(math_scoring.__file__).with_name("bbeh_official.py"))
    return {path.name: sha(path) for path in paths}


def scientific_latex(answer):
    match = SCIENTIFIC.fullmatch(answer.strip()) if answer else None
    if match:
        coefficient, exponent = match.groups()
        return rf"{coefficient}\times 10^{{{int(exponent)}}}"
    return answer


def score(item):
    row, generation = item
    if row["id"] != generation["id"]:
        raise ValueError("Generation belongs to a different question")
    if row["benchmark"] == "minerva":
        reference = scientific_latex(row["gold_answer"])
        answer = math_scoring.final_answer(generation["raw_prediction"])
        matched = math_scoring.equivalent(reference, scientific_latex(answer), "minerva")
        return {**row, **generation, "predicted_answer": answer, "answer_equivalent": matched,
                "reference_for_scoring": reference,
                "correct": matched and generation["finish_reason"] == "stop"}
    if row["benchmark"] in MATH:
        return math_scoring.score(item)
    raw = generation["raw_prediction"]
    final = raw.rsplit("</think>", 1)[-1] if "</think>" in raw else "" if "<think>" in raw else raw
    if row["benchmark"] == "bbeh":
        with redirect_stdout(StringIO()):
            from .reasoning_runtime import bbeh_official
        answer = bbeh_official.preprocess_sample(final)
        matched = bool(final.strip()) and bbeh_official.evaluate_correctness(final, row["gold_answer"])
    else:
        answer = math_scoring.final_answer(final)
        if answer is None:
            explicit = list(MC_FINAL.finditer(final))
            answer = explicit[-1][1] if explicit else final.strip()
        answer = answer.strip().upper()
        matched = answer == row["gold_answer"]
    return {**row, **generation, "predicted_answer": answer, "answer_equivalent": matched,
            "correct": matched and generation["finish_reason"] == "stop"}


def plan_for(scenario, model, checkpoint, data_path, manifest, *, validate_data=True):
    expected = BENCHMARKS[scenario][1]
    entry = read(manifest)[scenario]
    if entry["rows"] != expected or sha(data_path) != entry["sha256"]:
        raise ValueError(f"{scenario} dataset does not match its frozen manifest")
    if validate_data:
        data = rows(data_path)
        ids = {row["id"] for row in data}
        if len(data) != expected or len(ids) != expected:
            raise ValueError(f"{scenario} expected {expected} unique rows")
        if any(row["benchmark"] != scenario or row["request_seed"] != 42
               or row["sample_index"] != 0 for row in data):
            raise ValueError(f"{scenario} contains a different benchmark or sampling plan")
    if scenario in MATH:
        system = MATH_PROMPT
    elif scenario == "bbeh":
        system = BBEH_PROMPT
    else:
        system = CHOICE_PROMPT
    return dict(scenario=scenario, model=str(Path(model).resolve()), checkpoint=checkpoint,
                data_path=str(Path(data_path).resolve()), data_sha256=entry["sha256"],
                source=entry, system_prompt=system, sampling=SAMPLING, thinking=True,
                total_context=32768, max_generation_tokens=16384, scoring_files=scoring_files(scenario))


def summarize(scenario, output, plan):
    receipt = read(output / "runtime/final_report.json")
    engine = read(output / "runtime/engine_validation.json")
    expected = BENCHMARKS[scenario][1]
    if receipt.get("status") != "complete" or receipt.get("rows") != expected:
        raise RuntimeError(f"Incomplete runtime receipt for {scenario}")
    if engine.get("status") != "passed" or engine.get("model") != plan["model"]:
        raise RuntimeError(f"Missing model validation for {scenario}")
    generation = output / "runtime/generation.jsonl"
    predictions = output / "runtime/predictions.jsonl"
    if sha(generation) != receipt["generation_sha256"] or sha(predictions) != receipt["predictions_sha256"]:
        raise RuntimeError(f"Digest mismatch for {scenario}")
    groups = defaultdict(Counter)
    endings = Counter()
    correct = 0
    seen = set()
    data_ids = {row["id"] for row in rows(plan["data_path"])}
    with predictions.open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            if row["id"] in seen or row["id"] not in data_ids:
                raise ValueError(f"Unexpected prediction ID {row['id']}")
            seen.add(row["id"])
            endings[row["finish_reason"]] += 1
            correct += row["correct"]
            group = groups[row["group"] or scenario]
            group["rows"] += 1
            group["correct"] += row["correct"]
    if seen != data_ids:
        raise RuntimeError(f"Missing predictions for {scenario}")
    by_group = {name: dict(rows=count["rows"], correct=count["correct"],
                           accuracy=count["correct"] / count["rows"])
                for name, count in sorted(groups.items())}
    harmonic = None
    if scenario == "bbeh":
        if len(by_group) != 23:
            raise RuntimeError("BBEH must cover all 23 tasks")
        harmonic = statistics.harmonic_mean(item["accuracy"] for item in by_group.values())
    return {**receipt, "evaluator_id": f"reasoning-{scenario}-math32k-v1", "benchmark": scenario,
            "source": plan["source"], "engine": engine, "system_prompt": plan["system_prompt"],
            "scoring_files": plan["scoring_files"], "correct": correct, "accuracy": correct / expected,
            "harmonic_accuracy": harmonic, "by_group": by_group, "finish_reasons": dict(endings),
            "generation": str(generation), "predictions": str(predictions)}


def evaluate(*, scenario, model, data_path, output_dir, gpus, manifest=None, checkpoint=None):
    import fcntl

    gpus = [str(gpu) for gpu in gpus]
    if len(gpus) != 2 or len(set(gpus)) != 2 or not all(gpu.isdecimal() for gpu in gpus):
        raise ValueError("Assign two distinct GPU indices")
    if not Path(model, "model.safetensors.index.json").is_file():
        raise ValueError("Supply a local merged checkpoint with a safetensors index")
    os.environ.update(CUDA_VISIBLE_DEVICES=",".join(gpus), CUDA_DEVICE_ORDER="PCI_BUS_ID",
                      HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    output = Path(output_dir).resolve()
    runtime = output / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    plan = plan_for(scenario, model, checkpoint, data_path, manifest or Path(data_path).with_name("manifest.json"))
    with ExitStack() as locks:
        lock = locks.enter_context((runtime / "worker.lock").open("a"))
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        old_plan = read(runtime / "eval_plan.json")
        if old_plan and old_plan != plan:
            raise ValueError("Checkpoint, benchmark, or scoring configuration changed")
        if not old_plan:
            write(runtime / "eval_plan.json", plan)
        if not read(runtime / "generation_complete.json"):
            gpu_lines = subprocess.check_output(
                ["nvidia-smi", "--query-gpu=index,uuid", "--format=csv,noheader"], text=True).splitlines()
            gpu_uuids = dict(tuple(field.strip() for field in line.split(",")) for line in gpu_lines)
            claim_root = Path(__file__).resolve().parents[3] / ".runtime/gpu_claims"
            claim_root.mkdir(parents=True, exist_ok=True)
            claimed = {gpu_uuids[gpu] for gpu in gpus}
            for uuid in sorted(claimed):
                claim = locks.enter_context((claim_root / f"gpu-{uuid}.lock").open("a"))
                fcntl.flock(claim, fcntl.LOCK_EX | fcntl.LOCK_NB)
            used = subprocess.check_output(
                ["nvidia-smi", "--query-compute-apps=gpu_uuid", "--format=csv,noheader"], text=True)
            if claimed.intersection(used.splitlines()):
                raise RuntimeError("An assigned GPU already has a CUDA process")
        try:
            math_runner.main(runtime, score=score)
            report = summarize(scenario, output, plan)
            report_name = "parallel_report.json" if os.environ.get("JUDGER_PARALLEL_WORKER") == "1" else "final_report.json"
            write(output / report_name, report)
        except BaseException as error:
            write(runtime / "failure.json", dict(error=repr(error), time=time.time()))
            raise
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=BENCHMARKS)
    parser.add_argument("--model", required=True)
    parser.add_argument("--checkpoint")
    parser.add_argument("--data-path", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--gpus", type=int, nargs=2, required=True)
    config = vars(parser.parse_args())
    allocation = config["output_dir"].parent / f"{config['scenario']}-parallel.json"
    if os.environ.get("JUDGER_PARALLEL_WORKER") != "1":
        while read(allocation).get("status") == "running":
            time.sleep(15)
        if read(allocation).get("status") == "restore_failed":
            raise RuntimeError(f"Parallel worker could not restore its GPU allocation: {allocation}")
    report = evaluate(**config)
    print(json.dumps(report), file=sys.stdout)


if __name__ == "__main__":
    main()
