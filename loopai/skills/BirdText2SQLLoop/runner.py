"""Deterministic orchestration around the lite Obtainer/DataFlow interfaces.

Codex remains responsible for planning and pipeline generation. This module
owns the mechanical transitions that were previously left as copied commands:
candidate contract checks, chunked full processing, DataMixer writeback and
recipe export. Each transition writes a receipt and refuses to continue after
an incomplete or contaminated artifact.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


class LoopError(RuntimeError):
    pass


def _sha256(path: Path) -> str:
    if path.is_file():
        with path.open("rb") as handle:
            return hashlib.file_digest(handle, "sha256").hexdigest()
    if path.is_dir():
        digest = hashlib.sha256()
        for child in sorted(item for item in path.rglob("*") if item.is_file()):
            digest.update(str(child.relative_to(path)).encode("utf-8"))
            with child.open("rb") as handle:
                digest.update(hashlib.file_digest(handle, "sha256").digest())
        return digest.hexdigest()
    raise LoopError(f"cannot hash missing artifact: {path}")


def _rows(path: Path) -> list[dict[str, Any]]:
    path = Path(path)
    result = []
    with path.open(encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError as exc:
                raise LoopError(f"invalid JSONL at {path}:{line_no}: {exc}") from exc
            if not isinstance(value, dict):
                raise LoopError(f"JSONL row {line_no} is not an object: {path}")
            result.append(value)
    return result


def validate_external_candidates(path: str | Path, *, min_rows: int = 1000, max_rows: int = 6000) -> dict[str, Any]:
    """Validate the hard external-only input contract before any LLM call."""
    candidate_path = Path(path).resolve()
    rows = _rows(candidate_path)
    if not min_rows <= len(rows) <= max_rows:
        raise LoopError(f"external candidate count {len(rows)} is outside [{min_rows}, {max_rows}]")
    ids: set[str] = set()
    sources: dict[str, int] = {}
    for index, row in enumerate(rows, 1):
        sample_id = str(row.get("sample_id") or "").strip()
        if not sample_id or sample_id in ids:
            raise LoopError(f"candidate row {index} has a missing or duplicate sample_id")
        ids.add(sample_id)
        dataset = str(row.get("source_dataset") or "").strip()
        if not dataset or dataset.lower().startswith("bird_"):
            raise LoopError(f"candidate row {index} is not external: source_dataset={dataset!r}")
        if row.get("source_kind") != "external_hf":
            raise LoopError(f"candidate row {index} has source_kind={row.get('source_kind')!r}")
        source_uri = str(row.get("source_uri") or "").strip()
        if not source_uri or not source_uri.startswith(("hf://", "https://huggingface.co/")):
            raise LoopError(f"candidate row {index} is missing source_uri")
        if any(key in row for key in ("db_id", "question_id", "gold_sql", "prediction")):
            raise LoopError(f"candidate row {index} contains benchmark/evaluation fields")
        sources[dataset] = sources.get(dataset, 0) + 1
    return {"path": str(candidate_path), "rows": len(rows), "sources": sources, "sha256": _sha256(candidate_path)}


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def _read_json(path: str | Path) -> dict[str, Any]:
    target = Path(path)
    try:
        value = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise LoopError(f"invalid or missing JSON artifact: {target}: {exc}") from exc
    if not isinstance(value, dict):
        raise LoopError(f"JSON artifact must be an object: {target}")
    return value


def _stage_receipt(run_dir: Path, name: str) -> Path:
    return run_dir / "receipts" / f"{name}.json"


def _set_stage(run_state: dict[str, Any], name: str, status: str, **values: Any) -> None:
    stage = run_state.setdefault("stages", {}).setdefault(name, {})
    stage["status"] = status
    stage["updated_at"] = time.time()
    stage.update(values)
    run_state["updated_at"] = time.time()


def _save_run(run_path: Path, state: dict[str, Any]) -> None:
    _write_json(run_path, state)


def _completed_stage(state: dict[str, Any], name: str, receipt: Path) -> bool:
    if state.get("stages", {}).get(name, {}).get("status") != "completed" or not receipt.is_file():
        return False
    try:
        payload = _read_json(receipt)
    except LoopError:
        return False
    # Inputs are pinned alongside outputs.  A resumed stage is valid only when
    # both its produced artifacts and the files it consumed still match the
    # recorded hashes; otherwise the stage must be recomputed.
    for artifact in [*payload.get("inputs", []), *payload.get("artifacts", [])]:
        if not isinstance(artifact, dict):
            return False
        path = Path(str(artifact.get("path") or ""))
        if not path.exists():
            return False
        expected = str(artifact.get("sha256") or "")
        if expected and _sha256(path) != expected:
            return False
    return True


def _artifact(path: str | Path, *, kind: str = "file") -> dict[str, Any]:
    target = Path(path).resolve()
    if not target.exists():
        raise LoopError(f"required {kind} artifact is missing: {target}")
    return {"path": str(target), "sha256": _sha256(target), "kind": kind}


def _receipt(path: Path, *, stage: str, artifacts: list[str | Path], **values: Any) -> dict[str, Any]:
    input_artifacts = values.pop("input_artifacts", None)
    payload = {"stage": stage, "status": "completed", "created_at": time.time(),
               "artifacts": [_artifact(item) for item in artifacts], **values}
    if input_artifacts:
        payload["inputs"] = [_artifact(item, kind="input") for item in input_artifacts]
    _write_json(path, payload)
    return payload


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    tmp.replace(path)


def build_badcase_manifests(
    predictions: str | Path,
    output_dir: str | Path,
    *,
    sample_size: int = 150,
    seed: int = 42,
) -> dict[str, Any]:
    """Persist all failures and a deterministic bounded analysis sample.

    Gold SQL remains in these manifests solely as evaluation/query provenance;
    later external acquisition and DataFlow stages receive neither file.
    """
    rows = _rows(predictions)
    failures = [row for row in rows if not bool(row.get("execution_correct"))]
    failures.sort(key=lambda row: hashlib.sha256(
        f"{seed}:{row.get('question_id', '')}".encode("utf-8")
    ).hexdigest())
    sample = failures[: max(0, int(sample_size))]
    out = Path(output_dir)
    all_path = out / "badcase_manifest.jsonl"
    sample_path = out / "badcase_analysis_150.jsonl"
    _write_jsonl(all_path, failures)
    _write_jsonl(sample_path, sample)
    receipt = {
        "predictions": str(Path(predictions).resolve()),
        "rows": len(rows),
        "failure_rows": len(failures),
        "analysis_sample_rows": len(sample),
        "sample_size": int(sample_size),
        "seed": int(seed),
        "all_failures": str(all_path.resolve()),
        "analysis_sample": str(sample_path.resolve()),
        "gold_sql_role": "query_manifest_only",
    }
    _write_json(out / "badcase_receipt.json", receipt)
    return receipt


_ERROR_LABELS = (
    "schema_linking",
    "filter_condition",
    "aggregation",
    "join_logic",
    "sql_syntax",
    "ranking",
    "nested_query",
    "other",
)


def _completion_url(base_url: str) -> str:
    value = str(base_url or "").strip().rstrip("/")
    if not value:
        raise LoopError("Codex planner endpoint is required for badcase analysis")
    if value.endswith("/chat/completions"):
        return value
    if value.endswith("/v1"):
        return value + "/chat/completions"
    return value + "/v1/chat/completions"


def _parse_json_payload(text: str) -> Any:
    value = str(text or "").strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", value, flags=re.I | re.S)
    if fenced:
        value = fenced.group(1).strip()
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        decoder = json.JSONDecoder()
        for offset, char in enumerate(value):
            if char not in "[{":
                continue
            try:
                parsed, _ = decoder.raw_decode(value[offset:])
            except json.JSONDecodeError:
                continue
            return parsed
    raise LoopError("Codex planner returned no parseable JSON")


def _planner_completion(*, base_url: str, api_key: str, model: str, prompt: str) -> Any:
    body = json.dumps({
        "model": model,
        "messages": [
            {"role": "system", "content": "You classify BIRD Text2SQL execution failures. Return JSON only."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0,
        "max_tokens": 3000,
    }).encode("utf-8")
    request = urllib.request.Request(
        _completion_url(base_url),
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            payload = json.load(response)
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        raise LoopError(f"Codex planner request failed: {exc}") from exc
    try:
        content = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise LoopError(f"Codex planner response has no message content: {payload!r}") from exc
    return _parse_json_payload(content)


def analyze_badcases(
    predictions: str | Path,
    output_dir: str | Path,
    *,
    codex_base_url: str,
    codex_model: str,
    codex_api_key: str,
    sample_size: int = 150,
    batch_size: int = 20,
    seed: int = 42,
) -> dict[str, Any]:
    """Use one Codex planner to label the bounded failure sample.

    The resulting file is an analysis/query manifest only. It is never handed
    to DataFlow or the SFT exporter; those stages consume the external recall
    file produced from the lake.
    """
    if not codex_api_key:
        raise LoopError("Codex planner API key is required for badcase analysis")
    manifest = build_badcase_manifests(predictions, output_dir, sample_size=sample_size, seed=seed)
    sample_path = Path(manifest["analysis_sample"])
    sample = _rows(sample_path)
    labels: dict[str, dict[str, str]] = {}
    for start in range(0, len(sample), max(1, int(batch_size))):
        batch = sample[start:start + max(1, int(batch_size))]
        compact = []
        for row in batch:
            compact.append({
                "question_id": row.get("question_id"),
                "question": row.get("question", ""),
                "evidence": row.get("evidence", ""),
                "prediction": row.get("prediction", ""),
                "gold_sql": row.get("SQL") or row.get("gold_sql", ""),
            })
        prompt = (
            "Classify each failed BIRD Text2SQL row into exactly one label from "
            f"{list(_ERROR_LABELS)}. Use the first causal error, not the surface "
            "SQLite message. Return a JSON array with one object per input, "
            "containing question_id, error_label, and a short reason. Preserve "
            "every question_id exactly.\n\nInput:\n" +
            json.dumps(compact, ensure_ascii=False)
        )
        payload = _planner_completion(
            base_url=codex_base_url,
            api_key=codex_api_key,
            model=codex_model,
            prompt=prompt,
        )
        items = payload.get("items") if isinstance(payload, dict) else payload
        if not isinstance(items, list):
            raise LoopError("Codex planner analysis must return a JSON array or an items array")
        for item in items:
            if not isinstance(item, dict):
                raise LoopError("Codex planner analysis contains a non-object item")
            qid = str(item.get("question_id") or "")
            label = str(item.get("error_label") or "").strip()
            if not qid or label not in _ERROR_LABELS:
                raise LoopError(f"Codex planner returned invalid analysis item: {item!r}")
            labels[qid] = {"error_label": label, "error_reason": str(item.get("reason") or "").strip()}
    if len(labels) != len(sample):
        missing = [str(row.get("question_id")) for row in sample if str(row.get("question_id")) not in labels]
        raise LoopError(f"Codex planner omitted {len(missing)} failure labels: {missing[:10]}")
    analyzed: list[dict[str, Any]] = []
    distribution: dict[str, int] = {}
    for row in sample:
        qid = str(row.get("question_id"))
        item = labels[qid]
        updated = dict(row)
        updated.update(item)
        updated["planner_model"] = codex_model
        analyzed.append(updated)
        distribution[item["error_label"]] = distribution.get(item["error_label"], 0) + 1
    _write_jsonl(sample_path, analyzed)
    report = {
        "benchmark": "BIRD dev Text2SQL",
        "objective": "retrieve external Text2SQL data by failure subdomain and refine it with DataFlowAgent",
        "predictions": str(Path(predictions).resolve()),
        "failure_rows": manifest["failure_rows"],
        "failure_sample_size": len(analyzed),
        "error_distribution": distribution,
        "analysis_sample": str(sample_path.resolve()),
        "all_failures": manifest["all_failures"],
        "planner_model": codex_model,
        "planner_endpoint": codex_base_url,
        "gold_sql_role": "analysis provenance only",
        "subdomains": [{"name": name, "keywords": name.replace("_", " ")} for name in distribution],
    }
    report_path = Path(output_dir).resolve() / "analyzer_report.json"
    _write_json(report_path, report)
    report["report_path"] = str(report_path)
    return report


def _jsonl_paths(value: Any) -> list[Path]:
    found: list[Path] = []
    if isinstance(value, str) and value.endswith(".jsonl"):
        found.append(Path(value))
    elif isinstance(value, dict):
        for item in value.values():
            found.extend(_jsonl_paths(item))
    elif isinstance(value, list):
        for item in value:
            found.extend(_jsonl_paths(item))
    return found


def _acquisition_normalized_paths(final_report: dict[str, Any]) -> list[Path]:
    keys = ("normalized_jsonl", "normalized_paths", "normalized_files", "sources", "datasets")
    paths: list[Path] = []
    for key in keys:
        paths.extend(_jsonl_paths(final_report.get(key)))
    unique: list[Path] = []
    seen: set[str] = set()
    for path in paths:
        path = path.expanduser().resolve()
        if str(path) not in seen and path.is_file():
            seen.add(str(path)); unique.append(path)
    return unique


def _command(
    python: str,
    args: list[str],
    *,
    cwd: Path,
    env: dict[str, str] | None = None,
) -> dict[str, Any]:
    proc = subprocess.run(
        [python, *args], cwd=str(cwd), text=True, capture_output=True,
        env=env,
    )
    if proc.returncode:
        raise LoopError(f"command failed ({proc.returncode}): {' '.join(args)}\n{proc.stderr[-4000:]}")
    # DataMixer's JSON mode is pretty printed and may be preceded by human
    # readable progress lines. Decode a complete JSON document first, then
    # scan every possible object start instead of relying on the last line.
    stdout = proc.stdout.strip()
    try:
        value = json.loads(stdout)
        if isinstance(value, dict):
            return value
    except json.JSONDecodeError:
        pass
    decoder = json.JSONDecoder()
    candidates: list[dict[str, Any]] = []
    for offset, char in enumerate(stdout):
        if char != "{":
            continue
        try:
            value, _ = decoder.raw_decode(stdout[offset:])
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            candidates.append(value)
    if candidates:
        return candidates[-1]
    return {"stdout": proc.stdout[-4000:]}


def _provider_config(
    *,
    base_url: str,
    model: str,
    api_key: str,
    label: str,
) -> dict[str, str]:
    """Validate a task-scoped OpenAI-compatible provider without fallback.

    The returned mapping is safe to persist in receipts.  The secret itself
    is retained only in the runtime environment mapping built below.
    """
    url = str(base_url or "").strip().rstrip("/")
    name = str(model or "").strip()
    key = str(api_key or "").strip()
    missing = [field for field, value in (("base_url", url), ("model", name), ("api_key", key)) if not value]
    if missing:
        raise LoopError(f"{label} provider requires explicit base_url, model and api_key; missing {', '.join(missing)}")
    return {
        "provider": "explicit_openai_compatible",
        "base_url": url,
        "model": name,
        "api_key_present": "true",
    }


def _provider_environment(provider: dict[str, str], api_key: str) -> dict[str, str]:
    """Build the environment used by acquisition/DataFlow child processes."""
    env = dict(os.environ)
    env.update({
        "LOOPAI_CODEX_API_URL": provider["base_url"],
        "LOOPAI_CODEX_MODEL": provider["model"],
        "LOOPAI_CODEX_API_KEY": str(api_key),
        "DATAFLOW_OPERATOR_API_URL": provider["base_url"],
        "DATAFLOW_OPERATOR_MODEL": provider["model"],
        "DF_API_KEY": str(api_key),
        "DF_API_URL": provider["base_url"],
        "DF_MODEL_NAME": provider["model"],
    })
    return env


def _require_command_ok(result: dict[str, Any], *, label: str) -> dict[str, Any]:
    """Reject a command response that only looks parseable but reports failure."""
    if not isinstance(result, dict):
        raise LoopError(f"{label} returned a non-object result")
    if result.get("ok") is False or str(result.get("status") or "").lower() in {"failed", "error"}:
        detail = result.get("message") or result.get("error") or result.get("error_code") or result
        raise LoopError(f"{label} failed: {detail}")
    return result


def write_recipe(path: str | Path, *, total_samples: int) -> Path:
    """Create the DataMixer recipe used for the external DataFlow output."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    text = f'''recipe:
  name: bird_external_text2sql_dataflow_loop
  stage: sft
  total_samples: {int(total_samples)}
  dedup_across_buckets: true
  strategy: weighted_sample
  seed: 42
  apply_stage_filter: false
  buckets:
    - name: external_dataflow_sql
      weight: 1.0
      filter: "task_type = 'text2sql' AND json_extract(tags_json, '$.source_kind') = 'external_hf'"
      top_k: {int(total_samples)}
      schema:
        fields:
          instruction:
            template: "Database schema:\\n{{schema}}\\n\\nQuestion:\\n{{question}}\\nEvidence:\\n\\nReturn exactly one executable SQLite SQL statement and nothing else."
          input:
            required: false
            default: ""
          output:
            sources: [target]
        include_dm: false
  export:
    format: jsonl
    shuffle: false
    schema:
      fields:
        instruction:
          template: "Database schema:\\n{{schema}}\\n\\nQuestion:\\n{{question}}\\nEvidence:\\n\\nReturn exactly one executable SQLite SQL statement and nothing else."
        input:
          required: false
          default: ""
        output:
          sources: [target]
      include_dm: false
'''
    target.write_text(text, encoding="utf-8")
    return target


def _snapshot_filter(sample_ids: list[str]) -> str:
    """Build a catalog filter selecting exactly the processed sample IDs."""
    if not sample_ids:
        raise LoopError("cannot create an empty processed-record snapshot")
    quoted = ", ".join("'" + sid.replace("'", "''") + "'" for sid in sample_ids)
    return f"sample_id IN ({quoted})"


def _round_sample_digest(sample_ids: list[str]) -> str:
    """Digest the ordered accepted sample IDs for resume/export lineage."""
    return hashlib.sha256(("\n".join(sample_ids) + "\n").encode("utf-8")).hexdigest()


def _snapshot_document(root: Path, snapshot_id: str) -> dict[str, Any]:
    path = root / "snapshots" / f"{snapshot_id}.json"
    if not path.is_file():
        raise LoopError(f"processed snapshot is missing: {path}")
    doc = _read_json(path)
    if not isinstance(doc, dict) or not isinstance(doc.get("members"), list):
        raise LoopError(f"processed snapshot is malformed: {path}")
    return doc


def _verify_export_lineage(
    *, root: Path, snapshot_id: str, processed_rows: list[dict[str, Any]], export_dir: Path,
) -> dict[str, Any]:
    """Verify exact snapshot membership and question/schema/target export mapping."""
    expected = {str(row.get("sample_id")): row for row in processed_rows}
    if not expected or "" in expected:
        raise LoopError("processed rows contain missing sample_id values")
    snap = _snapshot_document(root, snapshot_id)
    snap_ids = [str(member.get("sample_id") or "") for member in snap["members"]]
    if set(snap_ids) != set(expected) or len(snap_ids) != len(expected):
        raise LoopError("processed snapshot membership differs from full_processed.jsonl")
    files = sorted(export_dir.glob("**/*.jsonl"))
    exported = [json.loads(line) for path in files for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if len(exported) != len(expected):
        raise LoopError(f"export row count {len(exported)} differs from processed count {len(expected)}")
    instruction_tail = "\nEvidence:\n\nReturn exactly one executable SQLite SQL statement and nothing else."
    # Export recipes intentionally contain only instruction/input/output.  Two
    # legitimate external records can therefore have identical rendered
    # values, so a value -> single sample_id lookup would reject a valid
    # export as ambiguous.  Build queues per rendered signature and consume
    # each expected record once; this verifies the exact multiset while the
    # snapshot independently pins the complete sample_id membership.
    expected_by_signature: dict[tuple[str, str], list[str]] = {}
    for sid, row in expected.items():
        signature = (
            "Database schema:\n" + str(row.get("schema") or "")
            + "\n\nQuestion:\n" + str(row.get("question") or "") + instruction_tail,
            str(row.get("target") or ""),
        )
        expected_by_signature.setdefault(signature, []).append(sid)
    matched: set[str] = set()
    benchmark_fields = {"db_id", "question_id", "gold_sql", "prediction", "incorrect_sql", "gold_answer"}
    for item in exported:
        if set(item) != {"input", "instruction", "output"}:
            raise LoopError("export contains unexpected or benchmark fields")
        signature = (str(item.get("instruction") or ""), str(item.get("output") or ""))
        queue = expected_by_signature.get(signature)
        if not queue:
            raise LoopError("export instruction/output is not present in this round's processed records")
        matched.add(queue.pop())
        if any(field in item for field in benchmark_fields):
            raise LoopError("export contains benchmark lineage fields")
    if matched != set(expected):
        raise LoopError("export is missing processed sample mappings")
    return {"processed": len(expected), "exported": len(exported), "snapshot_id": snapshot_id}


def run_external_refinement(
    *,
    warehouse: str | Path,
    candidates: str | Path,
    work_dir: str | Path,
    model: str,
    dataflow_base_url: str = "",
    dataflow_model: str = "",
    dataflow_api_key: str = "",
    python: str = sys.executable,
    chunk_size: int = 10000,
    trial_rows: int = 60,
    resume: bool = False,
) -> dict[str, Any]:
    """Run DataFlow trial, chunked full processing, writeback and recipe export."""
    root = Path(warehouse).resolve()
    work = Path(work_dir).resolve()
    work.mkdir(parents=True, exist_ok=True)
    state_path = work / "loop_state.json"
    candidate_receipt = validate_external_candidates(candidates)
    # Direct callers may provide the task provider through the legacy explicit
    # environment names.  There is no Starter/local fallback: all three
    # values must resolve before a trial or full run can start.
    provider_base_url = dataflow_base_url or os.environ.get("DATAFLOW_OPERATOR_API_URL") or os.environ.get("DF_API_URL", "")
    provider_model = dataflow_model or os.environ.get("DATAFLOW_OPERATOR_MODEL") or os.environ.get("DF_MODEL_NAME", "") or model
    provider_key = dataflow_api_key or os.environ.get("DATAFLOW_OPERATOR_API_KEY") or os.environ.get("DF_API_KEY", "")
    provider = _provider_config(
        base_url=provider_base_url, model=provider_model, api_key=provider_key,
        label="DataFlow",
    )
    provider_env = _provider_environment(provider, provider_key)
    state = _read_json(state_path) if resume and state_path.is_file() else {}
    if state.get("state") == "completed":
        processed_path = Path(str(state.get("processed") or ""))
        previous_candidate = state.get("candidate") if isinstance(state.get("candidate"), dict) else {}
        previous_snapshot = state.get("snapshot") if isinstance(state.get("snapshot"), dict) else {}
        previous_snapshot_result = previous_snapshot.get("result") if isinstance(previous_snapshot.get("result"), dict) else previous_snapshot
        previous_snapshot_id = str(previous_snapshot_result.get("id") or "")
        previous_export = state.get("export") if isinstance(state.get("export"), dict) else {}
        previous_export_dir = Path(str(previous_export.get("out_dir") or work / "external_sft_export_corrected"))
        if (
            processed_path.is_file()
            and isinstance(state.get("export"), dict)
            and previous_candidate.get("sha256") == candidate_receipt.get("sha256")
            and state.get("provider") == provider
        ):
            processed_rows = _rows(processed_path)
            current_digest = _round_sample_digest([str(row.get("sample_id") or "") for row in processed_rows])
            if state.get("round_sample_digest") == current_digest and previous_snapshot_id:
                _verify_export_lineage(root=root, snapshot_id=previous_snapshot_id,
                                       processed_rows=processed_rows, export_dir=previous_export_dir)
                return state
    state.update({"state": "running", "warehouse": str(root), "model": model, "provider": provider})
    _write_json(state_path, state)
    _write_json(work / "candidate_receipt.json", candidate_receipt)
    # Exercise the source/length distribution in the real trial. The first
    # ranked rows otherwise cover only a small subset of source formats.
    grouped: dict[tuple[str, int], list[dict[str, Any]]] = {}
    for row in _rows(candidates):
        bucket = (str(row["source_dataset"]), len(str(row.get("raw_content", ""))) // 16000)
        grouped.setdefault(bucket, []).append(row)
    trial = []
    while len(trial) < trial_rows and any(grouped.values()):
        for bucket in sorted(grouped):
            if grouped[bucket] and len(trial) < trial_rows:
                trial.append(grouped[bucket].pop(0))
    trial_path = work / "external_trial.jsonl"
    _write_jsonl(trial_path, trial)
    run_dir = work / "dataflow_agent"
    df_path = work / "dataflow_result.json"
    cached_df = _read_json(df_path) if resume and df_path.is_file() else {}
    cached_payload = cached_df.get("result", cached_df)
    if isinstance(cached_payload, dict):
        cached_agent = cached_payload.get("agent_result") if isinstance(cached_payload.get("agent_result"), dict) else {}
        cached_input = Path(str(cached_payload.get("full_jsonl") or cached_agent.get("full_jsonl") or ""))
    else:
        cached_input = Path()
    reuse_df = bool(cached_df and cached_input.is_file())
    if reuse_df and _sha256(cached_input) != candidate_receipt["sha256"]:
        reuse_df = False
    df = cached_df if reuse_df else _require_command_ok(_command(python, ["-m", "loopai.skills.ObtainerCLI.cli", "dm", "--root", str(root),
                           "dataflow", "agent-run", "--model", model,
                           "--target", (
                               "Refine external recalled Text2SQL question/schema examples into SQL-only SQLite SFT pairs. "
                               "Aim for 1000--6000 accepted full-run rows without lowering quality gates. "
                               "BIRD is analysis/recall provenance only. Preserve external sample_id/source fields and input order. "
                               "Normalize nested TinySQL english_prompt/create_statement/sql_statement; extract sqlite from multi-dialect source SQL JSON; "
                               "extract actual complete CREATE TABLE DDL from system prompts, excluding trailing instructions. "
                           "Generate candidate SQL from question/schema only, source SQL is validation-only. "
                           "This is a native question/schema-to-SQL SFT transform: do not generate incorrect_sql, negative SQL, repair pairs, failure explanations, or synthetic defects; do not ask the model to repair anything. "
                               "Use real DataFlow LLM quality operators and SQLite EXPLAIN against schema. "
                               "For long schemas preserve all necessary schema information and account for the serving token limit explicitly; "
                               "with the 8192-token Qwen serving limit, do not impose an arbitrary 8000-character gate: "
                               "use a measured prompt budget of roughly 24000 characters, record per-source context rejections, "
                               "report reasons for every dropped row. Emit derived question, schema, target (SQL only). "
                               "Fix real source normalization/DDL issues before rejecting a whole source. "
                               "Trial must be nonempty and independently reviewed before release."
                           ),
                           "--input-file", str(trial_path),
                           "--full-input-file", str(Path(candidates).resolve()),
                           "--work-dir", str(run_dir), "--trial-rows", str(trial_rows), "--json"],
                          cwd=Path.cwd(), env=provider_env), label="DataFlow trial")
    if not df_path.is_file():
        _write_json(df_path, df)
    agent = df.get("result", df)
    agent_result = agent.get("agent_result", {}) if isinstance(agent, dict) else {}
    if not isinstance(agent_result, dict):
        agent_result = {}
    if agent_result.get("ok") is not True or agent_result.get("errors"):
        raise LoopError(f"DataFlow trial returned an unsuccessful agent result: {agent_result}")
    if agent_result.get("mode") != "trial_run":
        raise LoopError(f"DataFlow did not release a trial pipeline: mode={agent_result.get('mode')!r}")
    review = agent_result.get("review_gate") or {}
    if review.get("decision") != "release":
        raise LoopError(f"DataFlow pipeline review did not release: {review}")
    pipeline = Path(str(agent_result.get("pipeline_path") or agent.get("pipeline_path") or ""))
    full_input = Path(str(agent.get("full_jsonl") or agent.get("agent_result", {}).get("full_jsonl") or ""))
    if not pipeline.is_file() or not full_input.is_file():
        raise LoopError("DataFlow did not deliver a trial-verified pipeline and full input")
    # Reject a pipeline that drifted into benchmark-error repair or synthetic
    # negative generation. Such a pipeline is not the requested external
    # question/schema -> SQL refinement contract and must never reach the full
    # run or training export.
    pipeline_text = pipeline.read_text(encoding="utf-8", errors="replace")
    forbidden_pipeline_markers = (
        "incorrect_sql", "negative_generation", "NEGATIVE_SYSTEM",
        "repair_pair", "synthetic defect", "failure-repair",
        "make_incorrect", "canonical_target", "candidate_sql=x.reference_sql",
        "Repair the incorrect", "BIRD failure-repair",
    )
    if any(marker in pipeline_text for marker in forbidden_pipeline_markers):
        raise LoopError("DataFlow delivered a failure-repair/synthetic-negative pipeline instead of native SQL SFT refinement")
    for review_name in ("pipeline_review.json", "pipeline_review.md"):
        if not (pipeline.parent / review_name).is_file():
            raise LoopError(f"DataFlow release artifact is missing: {pipeline.parent / review_name}")
    processed = work / "full_processed.jsonl"
    cache = work / "dataflow_cache"
    report = work / "dataflow_full.report.json"
    subprocess_args = ["-m", "loopai.agents.Obtainer.datamixer.dataflow_chunked_runner",
                        "--input", str(full_input), "--pipeline", str(pipeline), "--output", str(processed),
                        "--cache-root", str(cache), "--report", str(report), "--chunk-size", str(chunk_size),
                        "--max-chunk-attempts", "2"]
    if resume:
        subprocess_args.append("--resume")
    if not (processed.is_file() and report.is_file() and resume):
        _require_command_ok(_command(python, subprocess_args, cwd=Path.cwd(), env=provider_env), label="DataFlow full run")
    full_rows = _rows(processed)
    input_rows = _rows(full_input)
    # Quality filters are allowed to reject unsupported or low-quality source
    # records. The released pipeline must therefore emit an ordered subset of
    # the external candidates, rather than echoing every input row.
    if not full_rows:
        raise LoopError("DataFlow full run emitted no accepted external records")
    if len(full_rows) > len(input_rows):
        raise LoopError(f"DataFlow output rows {len(full_rows)} exceed input rows {len(input_rows)}")
    input_ids = [str(row.get("sample_id") or "") for row in input_rows]
    output_ids = [str(row.get("sample_id") or "") for row in full_rows]
    if len(set(output_ids)) != len(output_ids):
        raise LoopError("DataFlow emitted duplicate sample_id values")
    positions = {sample_id: index for index, sample_id in enumerate(input_ids)}
    if any(sample_id not in positions for sample_id in output_ids):
        raise LoopError("DataFlow emitted a sample_id not present in the external input")
    if output_ids != sorted(output_ids, key=positions.__getitem__):
        raise LoopError("DataFlow changed the relative order of retained sample_id values")
    if any(
        row.get("source_kind") != "external_hf"
        or not row.get("target")
        or not row.get("source_dataset")
        or not row.get("source_uri")
        or str(row.get("source_dataset")).lower().startswith("bird_")
        for row in full_rows
    ):
        raise LoopError("DataFlow output lost external provenance or SQL target")
    apply_path = work / "apply_result.json"
    apply = _read_json(apply_path) if resume and apply_path.is_file() else _require_command_ok(_command(python, ["-m", "loopai.skills.ObtainerCLI.cli", "dm", "--root", str(root),
                              "apply-jsonl", "--file", str(processed), "--field", "raw_content", "--json"], cwd=Path.cwd())
                              , label="DataMixer apply DataFlow output")
    if not apply_path.is_file():
        _write_json(apply_path, apply)
    recipe = write_recipe(work / "external_sft_recipe.yaml", total_samples=len(full_rows))
    recipe_validation_path = work / "recipe_validation.json"
    recipe_validation = _read_json(recipe_validation_path) if resume and recipe_validation_path.is_file() else _require_command_ok(_command(python, ["-m", "loopai.skills.ObtainerCLI.cli", "dm", "--root", str(root),
                      "recipe", "validate", str(recipe), "--json"], cwd=Path.cwd()), label="DataMixer recipe validation")
    if not recipe_validation_path.is_file():
        _write_json(recipe_validation_path, recipe_validation)
    # Pin the export to this run's accepted DataFlow records. A broad source
    # filter can otherwise re-sample historical rows after writeback.
    round_sample_digest = _round_sample_digest(output_ids)
    snapshot_path = work / "processed_snapshot.json"
    snapshot_meta = _read_json(snapshot_path) if resume and snapshot_path.is_file() else _require_command_ok(
        _command(python, ["-m", "loopai.skills.ObtainerCLI.cli", "dm", "--root", str(root),
                          "snapshot", "create", "--name", f"bird-external-processed-{round_sample_digest[:16]}",
                          "--filter", _snapshot_filter(output_ids), "--json"], cwd=Path.cwd()),
        label="DataMixer processed-record snapshot")
    if not snapshot_path.is_file():
        _write_json(snapshot_path, snapshot_meta)
    snapshot_result = snapshot_meta.get("result") if isinstance(snapshot_meta, dict) else None
    if not isinstance(snapshot_result, dict):
        snapshot_result = snapshot_meta
    snapshot_id = str(snapshot_result.get("id") or "")
    if not snapshot_id:
        raise LoopError("DataMixer snapshot creation returned no snapshot id")
    snapshot_doc = _snapshot_document(root, snapshot_id)
    snapshot_ids = [str(member.get("sample_id") or "") for member in snapshot_doc["members"]]
    if set(snapshot_ids) != set(output_ids) or len(snapshot_ids) != len(output_ids):
        raise LoopError("processed snapshot does not match this round's DataFlow output")
    export_dir = work / "external_sft_export_corrected"
    export_path = work / "export_result_corrected.json"
    export = _read_json(export_path) if resume and export_path.is_file() else _require_command_ok(_command(python, ["-m", "loopai.skills.ObtainerCLI.cli", "dm", "--root", str(root),
                               "recipe", "export", str(recipe), "--out", str(export_dir), "--from-snapshot", snapshot_id, "--json"], cwd=Path.cwd()), label="DataMixer corrected recipe export")
    if not export_path.is_file():
        _write_json(export_path, export)
    lineage = _verify_export_lineage(root=root, snapshot_id=snapshot_id,
                                     processed_rows=full_rows, export_dir=export_dir)
    state.update({"state": "completed", "candidate": candidate_receipt, "provider": provider, "dataflow": df,
                  "dataflow_report": str(report), "processed": str(processed), "apply": apply,
                  "recipe": str(recipe), "snapshot": snapshot_meta,
                  "export": export, "round_sample_digest": round_sample_digest,
                  "lineage": lineage})
    _write_json(state_path, state)
    return state


def run_recall(
    *,
    warehouse: str | Path,
    badcases: str | Path,
    output: str | Path,
    embed_base_url: str,
    embed_model: str,
    python: str = sys.executable,
    total_limit: int = 6000,
) -> dict[str, Any]:
    """Run semantic badcase recall and materialize only external candidates."""
    if not embed_base_url or not embed_model:
        raise LoopError("real BGE recall requires an explicit embedding URL and model")
    warehouse = Path(warehouse).resolve()
    ranked = Path(output).with_suffix(".ranked.jsonl")
    result = _require_command_ok(_command(python, ["-m", "loopai.skills.ObtainerCLI.cli", "dm", "--root", str(warehouse),
                               "recall-badcases", "--from", str(Path(badcases).resolve()),
                               "--out", str(ranked), "--limit", "6000", "--total-limit", str(total_limit),
                               "--filter", "json_extract(tags_json, '$.source_kind') = 'external_hf' AND json_extract(tags_json, '$.source_dataset') IS NOT NULL",
                               "--embed-base-url", embed_base_url, "--embed-model", embed_model, "--json"], cwd=Path.cwd()), label="external embedding recall")
    _require_command_ok(_command(python, [str(Path.cwd() / "scripts/materialize_external_text2sql_recall.py"),
                      "--lake", str(warehouse), "--recall", str(ranked), "--out", str(Path(output).resolve())], cwd=Path.cwd()), label="materialize external recall")
    receipt = validate_external_candidates(output)
    receipt.update({"recall": result, "ranked_path": str(ranked.resolve()), "embed_base_url": embed_base_url, "embed_model": embed_model})
    _write_json(Path(output).with_suffix(".receipt.json"), receipt)
    return receipt


def ingest_external_sources(
    *,
    warehouse: str | Path,
    normalized_dir: str | Path,
    final_report: str | Path | None = None,
    embed_base_url: str,
    embed_model: str,
    python: str = sys.executable,
    quality_level: str = "L3",
) -> dict[str, Any]:
    """Register each normalized HF source, build the real embedding index, and receipt it."""
    directory = Path(normalized_dir).resolve()
    report_path = Path(final_report).expanduser().resolve() if final_report else None
    if report_path:
        report = _read_json(report_path)
        if report.get("ok") is not True:
            raise LoopError(f"acquisition final_report is not successful: {report_path}")
        files = _acquisition_normalized_paths(report)
        if not files:
            raise LoopError(f"acquisition final_report lists no existing normalized JSONL files: {report_path}")
    else:
        raise LoopError(
            "ingest requires the successful acquisition final_report; refusing to glob a directory"
        )
    if not files:
        raise LoopError(f"no normalized external JSONL files found in {directory}")
    warehouse = Path(warehouse).resolve()
    ingested = []
    for source in files:
        name = "external_hf_" + source.stem.lower().replace("-", "_")[:80]
        source_rows = _rows(source)
        if not source_rows:
            raise LoopError(f"normalized source is empty: {source}")
        datasets: set[str] = set()
        uris: set[str] = set()
        for row_no, row in enumerate(source_rows, 1):
            dataset = str(row.get("source_dataset") or "").strip()
            source_uri = str(row.get("source_uri") or "").strip()
            kind = str(row.get("source_kind") or "").strip()
            if not dataset or dataset.lower().startswith("bird_"):
                raise LoopError(f"normalized source row {source}:{row_no} is not external")
            if kind != "external_hf":
                raise LoopError(
                    f"normalized source row {source}:{row_no} requires source_kind=external_hf"
                )
            if not source_uri or not source_uri.startswith(("hf://", "https://huggingface.co/")):
                raise LoopError(f"normalized source row {source}:{row_no} has invalid source_uri")
            if any(key in row for key in ("db_id", "question_id", "gold_sql", "prediction")):
                raise LoopError(f"normalized source row {source}:{row_no} contains benchmark fields")
            datasets.add(dataset)
            uris.add(source_uri)
        if len(datasets) != 1:
            raise LoopError(f"normalized source must contain one source_dataset: {source}")
        source_dataset = next(iter(datasets))
        content_keys = ("content", "raw_content", "text", "input_seq", "question")
        content_key = next((key for key in content_keys if any(row.get(key) for row in source_rows)), "")
        if not content_key:
            raise LoopError(f"normalized source has no textual content field: {source}")
        source_uri = next(iter(uris))
        result = _require_command_ok(_command(python, ["-m", "loopai.skills.ObtainerCLI.cli", "dm", "--root", str(warehouse),
                                   "ingest", name, "--file", str(source), "--quality-level", quality_level,
                                   "--content-key", content_key, "--tag", "source_kind=external_hf",
                                   "--tag", f"source_dataset={source_dataset}",
                                   "--tag", f"source_uri=hf://datasets/{source_dataset}",
                                   "--io-workers", "8", "--json"], cwd=Path.cwd()), label=f"ingest {source.name}")
        ingested.append({"file": str(source), "dataset": name, "result": result})
    index = _require_command_ok(_command(python, ["-m", "loopai.skills.ObtainerCLI.cli", "dm", "--root", str(warehouse),
                              "index", "build", "--backend", "legacy-flat", "--embed-base-url", embed_base_url,
                              "--embed-model", embed_model, "--text-field", "text", "--io-workers", "8", "--json"], cwd=Path.cwd()), label="embedding index build")
    receipt = {"warehouse": str(warehouse), "normalized_dir": str(directory), "sources": ingested,
               "index": index, "embed_base_url": embed_base_url, "embed_model": embed_model,
               "final_report": str(report_path) if report_path else ""}
    receipt_path = directory.parent / "ingest_index_receipt.json"
    _write_json(receipt_path, receipt)
    receipt["receipt_path"] = str(receipt_path.resolve())
    return receipt


def render_full_training_config(*, template: str, output: str, dataset: str, model: str,
                                llamafactory_dir: str, model_output: str) -> dict[str, Any]:
    """Render the actual exported data and full-parameter model into a reviewable YAML."""
    import yaml

    rows = _rows(Path(dataset))
    if not 1000 <= len(rows) <= 6000:
        raise LoopError(f"full training requires 1000--6000 exported records, got {len(rows)}")
    config = yaml.safe_load(Path(template).read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise LoopError("training template must be a YAML mapping")
    if str(config.get("finetuning_type", "full")) != "full" or config.get("quantization_bit"):
        raise LoopError("Qwen3-8B-Base loop requires unquantized full-parameter training")
    target = Path(output).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    ds = Path(str(config.get("deepspeed") or ""))
    if not ds.is_file():
        ds = Path(llamafactory_dir) / "examples/deepspeed/ds_z3_config.json"
    if not ds.is_file():
        raise LoopError(f"two-GPU full training requires an existing DeepSpeed config: {ds}")
    dataset_info = target.parent / "dataset_info.json"
    _write_json(dataset_info, {"bird_external_refined": {
        "file_name": str(Path(dataset).resolve()), "formatting": "alpaca",
        "columns": {"prompt": "instruction", "query": "input", "response": "output"},
    }})
    config.update(model_name_or_path=model, finetuning_type="full", stage="sft", do_train=True,
                  deepspeed=str(ds.resolve()), dataset_dir=str(target.parent), dataset="bird_external_refined",
                  output_dir=str(Path(model_output).resolve()), overwrite_output_dir=False)
    config.pop("max_samples", None)
    config.pop("adapter_name_or_path", None)
    target.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return {"config_path": str(target), "config_sha256": _sha256(target),
            "dataset_path": str(Path(dataset).resolve()), "dataset_sha256": _sha256(Path(dataset)),
            "rows": len(rows), "model": model, "finetuning_type": "full"}


def run_autonomous_training(*, state: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
    """Preserve the prepared Trainer run identity and execute its exact full SFT YAML."""
    from loopai.skills.Trainer import prepare, run_prepared

    explicit = dict(state["trainer"])
    explicit.update(kwargs)
    work = Path(state["output_dir"]).resolve()
    explicit.setdefault("version_id", "full-sft")
    explicit.setdefault("trainer_output_dir", str(work / "trainer_run"))
    rendered = render_full_training_config(
        template=explicit["train_input_config_template_path"], output=str(work / "full_sft_template.yaml"),
        dataset=explicit["train_input_dataset_path"], model=explicit["train_input_model_name"],
        llamafactory_dir=explicit["llamafactory_dir"], model_output=str(work / "model"),
    )
    explicit["train_input_config_template_path"] = rendered["config_path"]
    prepared = prepare(state=state, **explicit)
    payload = prepared.get("trainer", {}).get("trainer_result", {})
    data = payload.get("data") or {}
    if payload.get("ok") is not True or not data.get("config_path"):
        raise LoopError(f"Trainer prepare failed: {payload}")
    # Config generation can change model/data/output defaults. Freeze the authorized
    # template with exact export lineage before calculating the execution digest.
    rendered = render_full_training_config(
        template=explicit["train_input_config_template_path"], output=data["config_path"],
        dataset=explicit["train_input_dataset_path"], model=explicit["train_input_model_name"],
        llamafactory_dir=explicit["llamafactory_dir"], model_output=str(work / "model"),
    )
    _write_json(work / "prepared_training_receipt.json", {
        **rendered, "cuda_visible_devices": explicit["cuda_visible_devices"],
        "trainer_version_id": data["trainer_version_id"], "authorization": "user requested unattended two-GPU full training",
    })
    explicit["version_id"] = data["trainer_version_id"]
    explicit["trainer_output_dir"] = data["trainer_output_dir"]
    result = run_prepared(state=prepared, prepared_config_path=rendered["config_path"],
                          expected_config_sha256=rendered["config_sha256"], **explicit)
    if result.get("trainer", {}).get("trainer_training_success") is not True:
        raise LoopError(f"Trainer did not finish successfully; inspect {work}")
    return result


def _validate_full_checkpoint(path: str | Path) -> Path:
    checkpoint = Path(path).expanduser().resolve()
    if not (checkpoint / "config.json").is_file():
        raise LoopError(f"full checkpoint lacks config.json: {checkpoint}")
    for index_name in ("model.safetensors.index.json", "pytorch_model.bin.index.json"):
        index_path = checkpoint / index_name
        if index_path.is_file():
            shards = set(_read_json(index_path).get("weight_map", {}).values())
            if shards and all((checkpoint / shard).is_file() and (checkpoint / shard).stat().st_size > 0 for shard in shards):
                return checkpoint
            raise LoopError(f"checkpoint has missing weight shards: {checkpoint}")
    if any((checkpoint / name).is_file() and (checkpoint / name).stat().st_size > 0
           for name in ("model.safetensors", "pytorch_model.bin")):
        return checkpoint
    raise LoopError(f"checkpoint has no complete full-model weights: {checkpoint}")


def _evaluate_checkpoint(*, checkpoint: str, output_dir: Path, data_path: str | Path,
                         db_root: str | Path, python: str, served_name: str = "", tokenizer: str = "") -> dict[str, Any]:
    """Own a temporary vLLM process for this exact checkpoint, then release its GPU."""
    import signal
    import socket

    model_path = _validate_full_checkpoint(checkpoint)
    gpu = _select_free_gpus(1)[0]
    output_dir.mkdir(parents=True, exist_ok=True)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    model_id = served_name or f"bird-{output_dir.parent.name}-{output_dir.name}"
    url = f"http://127.0.0.1:{port}/v1"
    command = [os.getenv("BIRD_VLLM_PYTHON", python), "-m", "vllm.entrypoints.openai.api_server",
               "--model", str(model_path), "--served-model-name", model_id, "--host", "127.0.0.1",
               "--port", str(port), "--tensor-parallel-size", "1", "--dtype", "bfloat16",
               "--max-model-len", "8192", "--gpu-memory-utilization", "0.85",
               "--trust-remote-code", "--enforce-eager", "--disable-log-stats"]
    if not (model_path / "tokenizer_config.json").is_file() and tokenizer:
        command += ["--tokenizer", tokenizer]
    env = dict(os.environ, CUDA_VISIBLE_DEVICES=gpu)
    receipt = {"checkpoint": str(model_path), "model": model_id, "url": url, "gpu": gpu,
               "command": command, "started_at": time.time(), "state": "starting"}
    receipt_path = output_dir / "deployment.json"
    with (output_dir / "vllm.log").open("a", encoding="utf-8") as log:
        process = subprocess.Popen(command, env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        receipt["pid"] = process.pid
        _write_json(receipt_path, receipt)
        try:
            deadline = time.monotonic() + int(os.getenv("BIRD_VLLM_START_TIMEOUT", "900"))
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise LoopError(f"vLLM exited with {process.returncode}; inspect {output_dir / 'vllm.log'}")
                try:
                    with opener.open(url + "/models", timeout=5) as response:
                        models = json.load(response)
                    if any(item.get("id") == model_id for item in models.get("data", [])):
                        break
                except (OSError, ValueError, urllib.error.URLError):
                    pass
                time.sleep(2)
            else:
                raise LoopError(f"vLLM startup timed out; inspect {output_dir / 'vllm.log'}")
            receipt["state"] = "ready"
            _write_json(receipt_path, receipt)
            result = evaluate_bird(data_path=data_path, db_root=db_root, eval_url=url, model=model_id,
                                   output_dir=output_dir, python=python)
            result["deployment"] = str(receipt_path)
            return result
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=10)
            receipt.update(state="stopped", stopped_at=time.time(), returncode=process.returncode)
            _write_json(receipt_path, receipt)

def evaluate_bird(
    *,
    data_path: str | Path,
    db_root: str | Path,
    eval_url: str,
    model: str,
    output_dir: str | Path,
    python: str = sys.executable,
) -> dict[str, Any]:
    """Run the lite Judger BIRD plugin and return its persisted summary."""
    result = _require_command_ok(_command(python, ["-m", "loopai.skills.Judger.cli", "start",
                               "--benchmark", "bird_text2sql", "--model", model,
                               "--run", str(Path(output_dir).resolve()),
                               "--dataset", str(Path(data_path).resolve()),
                               "--db-root", str(Path(db_root).resolve()),
                               "--eval-url", eval_url], cwd=Path.cwd()), label="BIRD evaluation")
    report = Path(output_dir).resolve() / "summary.json"
    predictions = Path(output_dir).resolve() / "predictions.jsonl"
    if not report.is_file() or not predictions.is_file():
        raise LoopError(f"BIRD evaluation did not produce summary.json and predictions.jsonl in {output_dir}")
    summary = _read_json(report)
    data_rows = json.loads(Path(data_path).read_text(encoding="utf-8"))
    expected_rows = len(data_rows) if isinstance(data_rows, list) else 0
    if expected_rows < 1 or int(summary.get("rows") or 0) != expected_rows:
        raise LoopError(
            f"BIRD evaluation row count mismatch: summary={summary.get('rows')!r}, expected={expected_rows}"
        )
    result["summary_path"] = str(report)
    result["predictions_path"] = str(predictions)
    result["summary"] = summary
    return result


def _find_export_jsonl(export: dict[str, Any], export_dir: Path) -> Path:
    candidates: list[Path] = []
    out_dir = export.get("out_dir") if isinstance(export, dict) else ""
    if out_dir:
        candidates.extend(Path(str(out_dir)).expanduser().glob("*.jsonl"))
    if export_dir.is_dir():
        candidates.extend(export_dir.glob("*.jsonl"))
        candidates.extend(export_dir.glob("**/*.jsonl"))
    candidates = sorted({path.resolve() for path in candidates if path.is_file() and path.stat().st_size > 0})
    if not candidates:
        raise LoopError(f"DataMixer export produced no JSONL training file under {export_dir}")
    return max(candidates, key=lambda path: path.stat().st_mtime)


def _select_free_gpus(count: int = 2) -> list[str]:
    """Choose GPUs with no active compute load without touching other jobs."""
    query = subprocess.run(
        ["nvidia-smi", "--query-gpu=index,memory.used,memory.total,utilization.gpu", "--format=csv,noheader,nounits"],
        text=True,
        capture_output=True,
    )
    if query.returncode != 0:
        raise LoopError(f"cannot inspect GPU availability with nvidia-smi: {query.stderr.strip()}")
    free: list[str] = []
    for line in query.stdout.splitlines():
        fields = [item.strip() for item in line.split(",")]
        if len(fields) != 4:
            continue
        try:
            index, used, _total, util = fields
            if int(used) <= 1024 and int(util) <= 10:
                free.append(index)
        except ValueError:
            continue
    if len(free) < count:
        raise LoopError(f"fewer than {count} idle GPUs are available; observed candidates={free}")
    return free[:count]


def _acquisition_report(run_dir: Path) -> tuple[Path, dict[str, Any]]:
    report_path = (run_dir / "final_report.json").resolve()
    if not report_path.is_file():
        raise LoopError(f"acquisition final_report.json is missing: {report_path}")
    report = _read_json(report_path)
    if report.get("ok") is not True:
        raise LoopError(f"acquisition final_report.json is not successful: {report_path}")
    paths = _acquisition_normalized_paths(report)
    if len(paths) < 2:
        raise LoopError(f"acquisition report has fewer than two normalized sources: {report_path}")
    return report_path, report


def _wait_for_acquisition(
    *,
    warehouse: Path,
    run_dir: Path,
    analysis_report: Path,
    objective: str,
    keywords: str,
    target_datasets: int,
    model: str,
    provider_base_url: str,
    provider_model: str,
    provider_api_key: str,
    timeout: int,
    python: str,
) -> tuple[Path, dict[str, Any]]:
    run_dir.mkdir(parents=True, exist_ok=True)
    provider = _provider_config(
        base_url=provider_base_url, model=provider_model, api_key=provider_api_key,
        label="acquisition",
    )
    start = time.time()
    start_args = [
        "-m", "loopai.skills.ObtainerCLI.cli", "--no-events", "dm", "--root", str(warehouse),
        "dataset-acquisition-agent", "start", "--run", str(run_dir),
        "--analysis-report", str(analysis_report), "--objective", objective,
        "--keywords", keywords, "--target-datasets", str(target_datasets),
    ]
    if model:
        start_args.extend(["--model", model])
    _require_command_ok(
        _command(
            python, start_args, cwd=Path.cwd(),
            env=_provider_environment(provider, provider_api_key),
        ),
        label="external dataset acquisition start",
    )
    while time.time() - start < timeout:
        report_path = run_dir / "final_report.json"
        if report_path.is_file():
            report = _read_json(report_path)
            if report.get("ok") is True:
                return _acquisition_report(run_dir)
            raise LoopError(f"acquisition worker wrote an unsuccessful final report: {report_path}")
        status = _read_json(run_dir / "status.json") if (run_dir / "status.json").is_file() else {}
        state = str(status.get("state") or "")
        if state == "failed":
            raise LoopError(f"external dataset acquisition failed: {status.get('error') or status}")
        time.sleep(min(10, max(1, timeout // 60)))
    raise LoopError(f"external dataset acquisition timed out after {timeout}s: {run_dir}")


def _write_comparison(path: Path, *, baseline: dict[str, Any], final: dict[str, Any]) -> dict[str, Any]:
    b = float(baseline.get("execution_accuracy") or 0.0)
    f = float(final.get("execution_accuracy") or 0.0)
    result = {
        "baseline": baseline,
        "final": final,
        "delta": f - b,
        "delta_pp": (f - b) * 100.0,
        "improved": f > b,
    }
    _write_json(path, result)
    return result


def _loop_input_contract(
    *, run_dir: Path, warehouse: Path, data_path: str | Path, db_root: str | Path,
    eval_url: str, base_model: str, codex_model: str, codex_base_url: str,
    dataflow_provider: dict[str, str],
    embed_base_url: str, embed_model: str, acquisition_model: str,
    objective: str, keywords: str, target_datasets: int, train_template: str,
    llamafactory_dir: str, llamafactory_env: str, gpus: str, final_model: str,
    sample_size: int, chunk_size: int,
) -> dict[str, Any]:
    """Return the immutable invocation contract for one round.

    A receipt can prove that files are unchanged, but it cannot prove that a
    resumed invocation still points at the same benchmark, model, services,
    and training recipe.  Persisting this small contract prevents a resume
    from silently mixing artifacts from different rounds.
    """
    def path_value(value: str | Path) -> str:
        return str(Path(value).expanduser().resolve())

    return {
        "run_dir": str(run_dir.resolve()),
        "warehouse": str(warehouse.resolve()),
        "bird_dataset": path_value(data_path),
        "db_root": path_value(db_root),
        "eval_url": str(eval_url),
        "base_model": str(base_model),
        "codex_model": str(codex_model),
        "codex_base_url": str(codex_base_url),
        "dataflow_provider": dict(dataflow_provider),
        "embed_base_url": str(embed_base_url),
        "embed_model": str(embed_model),
        "acquisition_model": str(acquisition_model),
        "objective": str(objective),
        "keywords": str(keywords),
        "target_datasets": int(target_datasets),
        "train_template": path_value(train_template) if train_template else "",
        "llamafactory_dir": path_value(llamafactory_dir) if llamafactory_dir else "",
        "llamafactory_env": str(llamafactory_env),
        "gpus": str(gpus),
        "final_model": str(final_model),
        "sample_size": int(sample_size),
        "chunk_size": int(chunk_size),
    }


def _contract_digest(contract: dict[str, Any]) -> str:
    encoded = json.dumps(contract, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _round_is_complete(round_dir: Path) -> bool:
    """Verify a manifest-completed round before using its checkpoint handoff."""
    run_path = round_dir / "run.json"
    if not run_path.is_file():
        return False
    try:
        state = _read_json(run_path)
        if state.get("state") != "completed":
            return False
        if not _completed_stage(state, "training", _stage_receipt(round_dir, "training")):
            return False
        if not _completed_stage(state, "final_eval", _stage_receipt(round_dir, "final_eval")):
            return False
        training = _read_json(_stage_receipt(round_dir, "training"))
        checkpoint = str(training.get("checkpoint") or "")
        if not checkpoint:
            return False
        _validate_full_checkpoint(checkpoint)
    except (LoopError, OSError, ValueError, TypeError):
        return False
    return True


def _find_checkpoint(value: Any, root: Path) -> Path | None:
    found: list[Path] = []
    if isinstance(value, dict):
        for key, item in value.items():
            if "checkpoint" in str(key).lower() and isinstance(item, str) and Path(item).is_dir():
                found.append(Path(item).resolve())
            found_checkpoint = _find_checkpoint(item, root)
            if found_checkpoint:
                found.append(found_checkpoint)
    elif isinstance(value, list):
        for item in value:
            found_checkpoint = _find_checkpoint(item, root)
            if found_checkpoint:
                found.append(found_checkpoint)
    for path in sorted(root.glob("**/checkpoint-*"), key=lambda item: item.stat().st_mtime if item.exists() else 0):
        if path.is_dir():
            found.append(path.resolve())
    return found[-1] if found else None


def run_loop(
    *,
    run_dir: str | Path,
    warehouse: str | Path,
    data_path: str | Path,
    db_root: str | Path,
    eval_url: str,
    base_model: str,
    codex_model: str,
    codex_base_url: str,
    codex_api_key: str,
    embed_base_url: str,
    embed_model: str,
    dataflow_base_url: str = "",
    dataflow_model: str = "",
    dataflow_api_key: str = "",
    acquisition_model: str = "",
    acquisition_final_report: str | Path | None = None,
    objective: str = "BIRD Text2SQL external training data for failure subdomains",
    keywords: str = "Text2SQL schema linking joins aggregation filters SQLite SQL",
    target_datasets: int = 3,
    acquisition_timeout: int = 21600,
    train_template: str = "",
    llamafactory_dir: str = "",
    llamafactory_env: str = "",
    gpus: str = "",
    final_model: str = "",
    python: str = sys.executable,
    sample_size: int = 150,
    chunk_size: int = 10000,
    resume: bool = False,
    round_id: str = "",
    parent_run: str = "",
) -> dict[str, Any]:
    """Run one durable external-data BIRD iteration from baseline to eval."""
    # Acquisition and DataFlow use the same explicitly selected Codex
    # provider unless a caller deliberately supplies a distinct task provider.
    # Validate this before resuming any stage so a receipt cannot silently be
    # reused under a different endpoint/model/key.
    resolved_dataflow = _provider_config(
        base_url=dataflow_base_url or codex_base_url,
        model=dataflow_model or codex_model,
        api_key=dataflow_api_key or codex_api_key,
        label="DataFlow",
    )
    root = Path(warehouse).resolve()
    work = Path(run_dir).resolve()
    work.mkdir(parents=True, exist_ok=True)
    run_path = work / "run.json"
    contract = _loop_input_contract(
        run_dir=work, warehouse=root, data_path=data_path, db_root=db_root,
        eval_url=eval_url, base_model=base_model, codex_model=codex_model,
        codex_base_url=codex_base_url, embed_base_url=embed_base_url,
        dataflow_provider=resolved_dataflow,
        embed_model=embed_model, acquisition_model=acquisition_model,
        objective=objective, keywords=keywords, target_datasets=target_datasets,
        train_template=train_template, llamafactory_dir=llamafactory_dir,
        llamafactory_env=llamafactory_env, gpus=gpus, final_model=final_model,
        sample_size=sample_size, chunk_size=chunk_size,
    )
    contract_hash = _contract_digest(contract)
    if resume and run_path.is_file():
        loop_state = _read_json(run_path)
        recorded_contract = loop_state.get("input_contract")
        if not isinstance(recorded_contract, dict) or str(loop_state.get("input_contract_sha256") or "") != _contract_digest(recorded_contract):
            raise LoopError(
                f"resume requires a valid input contract in {run_path}; refusing to reset or mix an older run"
            )
        if recorded_contract != contract:
            mismatches = [key for key in sorted(set(recorded_contract) | set(contract))
                          if recorded_contract.get(key) != contract.get(key)]
            raise LoopError(f"resume input contract differs for {run_path}: {mismatches}")
    elif resume:
        raise LoopError(f"resume requested but run receipt is missing: {run_path}")
    elif run_path.is_file():
        raise LoopError(f"run directory already contains {run_path}; pass --resume to continue it")
    else:
        loop_state = {
            "schema_version": 3,
            "run_id": work.name,
            "round_id": round_id or work.name,
            "parent_run": str(Path(parent_run).resolve()) if parent_run else "",
            "state": "running",
            "current_stage": "baseline_eval",
            "inputs": {
                "base_model": base_model,
                "codex_model": codex_model,
                "codex_base_url": codex_base_url,
                "codex_provider": {"model": codex_model, "base_url": codex_base_url, "api_key_present": bool(codex_api_key)},
                "dataflow_provider": resolved_dataflow,
                "bird_dataset": str(Path(data_path).resolve()),
                "db_root": str(Path(db_root).resolve()),
                "warehouse": str(root),
                "embed_base_url": embed_base_url,
                "embed_model": embed_model,
            },
            "stages": {},
            "lineage": {},
            "errors": [],
            "input_contract": contract,
            "input_contract_sha256": contract_hash,
        }
    _save_run(run_path, loop_state)
    receipts = work / "receipts"
    receipts.mkdir(parents=True, exist_ok=True)

    def save_stage(name: str, receipt: dict[str, Any]) -> None:
        _set_stage(loop_state, name, "completed", receipt=str(_stage_receipt(work, name)))
        loop_state["current_stage"] = name
        _save_run(run_path, loop_state)

    def begin_stage(name: str) -> None:
        _set_stage(loop_state, name, "running")
        loop_state["current_stage"] = name
        _save_run(run_path, loop_state)

    try:
        baseline_receipt_path = _stage_receipt(work, "baseline_eval")
        if _completed_stage(loop_state, "baseline_eval", baseline_receipt_path):
            baseline_receipt = _read_json(baseline_receipt_path)
            baseline_summary = _read_json(baseline_receipt["summary_path"])
            baseline_predictions = Path(baseline_receipt["predictions_path"])
        else:
            begin_stage("baseline_eval")
            baseline_dir = work / "baseline_eval"
            # In round 1 ``base_model`` is normally a served model id.  In
            # later rounds the handoff is the previous round's local full
            # checkpoint; deploy that exact artifact for baseline evaluation
            # instead of sending a filesystem path as an API model name.
            if Path(base_model).expanduser().exists():
                baseline_result = _evaluate_checkpoint(
                    checkpoint=base_model, output_dir=baseline_dir,
                    data_path=data_path, db_root=db_root, python=python,
                )
            else:
                baseline_result = evaluate_bird(
                    data_path=data_path, db_root=db_root, eval_url=eval_url, model=base_model,
                    output_dir=baseline_dir, python=python,
                )
            baseline_summary = baseline_result["summary"]
            baseline_predictions = Path(baseline_result["predictions_path"])
            baseline_receipt = _receipt(
                baseline_receipt_path, stage="baseline_eval",
                artifacts=[baseline_result["summary_path"], baseline_result["predictions_path"]],
                input_artifacts=[data_path],
                summary_path=baseline_result["summary_path"], predictions_path=baseline_result["predictions_path"],
                summary=baseline_summary,
            )
            save_stage("baseline_eval", baseline_receipt)

        analysis_receipt_path = _stage_receipt(work, "badcase_analysis")
        if _completed_stage(loop_state, "badcase_analysis", analysis_receipt_path):
            saved_analysis = _read_json(analysis_receipt_path)
            analysis_report = _read_json(saved_analysis["report_path"])
            analysis_report["report_path"] = saved_analysis["report_path"]
            badcase_receipt = _read_json(work / "analysis" / "badcase_receipt.json")
        else:
            begin_stage("badcase_analysis")
            analysis_dir = work / "analysis"
            analysis_report = analyze_badcases(
                baseline_predictions, analysis_dir,
                codex_base_url=codex_base_url, codex_model=codex_model,
                codex_api_key=codex_api_key, sample_size=sample_size,
            )
            badcase_receipt = _read_json(analysis_dir / "badcase_receipt.json")
            analysis_receipt = _receipt(
                analysis_receipt_path, stage="badcase_analysis",
                artifacts=[analysis_report["report_path"], badcase_receipt["all_failures"], badcase_receipt["analysis_sample"]],
                input_artifacts=[baseline_predictions],
                report_path=analysis_report["report_path"], analysis_sample=badcase_receipt["analysis_sample"],
                all_failures=badcase_receipt["all_failures"],
            )
            save_stage("badcase_analysis", analysis_receipt)

        acquisition_dir = work / "acquisition"
        acquisition_report_path = Path(acquisition_final_report).resolve() if acquisition_final_report else acquisition_dir / "final_report.json"
        acquisition_receipt_path = _stage_receipt(work, "acquisition")
        if _completed_stage(loop_state, "acquisition", acquisition_receipt_path):
            prior_acquisition = _read_json(acquisition_receipt_path)
            acquisition_report_path, acquisition_report = _acquisition_report(
                Path(str(prior_acquisition.get("final_report") or acquisition_dir)).resolve().parent
            )
        else:
            begin_stage("acquisition")
            if acquisition_final_report:
                acquisition_report_path, acquisition_report = _acquisition_report(Path(acquisition_final_report).resolve().parent)
            else:
                acquisition_report_path, acquisition_report = _wait_for_acquisition(
                    warehouse=root, run_dir=acquisition_dir,
                    analysis_report=Path(analysis_report["report_path"]), objective=objective,
                    keywords=keywords, target_datasets=target_datasets,
                    model=acquisition_model or codex_model,
                    provider_base_url=resolved_dataflow["base_url"],
                    provider_model=resolved_dataflow["model"],
                    provider_api_key=dataflow_api_key or codex_api_key,
                    timeout=acquisition_timeout, python=python,
                )
            normalized = _acquisition_normalized_paths(acquisition_report)
            acquisition_receipt = _receipt(
                acquisition_receipt_path, stage="acquisition",
                artifacts=[acquisition_report_path, *normalized],
                input_artifacts=[Path(analysis_report["report_path"])],
                final_report=str(acquisition_report_path), normalized_paths=[str(p) for p in normalized],
                provider=resolved_dataflow,
            )
            save_stage("acquisition", acquisition_receipt)

        ingest_receipt_path = _stage_receipt(work, "ingest_index")
        if _completed_stage(loop_state, "ingest_index", ingest_receipt_path):
            ingest_result = _read_json(ingest_receipt_path)
        else:
            begin_stage("ingest_index")
            normalized = _acquisition_normalized_paths(acquisition_report)
            ingest_result = ingest_external_sources(
                warehouse=root, normalized_dir=normalized[0].parent,
                final_report=acquisition_report_path, embed_base_url=embed_base_url,
                embed_model=embed_model, python=python,
            )
            ingest_result_path = Path(ingest_result.get("receipt_path") or (normalized[0].parent.parent / "ingest_index_receipt.json"))
            ingest_result = _receipt(
                ingest_receipt_path, stage="ingest_index", artifacts=[ingest_result_path, *normalized],
                input_artifacts=[acquisition_report_path],
                **ingest_result,
            )
            save_stage("ingest_index", ingest_result)

        recall_receipt_path = _stage_receipt(work, "recall")
        candidate_path = work / "external_recall_candidates.jsonl"
        if _completed_stage(loop_state, "recall", recall_receipt_path):
            recall_result = _read_json(recall_receipt_path)
            candidate_path = Path(recall_result["path"])
        else:
            begin_stage("recall")
            recall_result = run_recall(
                warehouse=root, badcases=badcase_receipt["all_failures"], output=candidate_path,
                embed_base_url=embed_base_url, embed_model=embed_model, python=python,
            )
            recall_result = _receipt(
                recall_receipt_path, stage="recall", artifacts=[candidate_path, recall_result["ranked_path"], candidate_path.with_suffix(".receipt.json")],
                input_artifacts=[Path(badcase_receipt["all_failures"]), Path(ingest_result["receipt_path"])],
                **recall_result,
            )
            save_stage("recall", recall_result)

        refine_receipt_path = _stage_receipt(work, "dataflow_refinement")
        if _completed_stage(loop_state, "dataflow_refinement", refine_receipt_path):
            refine_result = _read_json(refine_receipt_path)
            candidate_path = Path(refine_result["export_jsonl"])
        else:
            begin_stage("dataflow_refinement")
            refine = run_external_refinement(
                warehouse=root, candidates=candidate_path, work_dir=work / "refinement",
                model=codex_model,
                dataflow_base_url=resolved_dataflow["base_url"],
                dataflow_model=resolved_dataflow["model"],
                dataflow_api_key=dataflow_api_key or codex_api_key,
                python=python, chunk_size=chunk_size, resume=resume,
            )
            export_dir = Path(str((refine.get("export") or {}).get("out_dir") or (work / "refinement" / "external_sft_export")))
            export_jsonl = _find_export_jsonl(refine.get("export") or {}, export_dir)
            processed = Path(refine["processed"])
            recipe = Path(refine["recipe"])
            refine_result = _receipt(
                refine_receipt_path, stage="dataflow_refinement",
                artifacts=[processed, recipe, export_jsonl],
                input_artifacts=[candidate_path],
                processed=str(processed), recipe=str(recipe), export_jsonl=str(export_jsonl),
                export=refine.get("export"), dataflow=refine.get("dataflow"),
                provider=resolved_dataflow,
            )
            save_stage("dataflow_refinement", refine_result)
            candidate_path = Path(refine_result["export_jsonl"])

        training_receipt_path = _stage_receipt(work, "training")
        if _completed_stage(loop_state, "training", training_receipt_path):
            training_result = _read_json(training_receipt_path)
        else:
            begin_stage("training")
            if not train_template or not llamafactory_dir or not llamafactory_env:
                raise LoopError("training requires --train-template, --llamafactory-dir and --llamafactory-env")
            gpu_ids = [item.strip() for item in gpus.split(",") if item.strip()] if gpus else _select_free_gpus(2)
            if len(gpu_ids) != 2:
                raise LoopError(f"training requires exactly two GPUs, got {gpu_ids}")
            train_root = work / "training"
            trainer_state = {
                "task_id": f"{work.name}_trainer",
                "output_dir": str(train_root),
                "trainer": {
                    "train_framework": "llamafactory",
                    "train_stage": "sft",
                    "train_input_dataset_path": str(candidate_path.resolve()),
                    "train_input_model_name": base_model,
                    "train_input_task_description": "External-only DataFlow-refined BIRD Text2SQL SQL generation.",
                    "train_input_config_template_path": str(Path(train_template).resolve()),
                    "llamafactory_dir": str(Path(llamafactory_dir).resolve()),
                    "llamafactory_env_path": llamafactory_env,
                    "cuda_visible_devices": ",".join(gpu_ids),
                    "trainer_persistent_worker": True,
                },
            }
            trainer_result = run_autonomous_training(state=trainer_state, thread_id=trainer_state["task_id"])
            checkpoint = _find_checkpoint(trainer_result, train_root)
            if checkpoint is None:
                raise LoopError("Trainer completed without a discoverable checkpoint")
            checkpoint = _validate_full_checkpoint(checkpoint)
            prepared_receipt = train_root / "prepared_training_receipt.json"
            training_result = _receipt(
                training_receipt_path, stage="training",
                artifacts=[checkpoint, prepared_receipt], input_artifacts=[candidate_path],
                checkpoint=str(checkpoint), gpu_ids=gpu_ids,
                trainer_result=trainer_result,
            )
            save_stage("training", training_result)

        final_eval_receipt_path = _stage_receipt(work, "final_eval")
        if _completed_stage(loop_state, "final_eval", final_eval_receipt_path):
            final_result = _read_json(final_eval_receipt_path)
            comparison = _read_json(work / "comparison.json")
        else:
            begin_stage("final_eval")
            trainer_payload = training_result.get("trainer_result") if isinstance(training_result, dict) else {}
            if not isinstance(trainer_payload, dict):
                trainer_payload = {}
            # A completed unattended training stage normally yields a local
            # checkpoint, not a pre-registered serving model id.  Keep the
            # explicit served-id path for callers that already have one, but
            # automatically deploy and evaluate the exact checkpoint when a
            # filesystem path is supplied or when no served id was returned.
            discovered_checkpoint = str(training_result.get("checkpoint") or "")
            final_model_value = final_model or str(
                training_result.get("served_model")
                or trainer_payload.get("served_model")
                or trainer_payload.get("model_name")
                or discovered_checkpoint
                or ""
            )
            if not final_model_value:
                raise LoopError(
                    "final evaluation requires a served model id or a completed local checkpoint"
                )
            final_eval_dir = work / "final_eval"
            if Path(final_model_value).expanduser().exists():
                final_result_raw = _evaluate_checkpoint(
                    checkpoint=final_model_value, output_dir=final_eval_dir,
                    data_path=data_path, db_root=db_root, python=python,
                )
            else:
                final_result_raw = evaluate_bird(
                    data_path=data_path, db_root=db_root, eval_url=eval_url, model=final_model_value,
                    output_dir=final_eval_dir, python=python,
                )
            comparison = _write_comparison(work / "comparison.json", baseline=baseline_summary, final=final_result_raw["summary"])
            final_result = _receipt(
                final_eval_receipt_path, stage="final_eval",
                artifacts=[final_result_raw["summary_path"], final_result_raw["predictions_path"], work / "comparison.json"],
                input_artifacts=[data_path],
                summary=final_result_raw["summary"], summary_path=final_result_raw["summary_path"],
                predictions_path=final_result_raw["predictions_path"], comparison=str(work / "comparison.json"),
            )
            save_stage("final_eval", final_result)
        loop_state.update({"state": "completed", "current_stage": "final_eval", "comparison": comparison})
        _save_run(run_path, loop_state)
        return loop_state
    except Exception as exc:
        loop_state["state"] = "failed"
        loop_state.setdefault("errors", []).append({"stage": loop_state.get("current_stage"), "error": str(exc), "time": time.time()})
        _save_run(run_path, loop_state)
        if isinstance(exc, LoopError):
            raise
        raise LoopError(str(exc)) from exc


def run_multiround(
    *,
    run_root: str | Path,
    rounds: int,
    base_model: str,
    final_models: list[str],
    **loop_kwargs: Any,
) -> dict[str, Any]:
    """Run consecutive external-data iterations with explicit model handoff.

    A round is only considered complete after its final BIRD evaluation. The
    next round receives the prior round's trained checkpoint, while all lake,
    receipt, and badcase artifacts remain isolated under that round's folder.
    ``final_models`` may provide pre-served model ids; when omitted, each
    round deploys its own completed checkpoint for the real BIRD evaluation.
    """
    total = int(rounds)
    if total < 1:
        raise LoopError("multiround requires at least one round")
    # An explicit served id is useful when a caller already manages a model
    # service, but the autonomous lite loop must also work from the checkpoint
    # produced by its own training stage.  An empty list therefore means
    # "deploy each round's checkpoint for eval"; run_loop owns that lifecycle.
    if final_models and len(final_models) != total:
        raise LoopError(f"multiround requires one served final model per round; got {len(final_models)} for {total}")
    if not final_models:
        final_models = [""] * total
    root = Path(run_root).resolve()
    manifest_path = root / "multiround.json"
    resume_requested = bool(loop_kwargs.pop("resume", False))
    multiround_contract = {
        "run_root": str(root), "rounds": total, "base_model": str(base_model),
        "final_models": list(final_models),
    }
    multiround_contract_hash = _contract_digest(multiround_contract)
    if resume_requested and manifest_path.is_file():
        manifest = _read_json(manifest_path)
        recorded = manifest.get("input_contract")
        if not isinstance(recorded, dict) or manifest.get("input_contract_sha256") != _contract_digest(recorded):
            raise LoopError(f"resume requires a valid multiround input contract: {manifest_path}")
        if recorded != multiround_contract:
            mismatches = [key for key in sorted(set(recorded) | set(multiround_contract))
                          if recorded.get(key) != multiround_contract.get(key)]
            raise LoopError(f"multiround resume input contract differs: {mismatches}")
    elif resume_requested:
        raise LoopError(f"resume requested but multiround manifest is missing: {manifest_path}")
    elif manifest_path.is_file():
        raise LoopError(f"multiround directory already contains {manifest_path}; pass --resume to continue it")
    else:
        manifest = {
            "schema_version": 2, "state": "running", "rounds": [], "run_root": str(root),
            "input_contract": multiround_contract,
            "input_contract_sha256": multiround_contract_hash,
        }
    root.mkdir(parents=True, exist_ok=True)
    prior_run = ""
    current_model = base_model
    completed = {str(item.get("round_id")): item for item in manifest.get("rounds", []) if isinstance(item, dict)}
    for index in range(total):
        round_id = f"round-{index + 1}"
        round_dir = root / round_id
        if round_id in completed and completed[round_id].get("state") == "completed" and _round_is_complete(round_dir):
            prior_run = str(round_dir)
            training_receipt = _read_json(_stage_receipt(round_dir, "training"))
            current_model = str(training_receipt.get("checkpoint") or "")
            if not current_model or not Path(current_model).exists():
                raise LoopError(f"completed {round_id} has no usable training checkpoint for the next round")
            continue
        kwargs = dict(loop_kwargs)
        kwargs.pop("final_model", None)
        result = run_loop(
            run_dir=round_dir,
            base_model=current_model,
            final_model=final_models[index],
            round_id=round_id,
            parent_run=prior_run,
            resume=resume_requested or (round_dir / "run.json").is_file(),
            **kwargs,
        )
        record = {
            "round_id": round_id,
            "state": "completed",
            "run_dir": str(round_dir),
            "parent_run": prior_run,
            "base_model": current_model,
            "final_model": final_models[index],
            "comparison": result.get("comparison", {}),
        }
        manifest["rounds"] = [item for item in manifest.get("rounds", []) if item.get("round_id") != round_id] + [record]
        manifest["rounds"] = sorted(manifest["rounds"], key=lambda item: item.get("round_id", ""))
        manifest["updated_at"] = time.time()
        _write_json(manifest_path, manifest)
        prior_run = str(round_dir)
        training_receipt = _read_json(_stage_receipt(round_dir, "training"))
        current_model = str(training_receipt.get("checkpoint") or "")
        if index + 1 < total and (not current_model or not Path(current_model).exists()):
            raise LoopError(f"completed {round_id} has no usable training checkpoint for the next round")
    manifest["state"] = "completed"
    manifest["updated_at"] = time.time()
    _write_json(manifest_path, manifest)
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bird-text2sql-loop")
    parser.add_argument("run", choices=["run-loop", "run-multiround", "validate-candidates", "analyze-badcases", "ingest-external", "recall", "refine-external", "evaluate-bird"])
    parser.add_argument("--candidates", default="")
    parser.add_argument("--warehouse", default="")
    parser.add_argument("--work-dir", default="")
    parser.add_argument("--model", default="")
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--badcases", default="")
    parser.add_argument("--embed-base-url", default="")
    parser.add_argument("--embed-model", default="")
    parser.add_argument("--data-path", default="")
    parser.add_argument("--db-root", default="")
    parser.add_argument("--eval-url", default="")
    parser.add_argument("--codex-base-url", default=os.getenv("CODEX_BASE_URL", ""))
    parser.add_argument("--codex-api-key", default=os.getenv("CODEX_API_KEY", ""))
    parser.add_argument("--codex-model", default=os.getenv("CODEX_MODEL", "gpt-6-sol"))
    parser.add_argument("--dataflow-base-url", default=os.getenv("DATAFLOW_OPERATOR_API_URL", os.getenv("DF_API_URL", "")))
    parser.add_argument("--dataflow-api-key", default=os.getenv("DATAFLOW_OPERATOR_API_KEY", os.getenv("DF_API_KEY", "")))
    parser.add_argument("--dataflow-model", default=os.getenv("DATAFLOW_OPERATOR_MODEL", os.getenv("DF_MODEL_NAME", "")))
    parser.add_argument("--sample-size", type=int, default=150)
    parser.add_argument("--run-dir", default="")
    parser.add_argument("--base-model", default="")
    parser.add_argument("--trained-model", default="")
    parser.add_argument("--acquisition-model", default="")
    parser.add_argument("--acquisition-final-report", default="")
    parser.add_argument("--final-report", default="")
    parser.add_argument("--objective", default="BIRD Text2SQL external training data for failure subdomains")
    parser.add_argument("--keywords", default="Text2SQL schema linking joins aggregation filters SQLite SQL")
    parser.add_argument("--target-datasets", type=int, default=3)
    parser.add_argument("--acquisition-timeout", type=int, default=21600)
    parser.add_argument("--train-template", default="")
    parser.add_argument("--llamafactory-dir", default="")
    parser.add_argument("--llamafactory-env", default="")
    parser.add_argument("--gpus", default="")
    parser.add_argument("--final-model", default="")
    parser.add_argument("--chunk-size", type=int, default=10000)
    parser.add_argument("--trial-rows", type=int, default=60)
    parser.add_argument("--total-limit", type=int, default=6000)
    parser.add_argument("--round-id", default="")
    parser.add_argument("--parent-run", default="")
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--round-root", default="")
    parser.add_argument("--final-models", default="")
    args = parser.parse_args(argv)
    if args.run in {"run-loop", "run-multiround"}:
        required = {
            "--run-dir": args.run_dir if args.run == "run-loop" else (args.round_root or args.run_dir), "--warehouse": args.warehouse,
            "--data-path": args.data_path, "--db-root": args.db_root,
            "--eval-url": args.eval_url, "--base-model": args.base_model,
            "--codex-base-url": args.codex_base_url, "--codex-api-key": args.codex_api_key,
            "--embed-base-url": args.embed_base_url, "--embed-model": args.embed_model,
        }
        missing = [name for name, value in required.items() if not value]
        if missing:
            parser.error("run-loop requires " + ", ".join(missing))
        shared = dict(
            run_dir=args.run_dir, warehouse=args.warehouse, data_path=args.data_path,
            db_root=args.db_root, eval_url=args.eval_url, base_model=args.base_model,
            codex_model=args.codex_model, codex_base_url=args.codex_base_url,
            codex_api_key=args.codex_api_key, embed_base_url=args.embed_base_url,
            embed_model=args.embed_model, dataflow_base_url=args.dataflow_base_url,
            dataflow_model=args.dataflow_model, dataflow_api_key=args.dataflow_api_key,
            acquisition_model=args.acquisition_model,
            acquisition_final_report=args.acquisition_final_report or args.final_report or None,
            objective=args.objective, keywords=args.keywords, target_datasets=args.target_datasets,
            acquisition_timeout=args.acquisition_timeout, train_template=args.train_template,
            llamafactory_dir=args.llamafactory_dir, llamafactory_env=args.llamafactory_env,
            gpus=args.gpus, final_model=args.final_model or args.trained_model,
            python=args.python, sample_size=args.sample_size, chunk_size=args.chunk_size,
            resume=args.resume, round_id=args.round_id, parent_run=args.parent_run,
        )
        if args.run == "run-multiround":
            final_models = [item.strip() for item in args.final_models.split(",") if item.strip()]
            if not args.round_root:
                parser.error("run-multiround requires --round-root")
            if final_models and len(final_models) != args.rounds:
                parser.error("--final-models must contain exactly --rounds comma-separated served model ids")
            shared.pop("run_dir", None)
            shared.pop("base_model", None)
            result = run_multiround(
                run_root=args.round_root, rounds=args.rounds, base_model=args.base_model,
                final_models=final_models, **shared,
            )
        else:
            result = run_loop(**shared)
    elif args.run == "validate-candidates":
        if not args.candidates:
            parser.error("validate-candidates requires --candidates")
        result = validate_external_candidates(args.candidates)
    elif args.run == "analyze-badcases":
        if not args.candidates or not args.codex_base_url or not args.codex_api_key:
            parser.error("analyze-badcases requires --candidates <predictions.jsonl>, --codex-base-url and --codex-api-key")
        result = analyze_badcases(
            args.candidates,
            args.work_dir,
            codex_base_url=args.codex_base_url,
            codex_model=args.codex_model,
            codex_api_key=args.codex_api_key,
            sample_size=args.sample_size,
        )
    elif args.run == "recall":
        if not args.candidates or not args.warehouse or not args.badcases or not args.embed_base_url or not args.embed_model:
            parser.error("recall requires --badcases, --embed-base-url and --embed-model")
        result = run_recall(warehouse=args.warehouse, badcases=args.badcases, output=args.candidates,
                            embed_base_url=args.embed_base_url, embed_model=args.embed_model, python=args.python,
                            total_limit=args.total_limit)
    elif args.run == "ingest-external":
        if not args.candidates or not args.warehouse or not args.final_report or not args.embed_base_url or not args.embed_model:
            parser.error("ingest-external requires --candidates, --warehouse, --final-report, --embed-base-url and --embed-model")
        result = ingest_external_sources(warehouse=args.warehouse, normalized_dir=args.candidates,
                                         final_report=args.final_report,
                                         embed_base_url=args.embed_base_url, embed_model=args.embed_model,
                                         python=args.python)
    elif args.run == "evaluate-bird":
        if not args.data_path or not args.db_root or not args.eval_url or not args.model:
            parser.error("evaluate-bird requires --data-path, --db-root, --eval-url and --model")
        result = evaluate_bird(data_path=args.data_path, db_root=args.db_root, eval_url=args.eval_url,
                               model=args.model, output_dir=args.work_dir or args.run_dir, python=args.python)
    else:
        if not args.candidates or not args.warehouse or not args.work_dir or not args.model:
            parser.error("--model is required for refine-external")
        result = run_external_refinement(warehouse=args.warehouse, candidates=args.candidates,
                                         work_dir=args.work_dir, model=args.model,
                                         dataflow_base_url=args.dataflow_base_url,
                                         dataflow_model=args.dataflow_model,
                                         dataflow_api_key=args.dataflow_api_key,
                                         python=args.python, trial_rows=args.trial_rows,
                                         chunk_size=args.chunk_size,
                                         resume=args.resume)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
