"""Pinned local-checkpoint LiveCodeBench evaluation for the Judger worker.

Data is supplied locally. Generation always uses the validated official batch
runner with prefix caching disabled; model-generated Python is scored in the
existing confined worker. Importing this module never loads vLLM or claims GPUs.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time

from .catalog import LCB_COMMIT, LCB_DEFAULTS, LCB_ROWS

ASSETS = Path(__file__).with_name("lcb_runtime")
PROJECT = Path(__file__).resolve().parents[3]
_LEASES = {}


@contextlib.contextmanager
def gpu_lease(gpu: int, *, on_generation_exit=None):
    """Retain a cooperative GPU claim across sequential evaluations in this process.

    The optional callback can restore a caller's memory reservation after the
    generation subprocess exits. It never runs inside the model/scoring worker.
    """
    if gpu in _LEASES:
        raise RuntimeError("GPU lease is already held by this process")
    with _gpu_claims([gpu]):
        _LEASES[gpu] = (os.getpid(), on_generation_exit)
        try:
            yield
        finally:
            _LEASES.pop(gpu, None)


def _sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def _write(path: Path, value: dict) -> None:
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        Path(temporary).replace(path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def _records(path: Path) -> list[dict]:
    if path.suffix == ".parquet":
        import pyarrow.parquet as parquet
        return parquet.read_table(path).to_pylist()
    text = path.read_text(encoding="utf-8")
    values = json.loads(text) if text.lstrip().startswith("[") else [json.loads(line) for line in text.splitlines() if line.strip()]
    if not isinstance(values, list) or not all(isinstance(row, dict) for row in values):
        raise ValueError("Benchmark and prediction inputs must be arrays of JSON objects")
    return values


def _lines(path: Path, records: list[dict]) -> None:
    with path.open("w", encoding="utf-8") as stream:
        for record in records:
            stream.write(json.dumps(record, ensure_ascii=False, default=lambda v: v.isoformat()) + "\n")


def _stage(runtime: Path) -> dict:
    manifest = _read(ASSETS / "bundle_manifest.json")
    for name, expected in manifest["files"].items():
        if _sha(ASSETS / name) != expected:
            raise ValueError("Judger LCB asset hash mismatch: " + name)
    if runtime.exists():
        for name in manifest["scripts"]:
            if not (runtime / name).is_file() or _sha(runtime / name) != manifest["files"][name]:
                raise ValueError("Existing runtime differs from the pinned Judger evaluator: " + name)
        for name, expected in manifest.get("payload_files", {}).items():
            if not (runtime / name).is_file() or _sha(runtime / name) != expected:
                raise ValueError("Existing official evaluator payload changed: " + name)
        return manifest
    runtime.mkdir()
    for name in manifest["scripts"]:
        shutil.copy2(ASSETS / name, runtime / name)
    with tarfile.open(ASSETS / "official_sources.tar.gz", "r:gz") as archive:
        for entry in archive.getmembers():
            target = (runtime / entry.name).resolve()
            if not target.is_relative_to(runtime.resolve()) or not (entry.isfile() or entry.isdir()):
                raise ValueError("Unsafe evaluator archive member: " + entry.name)
        archive.extractall(runtime, filter="data")
    (runtime / "data").mkdir(exist_ok=True)
    _write(runtime / "runtime_paths.json", {"project_root": str(PROJECT)})
    _write(runtime / "official_extraction_revision.json", {"status": "complete", "version": "official_full_output_v2"})
    return manifest


@contextlib.contextmanager
def _gpu_claims(gpus: list[int]):
    if not gpus:
        yield
        return
    if len(gpus) != 1 or gpus[0] < 0:
        raise ValueError("This validated preset uses one GPU per model; parallelize independent Judger jobs")
    if _LEASES.get(gpus[0], (None,))[0] == os.getpid():
        yield
        return
    import fcntl
    values = subprocess.check_output(["nvidia-smi", "--query-gpu=index,uuid,memory.used", "--format=csv,noheader,nounits"], text=True)
    devices = {int(parts[0]): (parts[1].strip(), int(parts[2])) for parts in (line.split(",") for line in values.splitlines())}
    if gpus[0] not in devices:
        raise ValueError("Requested GPU is not present")
    device, used = devices[gpus[0]]
    if used >= 1024:
        raise RuntimeError("Requested GPU is occupied; Judger will not stop its owner")
    claims = PROJECT / ".runtime/gpu_claims"
    claims.mkdir(parents=True, exist_ok=True)
    with (claims / ("gpu-" + device + ".lock")).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        # Recheck after the lock so another cooperative owner cannot race us.
        used_now = int(subprocess.check_output(["nvidia-smi", f"--id={gpus[0]}", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], text=True).strip())
        if used_now >= 1024:
            raise RuntimeError("Requested GPU became occupied before acquisition")
        yield


def _job(runtime: Path, script: str, arguments: list[str], python: str, gpus: list[int] | None = None) -> None:
    env = dict(os.environ, LOOPAI_JUDGER_PROJECT_ROOT=str(PROJECT), CUDA_VISIBLE_DEVICES=",".join(map(str, gpus or [])),
               CUDA_DEVICE_ORDER="PCI_BUS_ID", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
               TOKENIZERS_PARALLELISM="false", VLLM_USE_V1="1", VLLM_WORKER_MULTIPROC_METHOD="spawn",
               OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK="True",
               PYTHONPATH=str(runtime) + os.pathsep + str(PROJECT) + os.pathsep + os.environ.get("PYTHONPATH", ""))
    log = runtime / (script.replace(".py", "") + ("_" + arguments[0] if arguments else "") + ".log")
    with log.open("ab") as stream:
        result = subprocess.run([python, "-u", str(runtime / script), *arguments], cwd=runtime, env=env,
                                stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT)
    if script == "run_generate.py" and gpus:
        owner, callback = _LEASES.get(gpus[0], (None, None))
        if owner == os.getpid() and callback:
            callback()
    if result.returncode:
        raise RuntimeError(f"LCB {script} failed (exit {result.returncode}); see {log}")


def _provided(runtime: Path, name: str, source: Path, *, repair: bool = False) -> None:
    plan = _read(runtime / name / "eval_plan.json")
    problems = _records(Path(plan["data_path"]))
    ids = {row["id"] for row in problems}
    folder = runtime / name
    carried = _records(folder / "generation.jsonl") if repair and (folder / "generation.jsonl").exists() else []
    pending = ids - {row["id"] for row in carried}
    mapped = []
    seen = set()
    for row in _records(source):
        benchmark = row.get("benchmark")
        if benchmark and benchmark not in {p["benchmark"] for p in problems}:
            continue
        ident = str(row.get("id", ""))
        if ident not in ids and "codeexecution:" + ident in ids:
            ident = "codeexecution:" + ident
        if ident not in ids:
            raise ValueError("Prediction has no matching benchmark ID: " + ident)
        if ident in seen:
            raise ValueError("Duplicate prediction ID: " + ident)
        seen.add(ident)
        if ident not in pending:
            continue
        if not isinstance(row.get("raw_prediction"), str):
            raise ValueError("Prediction raw_prediction must be a string: " + ident)
        if row.get("error") or row.get("finish_reason") in {"error", "failed"}:
            raise RuntimeError("An inference failure cannot be scored as a model answer: " + ident)
        mapped.append(dict(row, id=ident, benchmark=next(p["benchmark"] for p in problems if p["id"] == ident),
                           finish_reason=row.get("finish_reason", "provided"), completion_tokens=row.get("completion_tokens", 0),
                           thinking_prefill=row.get("thinking_prefill", "<think>\n" if plan["native_thinking"] else "")))
    found = [row["id"] for row in mapped]
    if len(found) != len(set(found)) or set(found) != pending:
        raise ValueError(f"Predictions must cover each pending ID exactly once: expected {len(pending)}, got {len(found)}")
    _lines(folder / "generation.jsonl", carried + mapped)
    _write(folder / "generation_complete.json", {"status": "complete", "rows": len(ids), "generation_sha256": _sha(folder / "generation.jsonl"), "provided_predictions": True})


def evaluate(*, scenario: str, model: str | Path, data_path: str | Path, output_dir: str | Path,
             gpus: list[int] | None = None, predictions: str | Path | None = None,
             initial_predictions: str | Path | None = None, native_thinking: bool = True,
             diagnostic_limit: int | None = None, python_executable: str | Path | None = None) -> dict:
    """Run a resumable registered LCB evaluation; existing-output scoring uses no GPU."""
    if scenario not in LCB_ROWS:
        raise ValueError("Unknown LiveCodeBench scenario: " + scenario)
    data_path = Path(data_path).expanduser().resolve()
    model = str(Path(model).expanduser().resolve())
    output = Path(output_dir).expanduser().resolve()
    predictions = Path(predictions).expanduser().resolve() if predictions else None
    initial_predictions = Path(initial_predictions).expanduser().resolve() if initial_predictions else None
    if (scenario == "selfrepair") != bool(initial_predictions):
        raise ValueError("initial_predictions is required only for selfrepair")
    if diagnostic_limit is not None and diagnostic_limit < 1:
        raise ValueError("diagnostic_limit must be positive")
    source = _records(data_path)
    # Legacy prepared exports retain the exact official row under reference.
    source = [row.get("reference", row) for row in source]
    if diagnostic_limit is None and len(source) != LCB_ROWS[scenario]:
        raise ValueError(f"Expected {LCB_ROWS[scenario]} official rows; use diagnostic_limit explicitly for a diagnostic subset")
    if diagnostic_limit is not None:
        source = source[:diagnostic_limit]
    if not source:
        raise ValueError("Benchmark is empty")
    needs_generation = predictions is None
    if needs_generation and not gpus:
        raise ValueError("Generation requires an explicitly assigned free GPU; scoring supplied predictions uses no GPU")
    if not (Path(model) / "config.json").is_file():
        raise ValueError("model must be an existing local merged checkpoint or base model")
    contract = dict(scenario=scenario, model=model, native_thinking=bool(native_thinking), profile=LCB_DEFAULTS,
                    data_path=str(data_path), data_sha256=_sha(data_path), rows=len(source), diagnostic_limit=diagnostic_limit,
                    predictions=str(predictions) if predictions else None, predictions_sha256=_sha(predictions) if predictions else None,
                    initial_predictions=str(initial_predictions) if initial_predictions else None,
                    initial_predictions_sha256=_sha(initial_predictions) if initial_predictions else None)
    if output.exists() and any(output.iterdir()) and not (output / "eval_contract.json").is_file():
        raise ValueError("Output directory is nonempty and does not belong to this evaluator")
    output.mkdir(parents=True, exist_ok=True)
    import fcntl
    with (output / ".evaluation.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        saved = _read(output / "eval_contract.json")
        if saved and saved != contract:
            raise ValueError("Resume contract changed; use a different output directory")
        _write(output / "eval_contract.json", contract)
        runtime = output / "_lcb"
        manifest = _stage(runtime)
        if _read(output / "final_report.json").get("status") == "complete":
            return _read(output / "final_report.json")
        _write(runtime / "contract.json", contract)
        _lines(runtime / "data/source.jsonl", source)
        python = str(python_executable or sys.executable)
        try:
            if not (runtime / "preparation.json").exists():
                _job(runtime, "prepare.py", [], python)
            phase = "predictions" if scenario in {"codeexecution", "testoutputprediction"} else "codegeneration"
            first = "model_" + phase
            with _gpu_claims(list(gpus or []) if needs_generation else []):
                provided = initial_predictions if scenario == "selfrepair" else predictions
                if not (runtime / first / "generation_complete.json").exists():
                    if provided:
                        _provided(runtime, first, provided)
                    else:
                        _job(runtime, "run_generate.py", [first], python, gpus)
                scorer = "score_predictions.py" if phase == "predictions" else "code_scoring.py"
                if not (runtime / first / "final_report.json").exists():
                    _job(runtime, scorer, [first], python)
                result_name = first
                if scenario == "selfrepair":
                    if not (runtime / "model/repair_preparation.json").exists():
                        _job(runtime, "prepare_repair.py", ["model"], python)
                    result_name = "model_selfrepair"
                    if not (runtime / result_name / "generation_complete.json").exists():
                        if predictions:
                            _provided(runtime, result_name, predictions, repair=True)
                        else:
                            _job(runtime, "run_generate.py", [result_name], python, gpus)
                    if not (runtime / result_name / "final_report.json").exists():
                        _job(runtime, "code_scoring.py", [result_name], python)
            folder = runtime / result_name
            report = _read(folder / "final_report.json")
            metric = report["benchmarks"][scenario if phase == "predictions" else "livecodebench"]
            results = _records(folder / "scores.jsonl")
            generated = _records(folder / "generation.jsonl")
            expected = set(_read(runtime / folder.name / "eval_plan.json")["problem_ids"])
            for label, records in [("generations", generated), ("scores", results)]:
                if len(records) != len(expected) or {row["id"] for row in records} != expected:
                    raise RuntimeError("Incomplete or duplicate " + label)
            final = dict(status="complete", evaluator_id="livecodebench-" + scenario + "-official-v2", scenario=scenario,
                         model=model, rows=metric["rows"], passed=metric["passed"], pass_at_1=metric["pass_at_1"],
                         diagnostic=diagnostic_limit is not None, expected_full_rows=LCB_ROWS[scenario],
                         profile=LCB_DEFAULTS, source_commit=LCB_COMMIT, asset_provenance=manifest,
                         data_sha256=contract["data_sha256"], mode="score_existing" if predictions else "generate_and_score",
                         generation_profile_verified=not bool(predictions),
                         predictions_path=str(folder / "generation.jsonl"), scores_path=str(folder / "scores.jsonl"),
                         runtime_report_path=str(folder / "final_report.json"),
                         generation_sha256=_sha(folder / "generation.jsonl"), scores_sha256=_sha(folder / "scores.jsonl"),
                         errors_are_infrastructure_failures=True, finished_at=time.time())
            if scenario == "selfrepair":
                preparation = _read(runtime / "model/repair_preparation.json")
                final.update(initial_passed=preparation["initial_passed"], repair_attempts=preparation["repair_attempts"] if "repair_attempts" in preparation else preparation["repair_needed"],
                             newly_repaired=final["passed"] - preparation["initial_passed"], selfrepair_denominator=len(source))
            _write(output / "final_report.json", final)
            (output / "failure.json").unlink(missing_ok=True)
            return final
        except Exception as exc:
            _write(output / "failure.json", {"status": "failed", "error": str(exc), "metrics_published": False, "at": time.time()})
            raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", required=True, choices=LCB_ROWS)
    parser.add_argument("--model", required=True)
    parser.add_argument("--data-path", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--gpus", type=int, nargs="*")
    parser.add_argument("--predictions")
    parser.add_argument("--initial-predictions")
    parser.add_argument("--native-thinking", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--diagnostic-limit", type=int)
    parser.add_argument("--python-executable")
    args = vars(parser.parse_args())
    print(json.dumps(evaluate(**args), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
