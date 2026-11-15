import collections
import json
from pathlib import Path

import pytest

from loopai.skills.ObtainerCLI.text2sql_distill import chunked
from loopai.skills.ObtainerCLI.text2sql_distill.pipeline import records, sha256_file, write_json, write_jsonl
from loopai.skills.ObtainerCLI.text2sql_distill.serving import recover_request_log


def prepared_candidates(tmp_path):
    prepared = tmp_path / 'prepared'
    rows = [dict(id=str(i), source='bird', database_path='/unused/test.sqlite') for i in range(3000)]
    write_jsonl(prepared / 'candidates.jsonl', rows)
    write_json(prepared / 'manifest.json', dict(candidate_sha256=sha256_file(prepared / 'candidates.jsonl'),
                                               database_files=[], config=dict(sources=dict(bird={}))))
    return prepared, rows


def test_ten_fixed_chunks_cover_exact_original_order_and_reject_mutation(tmp_path):
    prepared, rows = prepared_candidates(tmp_path)
    output = tmp_path / 'full'
    plan = chunked.prepare_chunks(prepared, output)
    assert len(plan['chunks']) == 10
    assert all(c['total'] == 300 for c in plan['chunks'])
    flattened = [row for c in plan['chunks'] for row in records(Path(c['prepared']) / 'candidates.jsonl')]
    assert flattened == rows
    assert len({r['id'] for r in flattened}) == 3000
    assert chunked.prepare_chunks(prepared, output) == plan
    candidate = Path(plan['chunks'][3]['prepared']) / 'candidates.jsonl'
    wrong = list(records(candidate))
    wrong[0]['id'] = 'changed'
    write_jsonl(candidate, wrong)
    with pytest.raises(ValueError, match='candidate data changed'):
        chunked.prepare_chunks(prepared, output)


def test_restart_preserves_completed_chunk_and_partial_chunk_without_duplication(tmp_path, monkeypatch):
    prepared, rows = prepared_candidates(tmp_path)
    output = tmp_path / 'full'
    generations = collections.Counter()
    fail_once = [True]

    def fake_run(prepared, output, **kwargs):
        output = Path(output)
        inputs = list(records(Path(prepared) / 'candidates.jsonl'))
        existing = {r['id']: r for r in records(output / 'final.jsonl')} if (output / 'final.jsonl').exists() else {}
        failure = output.name == 'chunk_02' and fail_once[0]
        for row in inputs[:64] if failure else inputs:
            if row['id'] not in existing:
                generations[row['id']] += 1
                existing[row['id']] = dict(row, answer='saved native answer')
        write_jsonl(output / 'final.jsonl', existing.values())
        write_jsonl(output / 'rejected.jsonl', [])
        write_jsonl(output / 'execution_audit.jsonl', existing.values())
        write_json(output / 'progress.json', dict(total=300, completed=len(existing), kept=len(existing), rejected=0,
                                                  status='complete' if len(existing)==300 else 'running'))
        if failure:
            fail_once[0] = False
            raise RuntimeError('Simulated interruption')

    monkeypatch.setattr(chunked, 'run', fake_run)
    with pytest.raises(RuntimeError, match='Simulated interruption'):
        chunked.execute_chunks(prepared, output)
    progress = json.loads((output / 'progress.json').read_text())
    assert progress['status'] == 'failed'
    assert progress['chunks_completed'] == 1
    assert progress['completed'] == 364
    first_chunk = (output / 'chunks/chunk_01/final.jsonl').read_bytes()
    chunked.execute_chunks(prepared, output)
    assert (output / 'chunks/chunk_01/final.jsonl').read_bytes() == first_chunk
    progress = json.loads((output / 'progress.json').read_text())
    assert progress['status'] == 'complete'
    assert progress['chunks_completed'] == 10
    assert progress['completed'] == 3000
    assert len(list(records(output / 'final.jsonl'))) == 3000
    assert len(generations) == 3000 and set(generations.values()) == {1}


def test_recover_torn_utf8_request_log_keeps_completed_record_and_archives_tail(tmp_path):
    path = tmp_path / 'teacher_requests.jsonl'
    valid = dict(ok=True, request_sha256='previous', message=dict(content='保留'))
    complete = (json.dumps(valid, ensure_ascii=False) + '\n').encode()
    tail = b'{"message":"' + '未完成'.encode()[:-1]
    path.write_bytes(complete + tail)
    assert recover_request_log(path) == [valid]
    assert path.read_bytes() == complete
    assert next(tmp_path.glob('*.interrupted-*.bin')).read_bytes() == tail
    with path.open('a') as stream:
        stream.write(json.dumps(dict(ok=True, request_sha256='next'))+'\n')
    assert len(recover_request_log(path)) == 2
