"""Acquire original TRAIN sources and reconstruct SQaLe with its publisher's library.

Proxy variables are supplied by the caller; no shared proxy or Python environment is changed.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import importlib
import json
from pathlib import Path
import sys
import time

import pyarrow.parquet as pq
import requests

from .pipeline import sha256_file, write_json


def download(root, name, url):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        for attempt in range(4):
            try:
                with requests.get(url, stream=True, timeout=(20, 300)) as response:
                    response.raise_for_status()
                    with path.with_suffix(path.suffix + '.tmp').open('wb') as stream:
                        for block in response.iter_content(1024 * 1024):
                            stream.write(block)
                path.with_suffix(path.suffix + '.tmp').replace(path)
                break
            except requests.RequestException:
                if attempt == 3:
                    raise
                time.sleep(2 ** attempt)
    result = dict(path=str(path.resolve()), url=url, bytes=path.stat().st_size, sha256=sha256_file(path))
    print(f'Acquired {name}: {result["bytes"]} bytes', flush=True)
    return result


def materialize(root, library):
    sys.path.insert(0, str(Path(library).resolve()))
    sqale = importlib.import_module('sqale')
    databases = root / 'sqale_databases'
    databases.mkdir(parents=True, exist_ok=True)
    results = []
    for shard in sorted(root.glob('sqale_schemas_*.parquet')):
        for batch in pq.ParquetFile(shard).iter_batches(batch_size=8):
            for row in batch.to_pylist():
                path = databases / f'{row["schema_id"]}.db'
                if not path.exists():
                    temporary = path.with_suffix('.building')
                    temporary.unlink(missing_ok=True)
                    connection = sqale.build_database(row, path=temporary)
                    connection.close()
                    temporary.replace(path)
                results.append(dict(schema_id=row['schema_id'], path=str(path.resolve()),
                                    source_shard=shard.name, bytes=path.stat().st_size))
                if len(results) % 100 == 0:
                    print(f'Materialized {len(results)} original SQaLe training databases', flush=True)
    write_json(root / 'sqale_database_manifest.json', dict(library_version='0.2.0', databases=results))
    print(f'SQaLe materialization complete: {len(results)} databases', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', default='outputs/text2sql_three_sources/sources')
    parser.add_argument('--schema-shards', type=int, default=1, choices=range(1, 17))
    parser.add_argument('--sqale-library', default='.runtime/extras/sqale')
    parser.add_argument('--materialize-only', action='store_true')
    args = parser.parse_args()
    root = Path(args.root)
    root.mkdir(parents=True, exist_ok=True)
    if not args.materialize_only:
        jobs = {'bird_filtered.jsonl': 'https://huggingface.co/datasets/birdsql/bird23-train-filtered/resolve/main/data/train-00000-of-00001.jsonl',
                'sqale_queries.parquet': 'https://huggingface.co/datasets/trl-lab/SQaLe-2-text-to-SQL-Queries/resolve/main/data/train-00000-of-00001.parquet'}
        for i in range(args.schema_shards):
            jobs[f'sqale_schemas_{i:02d}.parquet'] = ('https://huggingface.co/datasets/trl-lab/'
                f'SQaLe-2-text-to-SQL-Schemas/resolve/main/data/train-{i:05d}-of-00016.parquet')
        for db, count in [('ada', 56), ('edu', 44), ('tourism', 33), ('traffic', 67)]:
            base = f'https://raw.githubusercontent.com/beta512/SpatialSQL/main/sdbdatasets/dataset1/{db}'
            jobs[f'spatial/{db}/QA-{db}-{count}.txt'] = f'{base}/QA-{db}-{count}.txt'
            jobs[f'spatial/{db}/{db}.sqlite'] = f'{base}/{db}.sqlite'
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda item: download(root, *item), jobs.items()))
        write_json(root / 'download_manifest.json', results)
    materialize(root, args.sqale_library)


if __name__ == '__main__':
    main()
