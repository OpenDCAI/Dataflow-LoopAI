"""Project reviewed Text2SQL targets to clean instruction/input/output JSONL."""
import argparse
import hashlib
import json
from pathlib import Path

from loopai.skills.ObtainerCLI.text2sql_pipeline.validation import unpack_answer


def export(directory: Path, destination: Path, *, preview: bool = False):
    source = directory / 'accepted.jsonl'
    status = json.loads((directory / 'status.json').read_text())
    if status['state'] != 'completed':
        raise ValueError('Only a completed trial can be exported')
    if not preview:
        if not (directory / 'verification.json').exists() or not (directory / 'pipeline_review.json').exists():
            raise ValueError('Verification and independent review reports are required; use --preview for review only')
        verification = json.loads((directory / 'verification.json').read_text())
        review = json.loads((directory / 'pipeline_review.json').read_text())
        if not verification.get('passed') or review.get('decision') != 'release' or review.get('redlines') or review.get('total', 0) < 85:
            raise ValueError('Successful verification and independent review release are required')
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        if verification.get('accepted_sha256') != digest or review.get('accepted_sha256') != digest:
            raise ValueError('Exported rows must match the verified and reviewed frozen artifact')
        if status.get('reviewed_selection'):
            selection=verification.get('reviewed_selection') or {}
            manifest=directory/'selection_manifest.json'
            if (selection.get('passed') is not True or not manifest.exists() or
                hashlib.sha256(manifest.read_bytes()).hexdigest()!=selection.get('manifest_sha256')):
                raise ValueError('Reviewed rejection selection must retain its verified original-record provenance')
    rows = [json.loads(line) for line in source.read_text().splitlines() if line.strip()]
    if not rows:
        raise ValueError('Empty trial')
    targets = []
    for row in rows:
        target = {key: row[key] for key in ('instruction', 'input', 'output')}
        if not all(isinstance(value, str) for value in target.values()):
            raise ValueError('SFT fields must all be strings')
        unpack_answer(target['output'])
        targets.append(target)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + '.tmp')
    temporary.write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in targets))
    temporary.replace(destination)
    manifest = {'rows': len(targets), 'preview_only': preview, 'source': str(source.resolve()),
                'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
                'sft_sha256': hashlib.sha256(destination.read_bytes()).hexdigest(),
                'code_sha256': status['code_sha256'], 'output': str(destination.resolve())}
    destination.with_suffix(destination.suffix + '.manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('destination', type=Path)
    parser.add_argument('--preview', action='store_true', help='Write a review preview without claiming release')
    args = parser.parse_args()
    print(json.dumps(export(args.directory.resolve(), args.destination.resolve(), preview=args.preview), indent=2))
