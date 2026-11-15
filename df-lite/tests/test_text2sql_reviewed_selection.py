import hashlib
import importlib.util
import json
from pathlib import Path

import pytest


@pytest.fixture
def selection(tmp_path):
    spec = importlib.util.spec_from_file_location('select_reviewed', Path(__file__).resolve().parents[1] / 'scripts/select-reviewed-text2sql.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    trial = tmp_path / 'trial'
    trial.mkdir()
    for name in ('db', 'source_snapshot'):
        (trial / name).mkdir()
    (trial / 'db/teacher_requests.jsonl').write_text('original raw evidence\n')
    rows = [{'sample_id': str(i), 'instruction': 'Original question', 'input': '',
             'output': f'<think>Original trace {i}.</think>\nSELECT {i}',
             'difficulty': ('simple', 'moderate', 'challenging')[i]} for i in range(3)]
    data = ''.join(json.dumps(r) + '\n' for r in rows).encode()
    (trial / 'accepted.jsonl').write_bytes(data)
    (trial / 'status.json').write_text(json.dumps({'state': 'completed', 'errors': [], 'accepted_rows': 3,
                                                  'completed_databases': ['db'], 'code_sha256': 'original',
                                                  'difficulty_distribution': {'simple': 1, 'moderate': 1, 'challenging': 1}}))
    decisions = {'source_sha256': hashlib.sha256(data).hexdigest(), 'decisions': [
        {'sample_id': r['sample_id'], 'source_position': i + 1,
         'output_sha256': hashlib.sha256(r['output'].encode()).hexdigest(),
         'decision': ['keep', 'reject', 'uncertain'][i], 'reason': 'Independent reviewed evidence'}
        for i, r in enumerate(rows)]}
    decision_file = tmp_path / 'decisions.json'
    decision_file.write_text(json.dumps(decisions))
    return module, trial, decision_file, tmp_path / 'selected', data, decisions


def test_reviewed_selection_keeps_exact_original_records_and_rejects_uncertainty(selection):
    module, trial, decision_file, dest, data, _ = selection
    result = module.select(trial, decision_file, dest)
    assert result['kept_rows'] == 1 and result['rejected_rows'] == 2
    assert (dest / 'accepted.jsonl').read_bytes() == data.splitlines(keepends=True)[0]
    assert (trial / 'accepted.jsonl').read_bytes() == data
    assert (dest / 'db/teacher_requests.jsonl').read_bytes() == (trial / 'db/teacher_requests.jsonl').read_bytes()
    assert not (dest / 'pipeline_review.json').exists() and not (dest / 'verification.json').exists()
    status = json.loads((dest / 'status.json').read_text())
    assert status['release_status'] == 'unreviewed'
    assert status['difficulty_distribution'] == {'simple': 1}
    assert sum(status['generation_difficulty_distribution'].values()) == 3


@pytest.mark.parametrize('fault', ['source_sha', 'answer_sha', 'missing', 'duplicate', 'position'])
def test_reviewed_selection_rejects_stale_or_incomplete_decisions_before_writing(selection, fault):
    module, trial, decision_file, dest, data, decisions = selection
    if fault == 'source_sha': decisions['source_sha256'] = 'stale'
    elif fault == 'answer_sha': decisions['decisions'][0]['output_sha256'] = 'stale'
    elif fault == 'missing': decisions['decisions'].pop()
    elif fault == 'duplicate': decisions['decisions'][1]['sample_id'] = '0'
    elif fault == 'position': decisions['decisions'][0]['source_position'] = 2
    decision_file.write_text(json.dumps(decisions))
    with pytest.raises(ValueError): module.select(trial, decision_file, dest)
    assert not dest.exists() and (trial / 'accepted.jsonl').read_bytes() == data
