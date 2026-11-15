"""Regression cases that distinguish official BIRD EX from old local scoring."""
import json
import sqlite3
import time
from collections import Counter

import pytest

from loopai.skills.Judger import bird_text2sql as bird
from loopai.skills.Judger.bird_sql_worker import execute_pair


@pytest.fixture
def database(tmp_path):
    directory = tmp_path / "db"
    directory.mkdir()
    path = directory / "db.sqlite"
    with sqlite3.connect(path) as conn:
        conn.executescript("CREATE TABLE t(x); INSERT INTO t VALUES(1),(1),(2);")
    return tmp_path, path


@pytest.mark.parametrize("prediction,gold,correct", [
    ("SELECT x FROM t", "SELECT DISTINCT x FROM t", True),
    ("SELECT x FROM t ORDER BY x DESC", "SELECT x FROM t ORDER BY x", True),
    ("SELECT 1.0000001", "SELECT 1.0000002", False),
    ("SELECT X'61'", "SELECT 'a'", False),
    ("SELECT X'FF'", "SELECT X'FE'", False),
    ("SELECT 1,2", "SELECT 2,1", False),
    ("SELECT NULL", "SELECT NULL", True),
    ("SELECT 1 WHERE 0", "SELECT 2 WHERE 0", True),
    ("SELECT 1", "SELECT 1.0", True),
])
def test_raw_sqlite_set_semantics(database, prediction, gold, correct):
    root, path = database
    result = bird._execute_pair(root, "db", prediction, gold)
    assert result == {"execution_correct": correct, "prediction_error": None, "gold_error": None}
    assert execute_pair(prediction, gold, str(path)) == result


@pytest.mark.parametrize("prediction,gold,error_key", [
    ("SELECT missing FROM t", "SELECT x FROM t", "prediction_error"),
    ("SELECT x FROM t", "SELECT missing FROM t", "gold_error"),
])
def test_sql_failure_is_incorrect(database, prediction, gold, error_key):
    root, _ = database
    result = bird._execute_pair(root, "db", prediction, gold)
    assert result["execution_correct"] is False
    assert "OperationalError" in result[error_key]


def test_official_path_has_no_legacy_row_limit(database, monkeypatch):
    root, _ = database
    monkeypatch.setenv("BIRD_SQL_MAX_ROWS", "1")
    assert bird._execute_pair(root, "db", "SELECT x FROM t", "SELECT DISTINCT x FROM t")["execution_correct"]


@pytest.mark.parametrize("slow_phase", ["prediction", "gold"])
def test_timeout_bounds_whole_pair_and_reaps_worker(database, monkeypatch, slow_phase):
    root, _ = database
    monkeypatch.setenv("BIRD_SQL_TIMEOUT_SECONDS", "0.15")
    slow = ("WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM n) "
            "SELECT sum(x) FROM n")
    start = time.monotonic()
    result = bird._execute_pair(root, "db", slow if slow_phase == "prediction" else "SELECT 1",
                                slow if slow_phase == "gold" else "SELECT 1")
    assert result["execution_correct"] is False
    assert result["execution_timeout"] is True
    assert time.monotonic() - start < 3


def test_pair_gets_one_budget_for_both_queries(database, monkeypatch):
    root, _ = database
    calls = []

    def run(*args, **kwargs):
        calls.append(kwargs)
        request = json.loads(kwargs["input"])
        assert request["prediction"] == "SELECT 1"
        assert request["gold"] == "SELECT 2"
        assert kwargs["timeout"] == 30.0
        from types import SimpleNamespace
        return SimpleNamespace(stdout=json.dumps({"execution_correct": False,
                                                  "prediction_error": None, "gold_error": None}))

    monkeypatch.delenv("BIRD_SQL_TIMEOUT_SECONDS", raising=False)
    monkeypatch.setattr(bird.subprocess, "run", run)
    bird._execute_pair(root, "db", "SELECT 1", "SELECT 2")
    assert len(calls) == 1


def test_same_connection_matches_official_query_order(database):
    _, path = database
    # A temporary table is connection-local; a second connection cannot query it.
    result = execute_pair("CREATE TEMP TABLE scratch(x)", "SELECT x FROM scratch", str(path))
    assert result["execution_correct"] is True


def test_existing_private_helpers_keep_historical_semantics(database):
    root, _ = database
    result, error = bird._execute(root, "db", "SELECT x FROM t")
    assert result == Counter({(1,): 2, (2,): 1}) and error is None
    assert bird._value(1.0000001) == 1.0
    assert bird._value(b"a") == "a"


def test_evaluate_uses_official_path_and_records_protocol(database, tmp_path, monkeypatch):
    root, _ = database
    data = root / "dev.json"
    rows = [{"db_id": "db", "question": "duplicates", "evidence": "", "SQL": "SELECT DISTINCT x FROM t",
             "prompt": "duplicates"},
            {"db_id": "db", "question": "precision", "evidence": "", "SQL": "SELECT 1.0000002",
             "prompt": "precision"}]
    data.write_text(json.dumps(rows))
    monkeypatch.setattr(bird, "_request", lambda url, model, prompt, timeout:
                        "SELECT x FROM t" if prompt == "duplicates" else "SELECT 1.0000001")
    monkeypatch.setattr(bird, "_execute", lambda *args: pytest.fail("legacy scorer used"))
    monkeypatch.setattr(bird, "_value", lambda *args: pytest.fail("legacy normalization used"))
    monkeypatch.delenv("BIRD_SQL_TIMEOUT_SECONDS", raising=False)
    report = bird.evaluate(data_path=data, db_root=root, url="unused", model="fixture",
                           output_dir=root / "result", workers=2)
    assert report["execution_correct"] == 1 and report["execution_accuracy"] == .5
    assert report["execution_policy"]["timeout_seconds"] == 30.0
    assert report["execution_policy"]["result_row_limit"] is None
    assert report["execution_policy"]["value_normalization"] is None
    assert report["scorer_provenance"]["commit"] == "dec31ae335d7a5168ee17d5cc40c105e0da66d4e"
