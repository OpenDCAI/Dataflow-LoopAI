"""Replay frozen complete targets through the current critic, never regenerate SFT.

Case labels are used only after judging. Run separately from a generation job so
the configured 64-request process limit also bounds total experiment traffic.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
from pathlib import Path

from loopai.skills.ObtainerCLI.text2sql_pipeline.pipeline import (
    DatabaseTrial, atomic_json, read_jsonl,
)
from loopai.skills.ObtainerCLI.text2sql_pipeline.serving import Teacher, teacher_service_failures


def check(case_file: Path, directory: Path):
    if directory.exists():
        raise FileExistsError('Use a fresh critic-regression directory')
    cases = json.loads(case_file.read_text())
    source = Path(cases['source_trial']) / 'accepted.jsonl'
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    if digest != cases['source_accepted_sha256']:
        raise ValueError('Case targets changed since independent review')
    originals = {r['sample_id']: r for r in read_jsonl(source)}
    selected = []
    for case in cases['cases']:
        row = originals[case['sample_id']].copy()
        row.pop('approved_cot_candidates', None)
        # Only the original selected trace is tested, not a cleaner alternative.
        if row['cot_reasoning'] != row['output']:
            raise ValueError('Frozen target differs from selected original CoT')
        selected.append(row)
    directory.mkdir(parents=True)
    state = {'state':'running', 'started_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
             'source':str(source), 'source_accepted_sha256':digest, 'cases':len(selected),
             'case_file_sha256':hashlib.sha256(case_file.read_bytes()).hexdigest(),
             'case_labels_excluded_from_judge':True, 'training_export':False}
    atomic_json(directory/'status.json', state)
    import loopai.skills.ObtainerCLI.text2sql_pipeline.pipeline as pipeline_module
    snapshot = directory/'source_snapshot'
    snapshot.mkdir()
    for file in Path(pipeline_module.__file__).parent.glob('*.py'):
        (snapshot/file.name).write_bytes(file.read_bytes())
    trial = DatabaseTrial.__new__(DatabaseTrial)
    trial.directory, trial.stages, trial.rejects = directory, [], []
    trial.teachers = {'audit':Teacher(directory/'judge','audit')}
    judged = trial.review_reasoning(selected)
    results = []
    for case, row in zip(cases['cases'], judged):
        original = originals[row['sample_id']]['output']
        assert row['cot_reasoning'] == original, 'Critic regression rewrote its frozen target'
        audit = row['semantic_audit']
        rejected = not all(audit.get(k) is True for k in ('correct','reasoning_valid','bird_style')) or audit.get('issues') != []
        results.append({'sample_id':row['sample_id'], 'expected_reject':case['expect_reject'],
                        'observed_reject':rejected, 'label_reason':case['reason'], 'audit':audit,
                        'target_sha256':hashlib.sha256(original.encode()).hexdigest(),
                        'segment_audits':row['reasoning_segment_audits']})
    missed = [r['sample_id'] for r in results if r['expected_reject'] and not r['observed_reject']]
    false_rejects = [r['sample_id'] for r in results if not r['expected_reject'] and r['observed_reject']]
    service_errors = teacher_service_failures(directory)
    report = {**state, 'state':'completed_with_errors' if service_errors else 'completed',
              'finished_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
              'known_defect_cases':sum(r['expected_reject'] for r in results),
              'missed_known_defects':missed, 'positive_control_rejections':false_rejects,
              'service_errors':service_errors, 'results':results,
              'passed':not missed and not false_rejects and not service_errors,
              'coverage_limit':'This finite past-defect regression does not prove general semantic correctness or replace six independent reviews.'}
    atomic_json(directory/'report.json', report)
    atomic_json(directory/'status.json', {k:v for k,v in report.items() if k!='results'})
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cases',type=Path)
    parser.add_argument('directory',type=Path)
    args = parser.parse_args()
    report = check(args.cases.resolve(),args.directory.resolve())
    print(json.dumps({k:v for k,v in report.items() if k!='results'},ensure_ascii=False,indent=2))
    if not report['passed']: raise SystemExit(1)
