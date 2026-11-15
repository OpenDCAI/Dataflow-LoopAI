import json
import sqlite3
from types import SimpleNamespace

import pytest


@pytest.mark.parametrize('oversized_required_context', [False, True])
def test_candidate_review_reduces_optional_context_but_never_drops_required_schema(
    tmp_path, monkeypatch, oversized_required_context,
):
    from loopai.skills.ObtainerCLI.text2sql_pipeline import pipeline

    database = tmp_path / 'sales.sqlite'
    with sqlite3.connect(database) as connection:
        connection.executescript('CREATE TABLE sales(qty INT); INSERT INTO sales VALUES(3),(7);')
    sql = 'SELECT SUM(qty) FROM sales'
    raw_schema = 'CREATE TABLE sales(qty INT);'
    if oversized_required_context:
        raw_schema += '\n/* ' + 'required_schema ' * 10000 + ' */'
    row = {'sample_id': 'large-schema', 'database_path': str(database), 'schema': raw_schema,
           'question': 'What is the total quantity?', 'evidence': '', 'SQL': sql,
           'cot_responses': [f'<think>\nSum the quantities.\n</think>\n```sql\n{sql}\n```']}
    attempted_budgets, requests = [], []

    def context(candidate, *, documentation_budget=1600, category_budget=500):
        attempted_budgets.append((documentation_budget, category_budget))
        return raw_schema + '\nOptional meanings: ' + 'meaning ' * (documentation_budget * 4)

    def stage(name, operator, rows, **kwargs):
        requests.extend(rows)
        for request in rows:
            request['audit_response'] = json.dumps(
                {'correct': True, 'bird_style': True, 'issues': [], 'difficulty': 'simple'})
        return rows

    monkeypatch.setattr(pipeline, 'review_context', context)
    monkeypatch.setattr(pipeline, 'PromptedGenerator', lambda *args, **kwargs: SimpleNamespace())
    trial = pipeline.DatabaseTrial.__new__(pipeline.DatabaseTrial)
    trial.teachers = {'candidate_audit': None}
    trial.rejects = []
    trial.stage = stage
    reviewed = trial.review_candidates([row])[0]

    if oversized_required_context:
        assert attempted_budgets[-1] == (0, 0)
        assert requests == []
        assert not any(a['correct'] for a in reviewed['candidate_sql_audits'].values())
        assert trial.rejects[0]['stage'] == 'candidate_audit_context'
    else:
        assert requests and len(attempted_budgets) > 1
        assert requests[0]['review_context_budget']['documentation_tokens'] < 1600
        for request in requests:
            payload = json.loads(request['audit_task'].split('Candidate and diagnostics follow:\n', 1)[1])
            assert raw_schema in payload['schema']
            assert payload['SQL'] == sql and payload['result_preview'] == [[10]]
            assert 'population_check' in payload and 'calendar_boundary_facts' in payload
            assert request['prompt_tokens'] <= 6000
        assert all(a['correct'] for a in reviewed['candidate_sql_audits'].values())
