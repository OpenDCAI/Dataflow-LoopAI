from __future__ import annotations

import json
import math

import pytest

from loopai.agents.Obtainer.datamixer import contam
from loopai.agents.Obtainer.datamixer.store import DataStore


@pytest.fixture(autouse=True)
def isolated_starter(tmp_path, monkeypatch):
    # Legacy-index tests must not depend on the developer's live Starter DB.
    config = tmp_path / 'starter.yaml'
    config.write_text('{"system": {"model": {}}}')
    monkeypatch.setenv('STARTER_CONFIG', str(config))


def test_cosine_threshold_and_vector_validation():
    vectors = {'reference': [1, 0], 'above': [0.951, math.sqrt(1 - 0.951**2)],
               'below': [0.949, math.sqrt(1 - 0.949**2)]}
    matches = contam.semantic_matches(['above', 'below'], ['reference'],
                                     lambda texts: [vectors[t] for t in texts])
    assert matches[0]['similarity'] == pytest.approx(0.951)
    assert matches[0]['reference_index'] == 0
    assert matches[1] is None
    for invalid in (0, -1, 1.1, float('nan')):
        with pytest.raises(ValueError, match='threshold'):
            contam.semantic_matches([], [], lambda texts: [], invalid)
    with pytest.raises(ValueError, match='nonzero'):
        contam.semantic_matches(['candidate'], ['reference'], lambda texts: [[0, 0], [1, 0]])


def test_task_views_ignore_answers_and_keep_question_without_schema():
    content = {'instruction': 'Find the employee count.', 'input': 'CREATE TABLE x ' * 1000,
               'output': 'The answer is private.'}
    views = contam.semantic_views(content)
    assert views[0] == 'Find the employee count.'
    assert len(views) == 2
    assert all('private' not in text for text in views)
    assert contam.semantic_views({'messages': [{'role': 'user', 'content': 'Question'},
                                               {'role': 'assistant', 'content': 'Gold answer'}]}) == ['Question']


def test_registered_semantic_guard_checks_existing_and_future_ingest(tmp_path, monkeypatch):
    from loopai.skills.ObtainerCLI import index
    def embed(**kwargs):
        return [[1, 0] if text == 'protected question' else [0, 1] for text in kwargs['inputs']]
    monkeypatch.setattr(index, 'validate_embedding_service', lambda **kwargs: {})
    monkeypatch.setattr(index, '_openai_compatible_embeddings', embed)
    meta = contam.register(tmp_path, 'benchmark', [{'instruction': 'protected question', 'output': 'gold'}],
                           method='semantic', base_url='http://service/v1', model='bge')
    assert meta['threshold'] == 0.95
    assert 'api_key' not in meta
    sets = contam.load_sets(tmp_path)
    assert contam.match({'instruction': 'protected question', 'input': 'huge unrelated schema',
                         'output': 'changed answer'}, sets) == (True, 'benchmark')
    store = DataStore.init(tmp_path)
    try:
        result = store.ingest_records('demo', [
            {'instruction': 'protected question', 'input': 'schema', 'output': 'new answer'},
            {'instruction': 'different question', 'output': 'safe answer'},
        ], defaults={'quality_level': 'L4', 'stage': 'sft'})
        assert result.written == 1
        assert result.contaminated == 1
        assert result.contam_sources == {'benchmark': 1}
    finally:
        store.close()


def test_embedded_text2sql_question_is_checked_before_long_schema(tmp_path, monkeypatch):
    from loopai.skills.ObtainerCLI import index
    question = 'Which employee earns the highest salary?'
    prompt = 'Database schema:\n' + 'CREATE TABLE salary (amount INTEGER);\n' * 1000
    prompt += '\nQuestion: ' + question + '\nEvidence: Salary means amount.\n'
    content = {'instruction': prompt, 'input': '', 'output': 'SELECT max(amount) FROM salary'}
    monkeypatch.setattr(index, 'validate_embedding_service', lambda **kwargs: {})
    monkeypatch.setattr(index, '_openai_compatible_embeddings',
                        lambda **kwargs: [[1, 0] if text == question else [0, 1]
                                          for text in kwargs['inputs']])
    contam.register(tmp_path, 'dev', [question], method='semantic',
                    base_url='http://service/v1', model='bge')
    assert contam.semantic_text(content) == question
    assert contam.match(content, contam.load_sets(tmp_path)) == (True, 'dev')
    assert all('SELECT max' not in view for view in contam.semantic_views(content))


def test_persisted_index_configuration_beats_stale_parent_lake(tmp_path, monkeypatch):
    for key in ('OBTAINERCLI_EMBED_BASE_URL', 'OBTAINERCLI_EMBED_MODEL_NAME', 'OBTAINERCLI_EMBED_API_KEY'):
        monkeypatch.delenv(key, raising=False)
    root = tmp_path / 'warehouse'
    (root / 'index').mkdir(parents=True)
    (tmp_path / 'lake.yaml').write_text('embedding_base_url: http://stale:8000/v1\nembedding_model: stale\nembedding_api_key: secret\n')
    (root / 'index' / 'vector_config.json').write_text(json.dumps({'base_url': 'http://real:18000/v1', 'model': 'bge-m3'}))
    assert contam.resolve_embedding_config(root) == {'base_url': 'http://real:18000/v1', 'model': 'bge-m3', 'api_key': ''}


def test_legacy_ngram_registration_remains_explicitly_available(tmp_path):
    contam.register(tmp_path, 'legacy', ['alpha beta gamma'], ngram=2, method='ngram', threshold=0.7)
    assert contam.match('alpha beta gamma', contam.load_sets(tmp_path)) == (True, 'legacy')
    assert contam.semantic_references(tmp_path) == ['alpha beta gamma']


@pytest.mark.parametrize('workers', [1, 2])
@pytest.mark.parametrize('against', [['selected'], None])
def test_decontamination_nonmatches_preserve_other_and_manual_protection(tmp_path, workers, against):
    from loopai.agents.Obtainer.datamixer.cli import _decontaminate_catalog

    store = DataStore.init(tmp_path)
    try:
        store.ingest_records('demo', [
            {'content': {'text': 'selected benchmark question'}},
            {'content': {'text': 'another benchmark question'},
             'is_contaminated': 1, 'contam_source': 'other'},
            {'content': {'text': 'manually reviewed protected sample'},
             'is_contaminated': 1, 'contam_source': 'manual_review'},
            {'content': {'text': 'protected sample without recorded source'},
             'is_contaminated': 1},
        ], defaults={'quality_level': 'L3', 'stage': 'sft'}, decontaminate=False)
        contam.register(tmp_path, 'selected', ['selected benchmark question'], method='ngram')
        contam.register(tmp_path, 'other', ['another benchmark question'], method='ngram')

        before = {row['sample_id']: (row['is_contaminated'], row['contam_source'])
                  for row in store.catalog.query() if row['is_contaminated']}
        result = _decontaminate_catalog(store, against=against, workers=workers, batch_size=1)

        assert result['scanned'] == 4
        assert result['contaminated'] == (1 if against else 2)
        assert result['removed'] == 0
        for sample_id, marker in before.items():
            row = store.catalog.get_sample(sample_id)
            assert (row['is_contaminated'], row['contam_source']) == marker
        assert store.catalog.count(where="is_contaminated = 1 AND contam_source = 'selected'") == 1
    finally:
        store.close()
