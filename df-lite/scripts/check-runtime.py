"""Verify the local DF Lite runtime without model downloads or training."""
import asyncio
import importlib
import importlib.metadata
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
assert Path(sys.prefix).resolve() == root / '.runtime/venv', sys.prefix
assert Path(tempfile.gettempdir()).resolve().is_relative_to(root / '.runtime')
modules = [
    'loopai', 'mcp', 'datasets', 'pyarrow', 'numpy', 'pandas', 'openai',
    'pymysql', 'torch', 'transformers', 'accelerate', 'peft', 'trl',
    'deepspeed', 'llamafactory', 'sentence_transformers', 'vllm',
    'loopai.skills.Judger.bird_text2sql',
]
loaded = {}
for name in modules:
    module = importlib.import_module(name)
    loaded[name] = str(getattr(module, '__file__', 'namespace'))
assert Path(loaded['loopai']).resolve().is_relative_to(root / 'loopai')

from dataflow.operators.text2sql import (
    SQLGenerator, SQLExecutabilityFilter, Text2SQLQuestionGenerator,
    Text2SQLCorrespondenceFilter,
)
from dataflow.utils.text2sql.database_connector.sqlite_connector import SQLiteConnector
from loopai.mcp.server import create_server

with tempfile.TemporaryDirectory(prefix='runtime-check-') as directory:
    path = Path(directory) / 'smoke.sqlite'
    with sqlite3.connect(path) as connection:
        connection.execute('CREATE TABLE sample (value INTEGER)')
        connection.executemany('INSERT INTO sample VALUES (?)', [(2,), (3,)])
    connector = SQLiteConnector()
    connection = connector.connect({'path': str(path)})
    result = connector.execute_query(connection, 'SELECT SUM(value) AS total FROM sample')
    assert result.success and result.data == [{'total': 5}], result
    rejected = connector.execute_query(connection, 'DELETE FROM sample')
    assert not rejected.success, 'SQLite connector allowed a write'
    connection.close()
    server = create_server(Path(directory) / 'jobs')
    tool_count = len(asyncio.run(server.list_tools()))
    assert tool_count == 29, tool_count

report = {
    'ok': True, 'python': sys.version, 'prefix': sys.prefix,
    'tempdir': tempfile.gettempdir(), 'mcp_tools': tool_count,
    'native_text2sql_operators': [cls.__name__ for cls in (
        SQLGenerator, SQLExecutabilityFilter, Text2SQLQuestionGenerator,
        Text2SQLCorrespondenceFilter,
    )],
    'sqlite_execution': True, 'sqlite_writes_rejected': True,
    'modules': loaded,
}
target = root / '.runtime/logs/runtime-check.json'
target.write_text(json.dumps(report, indent=2))
print(json.dumps(report, indent=2))
