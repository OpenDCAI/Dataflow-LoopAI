"""Apply exhaustive reviewed keep/reject decisions without rewriting any sample.

The fresh result directory shares immutable generation evidence, carries its own
accepted SHA, and must pass verification and independent release review again.
"""
from __future__ import annotations

import argparse
import collections
import datetime
import hashlib
import json
from pathlib import Path


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def select(trial: Path, decisions_file: Path, destination: Path) -> dict:
    trial, decisions_file, destination = (p.resolve() for p in (trial, decisions_file, destination))
    if destination.exists():
        raise FileExistsError('Selection requires a fresh destination; generation evidence is preserved')
    status = json.loads((trial / 'status.json').read_text())
    if status['state'] != 'completed' or status.get('errors'):
        raise ValueError('Only a completed error-free generation can be selected')
    source = trial / 'accepted.jsonl'
    source_bytes = source.read_bytes()
    lines = [line for line in source_bytes.splitlines(keepends=True) if line.strip()]
    rows = [json.loads(line) for line in lines]
    if not rows or len({r['sample_id'] for r in rows}) != len(rows):
        raise ValueError('Generation must contain nonempty uniquely identified candidates')
    decision_bytes = decisions_file.read_bytes()
    decisions = json.loads(decision_bytes)
    if decisions.get('source_sha256') != digest(source_bytes):
        raise ValueError('Decision source SHA does not match this generation')
    records = decisions.get('decisions')
    if not isinstance(records, list) or len(records) != len(rows):
        raise ValueError('Every original candidate requires an explicit decision')
    by_id = {}
    for decision in records:
        if decision.get('decision') not in ('keep', 'reject', 'uncertain'):
            raise ValueError('Decision must be keep, reject or uncertain')
        sid = decision.get('sample_id')
        if sid in by_id:
            raise ValueError('Duplicate sample decision')
        if not isinstance(decision.get('reason'), str) or not decision['reason'].strip():
            raise ValueError('Every decision needs a substantive reason')
        by_id[sid] = decision
    if set(by_id) != {r['sample_id'] for r in rows}:
        raise ValueError('Decisions must cover exactly the generation candidates')
    kept, rejected = [], []
    for position, (row, line) in enumerate(zip(rows, lines), 1):
        decision = by_id[row['sample_id']]
        if decision.get('source_position') != position or decision.get('output_sha256') != digest(row['output'].encode()):
            raise ValueError('Decision position or original-answer SHA is stale')
        if decision['decision'] == 'keep':
            if not all(isinstance(row.get(k), str) for k in ('instruction', 'input', 'output')):
                raise ValueError('Selected target must have three string fields')
            kept.append((row, line if line.endswith(b'\n') else line + b'\n'))
        else:
            rejected.append(decision)
    if not kept:
        raise ValueError('Empty selection is not a releasable candidate')
    database_names = status['completed_databases']
    if any(not (trial / name).is_dir() for name in database_names) or not (trial / 'source_snapshot').is_dir():
        raise ValueError('Original database-stage evidence and source snapshot are required')
    if source.read_bytes() != source_bytes:
        raise ValueError('Generation changed while selection was being prepared')
    destination.mkdir(parents=True)
    for name in [*database_names, 'source_snapshot', 'runtime_source', 'runtime_evidence.json', 'launch.json']:
        origin = trial / name
        if origin.exists():
            (destination / name).symlink_to(origin, target_is_directory=origin.is_dir())
    accepted = b''.join(line for _, line in kept)
    (destination / 'accepted.jsonl').write_bytes(accepted)
    (destination / 'reviewed_decisions.json').write_bytes(decision_bytes)
    manifest = {
        'created_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'generation_directory': str(trial), 'source_accepted_file': str(source),
        'source_accepted_sha256': digest(source_bytes), 'decisions_sha256': digest(decision_bytes),
        'source_rows': len(rows), 'kept_rows': len(kept), 'rejected_rows': len(rejected),
        'accepted_sha256': digest(accepted), 'selected_sample_ids': [r['sample_id'] for r, _ in kept],
        'decision_counts': dict(collections.Counter(d['decision'] for d in records)),
        'targets_rewritten': False, 'formal_release': False,
        'note': 'Every retained JSONL record is an original byte-for-byte source line. Verify and review this final SHA before formal export.',
    }
    (destination / 'selection_manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
    stage = destination / 'reviewed_selection'
    stage.mkdir()
    (stage / 'stages.json').write_text(json.dumps([{'stage': 'reviewed_rejection', 'input': len(rows), 'output': len(kept)}], indent=2) + '\n')
    (stage / 'rejects.json').write_text(json.dumps([
        {'sample_id': d['sample_id'], 'stage': 'independent_review', 'reason': d['reason'], 'decision': d['decision']}
        for d in rejected], ensure_ascii=False, indent=2) + '\n')
    status['generation_difficulty_distribution'] = status.get('difficulty_distribution', {})
    status['difficulty_distribution'] = dict(collections.Counter(
        row['difficulty'] for row, _ in kept if row.get('difficulty')))
    status.update(output_file=str(destination / 'accepted.jsonl'), accepted_rows=len(kept),
                  release_status='unreviewed', generation_directory=str(trial), reviewed_selection=True,
                  selection_finished_at=manifest['created_at'])
    (destination / 'status.json').write_text(json.dumps(status, ensure_ascii=False, indent=2) + '\n')
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trial', type=Path)
    parser.add_argument('decisions', type=Path)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    print(json.dumps(select(args.trial, args.decisions, args.destination), ensure_ascii=False, indent=2))
