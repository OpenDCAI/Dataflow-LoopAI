"""Isolated BIRD EX worker, matching the official SQLite/set comparison.

Adapted from AlibabaResearch/DAMO-ConvAI, commit
dec31ae335d7a5168ee17d5cc40c105e0da66d4e, bird/llm/src/evaluation.py,
execute_sql. The original file's SHA256 is
2f591e559dc2d97e5b35d5b656e80b0c2edf968f0bb5a78ddfd1d88b4bbbc472.

Prediction and gold run on the same connection. Raw fetchall tuples enter set
comparison directly: no rounding, byte decoding, row cap, or sorting. A parent
process applies one wall-clock timeout to this entire worker.
"""
from __future__ import annotations

import json
import sqlite3
import sys


def execute_pair(predicted_sql: str, ground_truth: str, db_path: str) -> dict:
    conn = None
    phase = "prediction"
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute(predicted_sql)
        predicted_res = cursor.fetchall()
        phase = "gold"
        cursor.execute(ground_truth)
        ground_truth_res = cursor.fetchall()
        return {"execution_correct": set(predicted_res) == set(ground_truth_res),
                "prediction_error": None, "gold_error": None}
    except Exception as exc:
        return {"execution_correct": False,
                "prediction_error": f"{type(exc).__name__}: {exc}" if phase == "prediction" else None,
                "gold_error": f"{type(exc).__name__}: {exc}" if phase == "gold" else None}
    finally:
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    request = json.load(sys.stdin)
    print(json.dumps(execute_pair(request["prediction"], request["gold"], request["database"])))
