"""Dependency-light BIRD Text2SQL evaluator used by the lite Judger.

The evaluator intentionally owns only benchmark mechanics: schema loading,
HTTP generation, SQLite execution and result-set comparison. Model serving is
external and must be supplied as an OpenAI-compatible endpoint.
"""
from __future__ import annotations

import concurrent.futures
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import urllib.request
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Any


OFFICIAL_SCORER = {
    "repository": "https://github.com/AlibabaResearch/DAMO-ConvAI",
    "commit": "dec31ae335d7a5168ee17d5cc40c105e0da66d4e",
    "path": "bird/llm/src/evaluation.py",
    "url": "https://raw.githubusercontent.com/AlibabaResearch/DAMO-ConvAI/dec31ae335d7a5168ee17d5cc40c105e0da66d4e/bird/llm/src/evaluation.py",
    "source_sha256": "2f591e559dc2d97e5b35d5b656e80b0c2edf968f0bb5a78ddfd1d88b4bbbc472",
    "comparison": "set(raw SQLite fetchall tuples); no value normalization",
}


@lru_cache(maxsize=256)
def _schema(db_root: str, db_id: str) -> str:
    root = Path(db_root)
    matches = list(root.glob(f"{db_id}/*.sqlite"))
    if not matches:
        raise FileNotFoundError(f"BIRD database not found: {db_id}")
    with sqlite3.connect(str(matches[0])) as conn:
        tables = conn.execute(
            "select name, sql from sqlite_master "
            "where type='table' and name not like 'sqlite_%'"
        ).fetchall()
    return "\n\n".join(f"{sql};" for _, sql in tables if sql)


def _sql_text(value: str) -> str:
    """Extract the executable SQL from reasoning, answer tags, or fences."""
    text = "" if value is None else str(value).strip()
    # Qwen can be stopped immediately before a closing fence.  Accept an
    # unterminated fence as well, otherwise the prose before it is parsed as
    # SQL and produces misleading SQLite syntax errors.
    blocks = re.findall(r"```(?:sql|sqlite)?\s*(.*?)(?:```|$)", text, flags=re.I | re.S)
    if blocks:
        text = max(blocks, key=len)
    else:
        answer = re.search(r"<answer>(.*?)(?:</answer>|$)", text, flags=re.I | re.S)
        if answer:
            text = answer.group(1)
        else:
            think_end = re.search(r"</think>", text, flags=re.I)
            if think_end:
                text = text[think_end.end():]
    text = re.sub(r"^\s*(?:sql|query|answer)\s*:\s*", "", text, flags=re.I)
    # Require the statement keyword at a line boundary.  A bare word match
    # can select prose such as "select the table" from a reasoning trace.
    match = re.search(r"(?im)^\s*(?:select|with)\b", text)
    if not match:
        match = re.search(r"(?i)\b(?:select|with)\b", text)
    if match:
        text = text[match.start():]
    if ";" in text:
        text = text.split(";", 1)[0] + ";"
    else:
        lines = []
        for line in text.splitlines():
            if re.match(r"^\s*(?:therefore|thus|explanation|reasoning|the answer|this query)", line, flags=re.I):
                break
            lines.append(line)
        text = "\n".join(lines)
    return text.strip().strip("`").strip()


def _normalized_sql(value: str) -> str:
    text = _sql_text(value).lower().replace("\r", " ").replace("\n", " ")
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\s*([(),])\s*", r"\1", text)
    return re.sub(r"\s*;\s*$", "", text).strip()


def _value(value: Any) -> Any:
    """Legacy normalization for historical standalone scripts, not BIRD EX.

    Existing experiment workers import this helper along with cached rounded
    gold results. Keep it stable so their historical protocol does not change.
    New evaluation uses the isolated raw-row official scorer below.
    """
    if isinstance(value, float):
        return round(value, 6)
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


def _prompt_rows(data_path: Path) -> tuple[dict[tuple[str, str], str], dict[int, str]]:
    """Load the canonical Text2SQL-Flow BIRD prompts when available."""
    # The evaluation JSON is commonly supplied through
    # ``data/bird/dev_20240627/dev.json`` (sometimes via symlinks), while the
    # canonical prompt file lives at the repository-level ``data/dev_bird.json``.
    # Search ancestors instead of assuming a fixed number of parent levels.
    candidates: list[Path] = []
    for ancestor in (data_path.parent, *data_path.parents):
        candidates.extend((ancestor / "dev_bird.json", ancestor / "data" / "dev_bird.json"))
    seen: set[Path] = set()
    for candidate in candidates:
        candidate = candidate.resolve()
        if candidate in seen:
            continue
        seen.add(candidate)
        if not candidate.is_file() or candidate.resolve() == data_path.resolve():
            continue
        try:
            rows = json.loads(candidate.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(rows, list):
            continue
        keyed_rows: dict[tuple[str, str], list[str]] = {}
        for row in rows:
            if isinstance(row, dict) and row.get("prompt"):
                key = (str(row.get("db_id") or ""), str(row.get("question") or ""))
                keyed_rows.setdefault(key, []).append(str(row["prompt"]))
        # A repeated question can carry different evidence. Such keys are
        # ambiguous and must use the canonical row index below.
        keyed = {key: values[0] for key, values in keyed_rows.items() if len(values) == 1}
        indexed = {index: str(row["prompt"]) for index, row in enumerate(rows)
                   if isinstance(row, dict) and row.get("prompt")}
        if keyed or indexed:
            return keyed, indexed
    return {}, {}


def _build_prompt(row: dict[str, Any], index: int, db_root: Path,
                  prompt_keyed: dict[tuple[str, str], str], prompt_indexed: dict[int, str]) -> tuple[str, str]:
    prompt = row.get("prompt")
    if prompt:
        return str(prompt), "dataset_row"
    key = (str(row.get("db_id") or ""), str(row.get("question") or ""))
    if key in prompt_keyed:
        return prompt_keyed[key], "text2sql_flow_dev_bird"
    if index in prompt_indexed:
        return prompt_indexed[index], "text2sql_flow_dev_bird_index"
    schema = _schema(str(db_root), str(row["db_id"]))
    return (
        f"Database schema:\n{schema}\n\nQuestion: {row['question']}\n"
        f"Evidence: {row.get('evidence', '')}\n\n"
        "Return exactly one executable SQLite SQL statement and nothing else.",
        "ddl_fallback",
    )


def _request(url: str, model: str, prompt: str, timeout: int) -> str:
    # Text2SQL-Flow's infer.py sends one user message through the model's own
    # chat template. Do not add a system message, stop sequence, or forced
    # no-think setting unless the caller explicitly requests one.
    try:
        max_tokens = max(1, int(os.getenv("BIRD_EVAL_MAX_TOKENS", "16384")))
    except ValueError:
        max_tokens = 16384
    try:
        top_p = float(os.getenv("BIRD_EVAL_TOP_P", "1"))
    except ValueError:
        top_p = 1.0
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0,
        "top_p": top_p,
        "max_tokens": max_tokens,
    }
    stop = os.getenv("BIRD_EVAL_STOP")
    stop_values = [item.strip() for item in stop.split(",") if item.strip()] if stop else []
    if stop_values:
        body["stop"] = stop_values
    thinking = os.getenv("BIRD_EVAL_ENABLE_THINKING")
    if thinking is not None and thinking.strip():
        body["chat_template_kwargs"] = {
            "enable_thinking": thinking.strip().lower() in {"1", "true", "yes", "on"}
        }
    body = json.dumps(body).encode()
    request = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.load(response)
    return str(payload["choices"][0]["message"].get("content", "") or "")


def _execute(db_root: Path, db_id: str, sql: str) -> tuple[Counter | None, str | None]:
    """Legacy single-query helper; evaluate() does not use this scoring path.

    Retained with its original return type and normalization for existing
    callers. Use _execute_pair for official BIRD EX scoring.
    """
    if not sql:
        return None, "empty_sql"
    matches = list(db_root.glob(f"{db_id}/*.sqlite"))
    if not matches:
        return None, "database_not_found"
    try:
        with sqlite3.connect(str(matches[0]), timeout=30) as conn:
            # Model-generated SQL can contain an accidental Cartesian product
            # or an unbounded scan. SQLite otherwise has no wall-clock limit
            # while stepping the statement, which can stall the whole worker.
            try:
                timeout_seconds = max(1.0, float(os.getenv("BIRD_SQL_TIMEOUT_SECONDS", "30")))
            except ValueError:
                timeout_seconds = 30.0
            deadline = time.monotonic() + timeout_seconds
            conn.set_progress_handler(
                lambda: 1 if time.monotonic() >= deadline else 0,
                10_000,
            )
            try:
                max_rows = max(1, int(os.getenv("BIRD_SQL_MAX_ROWS", "100000")))
            except ValueError:
                max_rows = 100000
            cursor = conn.execute(sql)
            rows = []
            while True:
                batch = cursor.fetchmany(2048)
                if not batch:
                    break
                rows.extend(tuple(_value(value) for value in row) for row in batch)
                if len(rows) > max_rows:
                    return None, "result_too_large"
            return Counter(rows), None
    except Exception as exc:  # SQLite errors are part of the report.
        return None, f"{type(exc).__name__}: {exc}"


def _sql_timeout_seconds() -> float:
    try:
        value = float(os.getenv("BIRD_SQL_TIMEOUT_SECONDS", "30"))
        return value if 0 < value < float("inf") else 30.0
    except ValueError:
        return 30.0


def _execute_pair(db_root: Path, db_id: str, prediction: str, gold: str,
                  *, timeout_seconds: float | None = None) -> dict[str, Any]:
    """Run official EX mechanics under one bounded prediction+gold budget.

    Unlike the legacy helper, there is no BIRD_SQL_MAX_ROWS cap or _value
    transformation. A subprocess provides a hard wall-clock timeout even if
    SQLite or Python result conversion blocks. Its startup is also budgeted,
    a small conservative difference from upstream's func_timeout thread.
    """
    database = db_root / db_id / f"{db_id}.sqlite"
    if not database.is_file():
        return {"execution_correct": False, "prediction_error": "database_not_found",
                "gold_error": "database_not_found"}
    budget = _sql_timeout_seconds() if timeout_seconds is None else timeout_seconds
    payload = json.dumps({"prediction": prediction, "gold": gold, "database": str(database)})
    try:
        completed = subprocess.run(
            [sys.executable, str(Path(__file__).with_name("bird_sql_worker.py"))],
            input=payload, capture_output=True, text=True, timeout=budget, check=True,
        )
        return json.loads(completed.stdout)
    except subprocess.TimeoutExpired:
        return {"execution_correct": False, "prediction_error": "timeout",
                "gold_error": None, "execution_timeout": True}
    except (subprocess.SubprocessError, ValueError, OSError) as exc:
        return {"execution_correct": False, "prediction_error": f"scoring_worker_error: {exc}",
                "gold_error": None}


def evaluate(
    *,
    data_path: str | Path,
    db_root: str | Path,
    url: str,
    model: str,
    output_dir: str | Path,
    workers: int = 16,
    timeout: int = 300,
) -> dict[str, Any]:
    data_path = Path(data_path)
    data = json.loads(data_path.read_text(encoding="utf-8"))
    if not isinstance(data, list) or not data:
        raise ValueError(f"BIRD data must be a non-empty JSON list: {data_path}")
    db_root = Path(db_root)
    try:
        timeout = max(1, int(os.getenv("BIRD_EVAL_REQUEST_TIMEOUT", str(timeout))))
    except ValueError:
        timeout = max(1, timeout)
    stop_env = os.getenv("BIRD_EVAL_STOP")
    stop_values = [item.strip() for item in stop_env.split(",") if item.strip()] if stop_env else []
    prompt_keyed, prompt_indexed = _prompt_rows(data_path)
    sql_timeout_seconds = _sql_timeout_seconds()
    rows: list[dict[str, Any]] = []

    def ask(item: tuple[int, dict[str, Any]]) -> dict[str, Any]:
        index, row = item
        prompt_source = "unavailable"
        try:
            prompt, prompt_source = _build_prompt(row, index, db_root, prompt_keyed, prompt_indexed)
            raw_prediction = _request(url, model, prompt, timeout)
            prediction = _sql_text(raw_prediction)
            request_error = None
        except Exception as exc:
            raw_prediction = ""
            prediction, request_error = "", f"{type(exc).__name__}: {exc}"
        verdict = _execute_pair(db_root, row["db_id"], prediction, row["SQL"],
                                timeout_seconds=sql_timeout_seconds)
        return {
            **row,
            "prediction": prediction,
            "raw_prediction": raw_prediction,
            "prompt_source": prompt_source,
            "request_error": request_error,
            **verdict,
            "exact_correct": bool(_normalized_sql(row["SQL"])) and _normalized_sql(row["SQL"]) == _normalized_sql(prediction),
        }

    try:
        workers = max(1, int(os.getenv("BIRD_EVAL_WORKERS", str(workers))))
    except ValueError:
        workers = max(1, workers)
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(ask, enumerate(data)))
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    predictions = out / "predictions.jsonl"
    predictions.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8"
    )
    summary = {
        "model": model,
        "url": url,
        "rows": len(rows),
        "execution_correct": sum(bool(row["execution_correct"]) for row in rows),
        "execution_accuracy": sum(bool(row["execution_correct"]) for row in rows) / len(rows),
        "exact_correct": sum(bool(row["exact_correct"]) for row in rows),
        "exact_accuracy": sum(bool(row["exact_correct"]) for row in rows) / len(rows),
        "request_errors": sum(bool(row["request_error"]) for row in rows),
        "prediction_errors": sum(bool(row["prediction_error"]) for row in rows),
        "gold_errors": sum(bool(row["gold_error"]) for row in rows),
        "execution_timeouts": sum(bool(row.get("execution_timeout")) for row in rows),
        "prompt_sources": {source: sum(row.get("prompt_source") == source for row in rows)
                           for source in sorted({row.get("prompt_source") for row in rows})},
        "predictions_path": str(predictions.resolve()),
        "decoding": {"max_tokens": max(1, int(os.getenv("BIRD_EVAL_MAX_TOKENS", "16384"))),
                     "temperature": 0,
                     "top_p": float(os.getenv("BIRD_EVAL_TOP_P", "1")),
                     "enable_thinking": os.getenv("BIRD_EVAL_ENABLE_THINKING") or "model_default",
                     "stop": stop_values},
        "max_model_len": int(os.getenv("BIRD_EVAL_MAX_MODEL_LEN", "32768")),
        "scorer": "BIRD official EX: raw SQLite result set equality",
        "scorer_provenance": OFFICIAL_SCORER,
        "execution_policy": {
            "timeout_seconds": sql_timeout_seconds,
            "timeout_scope": "prediction + gold + set comparison in one worker (including subprocess startup)",
            "timeout_implementation": "subprocess.run timeout; kill and reap on expiry",
            "result_row_limit": None,
            "value_normalization": None,
            "shared_connection": True,
        },
    }
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


__all__ = ["evaluate"]
