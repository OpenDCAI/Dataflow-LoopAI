"""Run fixed, independently checkpointed chunks and aggregate their outputs."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import threading

from .pipeline import counts, run, sha256_file, write_json, write_jsonl
from .sources import records

REFRESH_LOCK = threading.RLock()


def code_hashes():
    return {p.name: sha256_file(p) for p in sorted(Path(__file__).parent.glob('*.py'))}


def prepare_chunks(prepared, output, chunk_size=300, expected_chunks=10):
    prepared, output = Path(prepared).resolve(), Path(output).resolve()
    parent = json.loads((prepared / 'manifest.json').read_text())
    if sha256_file(prepared / 'candidates.jsonl') != parent['candidate_sha256']:
        raise ValueError('Original candidate file changed')
    rows = list(records(prepared / 'candidates.jsonl'))
    if len(rows) != chunk_size * expected_chunks or len({r['id'] for r in rows}) != len(rows):
        raise ValueError('Expected exactly chunk_size * expected_chunks unique candidates')
    identity = dict(parent_candidate_sha256=parent['candidate_sha256'],
                    parent_manifest_sha256=sha256_file(prepared / 'manifest.json'),
                    chunk_size=chunk_size, chunk_count=expected_chunks, total=len(rows), code_sha256=code_hashes())
    identity_file = output / 'chunk_identity.json'
    if identity_file.exists() and json.loads(identity_file.read_text()) != identity:
        raise ValueError('Chunk inputs, sizes or code changed; use a new output directory')
    output.mkdir(parents=True, exist_ok=True)
    write_json(identity_file, identity)
    snapshot = output / 'code_snapshot'
    snapshot.mkdir(exist_ok=True)
    for file in Path(__file__).parent.glob('*.py'):
        target = snapshot / file.name
        if not target.exists():
            target.write_bytes(file.read_bytes())
    chunks = []
    for index, start in enumerate(range(0, len(rows), chunk_size), 1):
        selected = rows[start:start + chunk_size]
        directory = output / 'chunks' / f'chunk_{index:02d}'
        inputs = directory / 'input'
        candidate_file = inputs / 'candidates.jsonl'
        if not candidate_file.exists():
            write_jsonl(candidate_file, selected)
        actual = list(records(candidate_file))
        if actual != selected:
            raise ValueError(f'Chunk {index} candidate data changed')
        selected_databases = {r['database_path'] for r in selected}
        manifest = dict(parent, candidate_sha256=sha256_file(candidate_file),
                        database_files=[d for d in parent['database_files'] if d['path'] in selected_databases],
                        stages=[dict(stage='fixed_chunk', total=len(selected), counts=counts(selected))],
                        parent_manifest_sha256=identity['parent_manifest_sha256'], chunk_index=index,
                        chunk_count=expected_chunks, code_sha256=identity['code_sha256'])
        manifest_path = inputs / 'manifest.json'
        if manifest_path.exists() and json.loads(manifest_path.read_text()) != manifest:
            raise ValueError(f'Chunk {index} manifest changed')
        write_json(manifest_path, manifest)
        chunks.append(dict(index=index, total=len(selected), counts=counts(selected),
                           prepared=str(inputs), output=str(directory),
                           candidate_sha256=manifest['candidate_sha256'], ids=[r['id'] for r in selected]))
    plan = dict(identity, chunks=chunks)
    write_json(output / 'chunks.json', plan)
    return plan


def refresh(output, plan, *, state='running', current_chunk=None, error=None):
    with REFRESH_LOCK:
        return _refresh(output, plan, state=state, current_chunk=current_chunk, error=error)


def _refresh(output, plan, *, state='running', current_chunk=None, error=None):
    output = Path(output)
    final, rejected, audit, statuses = [], [], [], []
    for chunk in plan['chunks']:
        directory = Path(chunk['output'])
        with (directory / 'export.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_SH)
            progress_file = directory / 'progress.json'
            progress = json.loads(progress_file.read_text()) if progress_file.exists() else dict(
                total=chunk['total'], completed=0, kept=0, rejected=0, status='pending')
            statuses.append(dict(index=chunk['index'], **progress))
            for filename, destination in [('final.jsonl', final), ('rejected.jsonl', rejected),
                                          ('execution_audit.jsonl', audit)]:
                file = directory / filename
                if file.exists():
                    destination.extend(records(file))
    # Every source is an independently committed file. No aggregate is a recovery prerequisite.
    write_jsonl(output / 'final.jsonl', final)
    write_jsonl(output / 'rejected.jsonl', rejected)
    write_jsonl(output / 'execution_audit.jsonl', audit)
    complete = sum(c['status'] == 'complete' for c in statuses)
    progress = dict(total=plan['total'], completed=sum(c['completed'] for c in statuses), kept=len(final),
                    rejected=len(rejected), kept_by_source=counts(final), chunk_count=len(statuses),
                    chunks_completed=complete, current_chunk=current_chunk, chunks=statuses,
                    status='complete' if complete == len(statuses) else state, context_tokens=16384,
                    thinking=True, concurrency=64, pid=os.getpid(),
                    updated_at=datetime.now(timezone.utc).isoformat())
    if error:
        progress['error'] = error
    write_json(output / 'progress.json', progress)
    return progress


def execute_chunks(prepared, output, *, chunk_size=300, expected_chunks=10, batch_size=64, prepare_only=False):
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    with (output / 'runner.lock').open('w') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError('Another runner already owns this output directory') from exc
        plan = prepare_chunks(prepared, output, chunk_size, expected_chunks)
        refresh(output, plan, state='prepared')
        if prepare_only:
            return
        current = {'index': None}
        stopped = threading.Event()

        def monitor():
            while not stopped.wait(10):
                try:
                    refresh(output, plan, current_chunk=current['index'])
                except Exception as exc:
                    print(f'Progress refresh failed; chunk checkpoints are intact: {exc}', flush=True)

        thread = threading.Thread(target=monitor, daemon=True)
        thread.start()
        try:
            for chunk in plan['chunks']:
                if code_hashes() != plan['code_sha256']:
                    raise RuntimeError('Pipeline code changed during execution; stopping before next chunk')
                current['index'] = chunk['index']
                refresh(output, plan, current_chunk=current['index'])
                print(f'Start chunk {chunk["index"]:02d}/{expected_chunks}: {chunk["total"]} candidates', flush=True)
                run(chunk['prepared'], chunk['output'], batch_size=batch_size)
                progress = refresh(output, plan, current_chunk=current['index'])
                print(f'Finished chunk {chunk["index"]:02d}: validated {progress["completed"]}/{plan["total"]}, '
                      f'kept {progress["kept"]}', flush=True)
        except BaseException as exc:
            stopped.set()
            thread.join()
            refresh(output, plan, state='interrupted' if isinstance(exc, KeyboardInterrupt) else 'failed',
                    current_chunk=current['index'], error=type(exc).__name__ + ': ' + str(exc))
            raise
        finally:
            stopped.set()
            thread.join()
        refresh(output, plan)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepared', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--chunk-size', type=int, default=300)
    parser.add_argument('--expected-chunks', type=int, default=10)
    parser.add_argument('--batch-size', type=int, default=64)
    parser.add_argument('--prepare-only', action='store_true')
    args = parser.parse_args()
    if args.chunk_size < 1 or args.expected_chunks < 1 or not 1 <= args.batch_size <= 64:
        parser.error('Chunk sizes must be positive and batch-size must be between 1 and 64')
    execute_chunks(args.prepared, args.output, chunk_size=args.chunk_size,
                   expected_chunks=args.expected_chunks, batch_size=args.batch_size, prepare_only=args.prepare_only)


if __name__ == '__main__':
    main()
