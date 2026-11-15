"""Acquire the verified OpenThoughts math subset; preserve original gold provenance."""
from __future__ import annotations

import argparse
import collections
import concurrent.futures
import hashlib
import json
import os
import random
import re
import time
from pathlib import Path

import pyarrow.parquet as pq
import requests

from .common import boxed_answers, complete_text, parse_math, question_key, sha256_file, write_json, write_jsonl

REPO = 'open-r1/OpenThoughts-114k-math'


def acquire(root, target=10000, seed=42):
    root = Path(root).resolve()
    folder = root / 'openthoughts_114k_math'
    folder.mkdir(parents=True, exist_ok=True)
    tree_path = root / 'research/open-r1__OpenThoughts-114k-math_tree.json'
    if not tree_path.exists():
        session = requests.Session()
        session.trust_env = False
        meta = session.get(f'https://modelscope.cn/api/v1/datasets/{REPO}', timeout=30)
        meta.raise_for_status()
        tree = session.get(f'https://modelscope.cn/api/v1/datasets/{meta.json()["Data"]["Id"]}/repo/tree',
            params=dict(Revision='master', Root='/', Recursive=True, PageNumber=1, PageSize=200), timeout=30)
        tree.raise_for_status()
        write_json(tree_path, tree.json())
    tree = json.loads(tree_path.read_text())
    files = [info for info in tree['Data']['Files'] if info['Path'].startswith('data/train-') and info['Path'].endswith('.parquet')]
    if len(files) != 5:
        raise ValueError('Expected all five original OpenThoughts math train shards')

    def download(info):
        path = folder / 'raw' / info['Path']
        path.parent.mkdir(parents=True, exist_ok=True)
        cached = root / 'research/open-r1__OpenThoughts-114k-math' / info['Path']
        if not path.exists() and cached.exists() and sha256_file(cached) == info['Sha256']:
            os.link(cached, path)
        if path.exists() and path.stat().st_size == info['Size'] and sha256_file(path) == info['Sha256']:
            return
        for attempt in range(5):
            session = requests.Session()
            session.trust_env = False
            temporary = path.with_suffix('.downloading')
            try:
                with session.get(f'https://modelscope.cn/api/v1/datasets/{REPO}/repo',
                     params=dict(Source='SDK', Revision=info['Revision'], FilePath=info['Path']),
                     stream=True, timeout=(15, 180)) as response:
                    response.raise_for_status()
                    with temporary.open('wb') as stream:
                        for block in response.iter_content(1024 * 1024):
                            stream.write(block)
                if temporary.stat().st_size != info['Size'] or sha256_file(temporary) != info['Sha256']:
                    raise ValueError('Downloaded shard hash/size mismatch')
                temporary.replace(path)
                print('downloaded', info['Path'], flush=True)
                return
            except Exception:
                if attempt == 4:
                    raise
                time.sleep(2 ** attempt)

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(download, files))
    stats = collections.Counter()
    rows, audit, seen = [], [], set()
    rng = random.Random(seed)
    for info in sorted(files, key=lambda item: item['Path']):
        offset = 0
        parquet = pq.ParquetFile(folder / 'raw' / info['Path'])
        for batch in parquet.iter_batches(batch_size=256, columns=['problem', 'solution', 'correct', 'source']):
            for original in batch.to_pylist():
                index = offset
                offset += 1
                stats['read'] += 1
                if original['correct'] is not True:
                    stats['publisher_math_verify_not_true'] += 1
                    continue
                question, solution = original['problem'], original['solution']
                if complete_text(question) or complete_text(solution, max_chars=50000):
                    stats['incomplete_question_or_original_solution'] += 1
                    continue
                if re.search(r'\b(?:prove|proof|show that)\b|证明', question, re.I):
                    stats['proof_task'] += 1
                    continue
                try:
                    boxes = boxed_answers(solution)
                    if not boxes or not boxes[-1] or complete_text(boxes[-1], max_chars=4000):
                        stats['missing_complete_original_final_answer'] += 1
                        continue
                    answer = boxes[-1]
                    if not parse_math(answer):
                        stats['unparseable_original_gold'] += 1
                        continue
                except Exception:
                    stats['unparseable_original_gold'] += 1
                    continue
                key = question_key(question)
                if key in seen:
                    stats['duplicate_question'] += 1
                    continue
                seen.add(key)
                stats['eligible_unique'] += 1
                row = {'question': question, 'gold answer': answer}
                meta = dict(source_file=info['Path'], source_row_index=index, original_source=original['source'],
                    answer_method='last complete box in original NuminaMath solution, NOT R1 generation',
                    publisher_correct=True, original_solution_sha256=hashlib.sha256(solution.encode()).hexdigest())
                if len(rows) < target:
                    rows.append(row)
                    audit.append(meta)
                else:
                    position = rng.randrange(stats['eligible_unique'])
                    if position < target:
                        rows[position], audit[position] = row, meta
        print('normalized shard', info['Path'], dict(stats), flush=True)
    if len(rows) != target:
        raise ValueError(f'Only {len(rows)} eligible original-gold records, requested {target}')
    write_jsonl(folder / 'normalized.jsonl', rows)
    write_jsonl(folder / 'selection_audit.jsonl', [dict(row_index=i, **meta) for i, meta in enumerate(audit)])
    write_json(folder / 'manifest.json', dict(dataset=REPO, split='train', selected_rows=len(rows), stats=dict(stats),
        upstream=f'https://huggingface.co/datasets/{REPO}', mirror=f'https://modelscope.cn/datasets/{REPO}',
        sampling=f'seed{seed} reservoir over every eligible unique question across all five train shards',
        raw_files=files, sha256=sha256_file(folder / 'normalized.jsonl'),
        field_mapping={'question': 'problem (verbatim)', 'gold answer': 'last complete box in original solution'},
        reference_note='Publisher-provided original NuminaMath reference; not a guarantee of error-free human labels.'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', required=True)
    parser.add_argument('--target', type=int, default=10000)
    args = parser.parse_args()
    acquire(args.root, args.target)
