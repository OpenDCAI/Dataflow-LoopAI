from __future__ import annotations

import functools
import hashlib
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

import pyarrow.parquet as pq


def records(path):
    path = Path(path)
    if path.suffix == '.parquet':
        for batch in pq.ParquetFile(path).iter_batches(batch_size=64):
            yield from batch.to_pylist()
    elif path.suffix == '.json':
        yield from json.loads(path.read_text())
    else:
        with path.open() as stream:
            for line in stream:
                if line.strip():
                    yield json.loads(line)


@functools.lru_cache(maxsize=1024)
def schema_for(database_path: str, tables: tuple | None = None) -> str:
    """Use the actual SQLite DDL, never infer columns from the reference SQL."""
    with closing(sqlite3.connect(Path(database_path).resolve().as_uri() + '?mode=ro', uri=True)) as conn:
        ddl = conn.execute("SELECT name, sql FROM sqlite_master WHERE type IN ('table','view') "
                           "AND name NOT LIKE 'sqlite_%' AND sql IS NOT NULL ORDER BY name").fetchall()
        geometry = ''
        if tables is None and any(n == 'geometry_columns' for n, _ in ddl):
            cursor = conn.execute('SELECT * FROM geometry_columns')
            names = [c[0] for c in cursor.description]
            geometry = '\n\n-- Original geometry_columns schema metadata:\n' + '\n'.join(
                '-- ' + json.dumps(dict(zip(names, row)), ensure_ascii=False) for row in cursor.fetchall())
        if tables is not None:
            found = {name.lower(): (name, sql) for name, sql in ddl}
            missing = set(t.lower() for t in tables) - found.keys()
            if missing:
                raise ValueError(f'Published subschema tables missing: {sorted(missing)}')
            ddl = [found[t.lower()] for t in tables]
        else:
            # SpatiaLite system tables are extension internals, not task domain tables.
            ddl = [(n, s) for n, s in ddl if not re.match(
                r'^(?:idx_|geometry_columns|spatial_ref_sys|spatialite_history|sql_statements_log|'
                r'vector_layers|views_geometry_columns|virts_geometry_columns|ElementaryGeometries|'
                r'SpatialIndex|KNN|geom_cols_ref_sys)', n, re.I)]
    return '\n\n'.join(sql.rstrip(';') + ';' for _, sql in ddl) + geometry


@functools.lru_cache(maxsize=128)
def bird_documentation(directory):
    parts, files = [], []
    for file in sorted(Path(directory).glob('*.csv')):
        raw = file.read_bytes()
        try:
            text = raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            text = raw.decode('latin1')
        files.append(str(file.resolve()))
        parts.append('-- Original publisher column descriptions: ' + file.name + '\n' +
                     '\n'.join('-- ' + line for line in text.splitlines()))
    return '\n\n'.join(parts), files


def canonical(source, source_id, question, evidence, database, reference_sql, *, tables=None, **metadata):
    try:
        if not Path(database).is_file():
            raise FileNotFoundError(database)
        schema = schema_for(str(Path(database).resolve()), tuple(tables) if tables else None)
    except (ValueError, sqlite3.Error, FileNotFoundError) as exc:
        schema = ''
        metadata['adapter_error'] = str(exc)
    mapping = metadata.get('original_value_mapping', '')
    if mapping and schema:
        schema += '\n\n-- Publisher original value mapping:\n' + '\n'.join('-- ' + s for s in mapping.splitlines())
    uid = hashlib.sha256(f'{source}:{source_id}'.encode()).hexdigest()[:24]
    return dict(id=uid, source=source, source_id=str(source_id), question=question or '',
                evidence=evidence or '', schema=schema, database_path=str(Path(database).resolve()),
                reference_sql=reference_sql, metadata=metadata)


def read_bird(config):
    for i, row in enumerate(records(config['questions'])):
        db = row['db_id']
        item = canonical('bird', row.get('question_id', f'{db}:{i}'), row['question'], row.get('evidence'),
                        Path(config['databases']) / db / f'{db}.sqlite', [row['SQL']],
                        db_id=db, split='train', schema_scope='full_database')
        if item['schema'] and config.get('include_column_descriptions', True):
            documentation, files = bird_documentation(Path(config['databases']) / db / 'database_description')
            if documentation:
                item['schema'] += '\n\n' + documentation
                item['metadata']['schema_documentation_files'] = files
        yield item


def split_sqale_evidence(text):
    # A literal delimiter preserves both original substrings, including internal spaces.
    if not isinstance(text, str) or ', evidence: ' not in text:
        return '', ''
    return tuple(text.split(', evidence: ', 1))


def read_sqale(config):
    for row in records(config['questions']):
        db = row['schema_id']
        database = Path(config['databases']) / f'{db}.db'
        if not database.is_file():
            continue  # Only the explicitly materialized training shard is eligible.
        questions = row['questions']
        if isinstance(questions, str):
            questions = json.loads(questions)
        original = questions.get('evidence_supported')
        question, evidence = split_sqale_evidence(original)
        tables = row['relevant_tables']
        if isinstance(tables, str):
            tables = json.loads(tables)
        if not tables:
            raise ValueError(f'SQaLe missing publisher subschema: {row["question_id"]}')
        yield canonical('sqale', row['question_id'], question, evidence, database, [row['sql']],
                        tables=tables, db_id=db, split='train', schema_scope='publisher_relevant_tables',
                        original_evidence_supported=original, relevant_tables=tables,
                        original_execution_result=row.get('execution_result'), difficulty=row.get('difficulty'))


def spatial_blocks(text):
    """Horizontal whitespace only: an empty evidence must not consume the next key."""
    keys = r'label|questionCHI|evidenceCHI|nameCHI|question|evidence|name|SQL|Eval|id'
    starts = list(re.finditer(r'(?m)^[ \t]*label[ \t]*:', text))
    for i, start in enumerate(starts):
        block = text[start.start():starts[i + 1].start() if i + 1 < len(starts) else len(text)]
        matches = list(re.finditer(rf'(?m)^[ \t]*({keys})[ \t]*[:：][ \t]*([^\r\n]*)', block))
        row = {}
        for j, match in enumerate(matches):
            end = matches[j + 1].start() if j + 1 < len(matches) else len(block)
            # Dataset fields are lines; SQL can wrap. Keep all original content within fields.
            row[match[1]] = (match[2] + block[match.end():end]).rstrip('\r\n')
        yield row


def read_spatial(config):
    root = Path(config['root'])
    for file in sorted(root.glob('*/QA-*.txt')):
        db = file.parent.name
        for row in spatial_blocks(file.read_text(encoding='utf-8-sig')):
            yield canonical('spatial', row['id'].strip(), row.get('question', ''), row.get('evidence', ''),
                            file.parent / f'{db}.sqlite',
                            [sql.strip() for sql in row.get('SQL', '').split('%%%') if sql.strip()],
                            db_id=db, version='dataset1', schema_scope='domain_tables',
                            original_value_mapping=row.get('name', ''), original_label=row.get('label', ''),
                            original_file=str(file.resolve()), original_block=row)


def load_sources(config):
    readers = {'bird': read_bird, 'sqale': read_sqale, 'spatial': read_spatial}
    for name, options in config['sources'].items():
        if name not in readers:
            raise ValueError(f'Unsupported source: {name}')
        yield from readers[name](options)
