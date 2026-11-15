from __future__ import annotations

import collections
import json
import math
import re
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import sqlglot
from sqlglot import exp
from dataflow.core import OperatorABC


def query_tree(sql):
    statements = sqlglot.parse(sql, read='sqlite')
    if len(statements) != 1 or not isinstance(statements[0], exp.Query):
        raise ValueError('Expected exactly one SELECT/WITH query')
    if any(statements[0].find(t) for t in (exp.Insert, exp.Update, exp.Delete, exp.Create,
                                          exp.Drop, exp.Command, exp.Into)):
        raise ValueError('Non-read-only query')
    return statements[0]


def extract_sql(answer):
    # Never extract a draft SQL block from inside the native reasoning.
    if not isinstance(answer, str) or answer.count('<think>') != 1 or answer.count('</think>') != 1:
        raise ValueError('Missing or malformed complete native CoT')
    match = re.fullmatch(r'<think>([\s\S]+?)</think>([\s\S]+)', answer)
    if not match or not match[1].strip():
        raise ValueError('Empty native CoT')
    final = match[2].strip()
    if '```' in final:
        blocks = re.findall(r'```sql[ \t]*\r?\n([\s\S]*?)\r?\n```', final, re.I)
        if len(blocks) != 1:
            raise ValueError('Expected one unambiguous final SQL block')
        # Native explanatory text is retained in answer, while only SQL enters execution.
        final = blocks[0].strip()
    query_tree(final)
    return final


def execute(database, sql, *, extension=None, timeout=10, max_rows=50000):
    tree = query_tree(sql)
    conn = sqlite3.connect(Path(database).resolve().as_uri() + '?mode=ro', uri=True, timeout=1)
    try:
        if extension:
            conn.enable_load_extension(True)
            conn.load_extension(str(Path(extension).resolve()))
            conn.enable_load_extension(False)
        conn.execute('PRAGMA query_only=ON')
        denied = {getattr(sqlite3, key) for key in (
            'SQLITE_INSERT', 'SQLITE_UPDATE', 'SQLITE_DELETE', 'SQLITE_ATTACH', 'SQLITE_DETACH',
            'SQLITE_PRAGMA', 'SQLITE_CREATE_TABLE', 'SQLITE_DROP_TABLE', 'SQLITE_ALTER_TABLE',
            'SQLITE_CREATE_VTABLE', 'SQLITE_DROP_VTABLE', 'SQLITE_TRANSACTION')}

        def authorize(action, arg1, arg2, db, trigger):
            if action in denied or action == sqlite3.SQLITE_FUNCTION and str(arg2).lower() in (
                'load_extension', 'writefile', 'readfile', 'eval', 'edit', 'fts3_tokenizer'):
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        conn.set_authorizer(authorize)
        deadline = time.monotonic() + timeout
        conn.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
        cursor = conn.execute(sql)
        width = len(cursor.description or [])
        rows = cursor.fetchmany(max_rows + 1)
        if len(rows) > max_rows:
            raise ValueError(f'Result exceeds complete-comparison row limit {max_rows}')
        return {'rows': rows, 'width': width, 'ordered': bool(tree.args.get('order'))}
    finally:
        conn.close()


def equivalent(candidate, reference, *, abs_tol=1e-8, rel_tol=1e-8):
    """Compare full results, preserving multiplicity, projection order and gold ORDER BY."""
    if candidate['width'] != reference['width'] or len(candidate['rows']) != len(reference['rows']):
        return False
    left, right = candidate['rows'], reference['rows']

    def key(row):
        return tuple(('null', '') if x is None else ('number', x) if isinstance(x, (float, int))
                     else (type(x).__name__, x) for x in row)

    if not reference['ordered']:
        if collections.Counter(left) == collections.Counter(right):
            return True
        # Sorting may conservatively reject ambiguous near-ties; it cannot accept different bags
        # without comparing every cell. No row/column set conversion or numeric rounding.
        left, right = sorted(left, key=key), sorted(right, key=key)

    def cell(a, b):
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            if isinstance(a, int) or isinstance(b, int):
                return a == b
            return a == b or (math.isfinite(a) and math.isfinite(b) and
                             math.isclose(a, b, rel_tol=rel_tol, abs_tol=abs_tol))
        return type(a) is type(b) and a == b

    return all(all(cell(a, b) for a, b in zip(x, y)) for x, y in zip(left, right))


class SQLAnswerExtractionOperator(OperatorABC):
    """Task-specific DataFlow operator. Does not edit the native answer."""
    def run(self, storage, input_key='answer', output_key='generated_sql'):
        frame = storage.read('dataframe').copy()
        sqls, errors = [], []
        for answer in frame[input_key]:
            try:
                sqls.append(extract_sql(answer))
                errors.append('')
            except Exception as exc:
                sqls.append('')
                errors.append(str(exc))
        frame[output_key], frame['extraction_error'] = sqls, errors
        storage.write(frame)


class SQLExecutionEquivalenceFilter(OperatorABC):
    """Task-specific DataFlow operator with inspectable execution verdicts."""
    def __init__(self, *, extension=None, timeout=10, max_rows=50000):
        self.options = dict(extension=extension, timeout=timeout, max_rows=max_rows)
        self.verdicts = []

    def check(self, row):
        verdict = dict(id=row['id'], source=row['source'], executable=False, equivalent=False,
                       reference_errors=[], generated_sql=row.get('generated_sql', ''))
        if row.get('extraction_error'):
            return dict(verdict, reason='answer_format', detail=row['extraction_error'])
        options = dict(self.options)
        if row['source'] != 'spatial':
            options['extension'] = None
        try:
            result = execute(row['database_path'], row['generated_sql'], **options)
            verdict.update(executable=True, candidate_rows=len(result['rows']), candidate_columns=result['width'])
        except Exception as exc:
            return dict(verdict, reason='candidate_execution', detail=str(exc))
        if not result['rows']:
            return dict(verdict, reason='empty_result_no_evidence')
        valid_references = 0
        matched = []
        for index, sql in enumerate(row['reference_sql']):
            try:
                reference = execute(row['database_path'], sql, **options)
                # Reconstructed SQaLe databases must also agree with the publisher's stored
                # result (up to 50 rows). Comparing two queries on a broken reconstruction
                # alone could otherwise certify a false match.
                if row['source'] == 'sqale':
                    stored = row['metadata'].get('original_execution_result')
                    stored = json.loads(stored) if isinstance(stored, str) else stored
                    if not isinstance(stored, list):
                        raise ValueError('Missing publisher execution result')
                    expected = [tuple(r) for r in stored]
                    if len(expected) < 50:
                        published = dict(rows=expected, width=reference['width'], ordered=reference['ordered'])
                        if not equivalent(reference, published):
                            raise ValueError('Reconstructed gold result differs from publisher result')
                    else:
                        actual_bag, expected_bag = collections.Counter(reference['rows']), collections.Counter(expected)
                        if expected_bag - actual_bag:
                            # Conservative for rounded float prefixes; never accept incomplete restoration.
                            raise ValueError('Publisher result prefix absent from reconstructed gold result')
                valid_references += 1
                if result['rows'] and equivalent(result, reference):
                    matched.append(index)
            except Exception as exc:
                verdict['reference_errors'].append(dict(index=index, error=str(exc)))
        verdict.update(valid_references=valid_references, matched_reference_indices=matched,
                       equivalent=bool(matched), reason='accepted' if matched else
                       'result_mismatch' if valid_references else 'reference_execution')
        return verdict

    def run(self, storage):
        frame = storage.read('dataframe')
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.verdicts = list(pool.map(self.check, frame.to_dict('records')))
        storage.write(frame.loc[[v['equivalent'] for v in self.verdicts]].copy())
