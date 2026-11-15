import json
import sqlite3

import pytest

from loopai.skills.ObtainerCLI.text2sql_distill.operators import (
    execute, equivalent, extract_sql, SQLExecutionEquivalenceFilter,
)
from loopai.skills.ObtainerCLI.text2sql_distill.sources import (
    read_bird, read_sqale, read_spatial, spatial_blocks, split_sqale_evidence,
)
from loopai.skills.ObtainerCLI.text2sql_distill.serving import native_answer, prompt
from loopai.skills.ObtainerCLI.text2sql_distill.pipeline import select_balanced, memory_storage


@pytest.fixture
def db(tmp_path):
    database = tmp_path / 'demo.sqlite'
    with sqlite3.connect(database) as conn:
        conn.executescript('CREATE TABLE t (id INTEGER, name TEXT);'
                           "INSERT INTO t VALUES (1,'a'),(1,'a'),(2,'b');")
    return database


def test_bags_projection_order_and_numeric_precision(db):
    gold = execute(db, 'SELECT id, name FROM t')
    assert equivalent(execute(db, 'SELECT id, name FROM t ORDER BY id DESC'), gold)
    assert not equivalent(execute(db, 'SELECT DISTINCT id, name FROM t'), gold)
    assert not equivalent(execute(db, 'SELECT name, id FROM t'), gold)
    ordered = execute(db, 'SELECT id, name FROM t ORDER BY id')
    assert not equivalent(execute(db, 'SELECT id, name FROM t ORDER BY id DESC'), ordered)
    assert equivalent(dict(rows=[(0.3,)], width=1), dict(rows=[(0.1+0.2,)], width=1, ordered=False))
    assert not equivalent(dict(rows=[(1000000001.0,)], width=1),
                          dict(rows=[(1000000000,)], width=1, ordered=False))


def test_read_only_multistatement_timeout_and_row_limit(db):
    for sql in ('DELETE FROM t', 'SELECT 1; DROP TABLE t', "SELECT load_extension('/tmp/x')"):
        with pytest.raises(Exception):
            execute(db, sql)
    with pytest.raises(ValueError, match='complete-comparison'):
        execute(db, 'SELECT * FROM t', max_rows=2)
    with pytest.raises(sqlite3.OperationalError, match='interrupted'):
        execute(db, 'WITH RECURSIVE x(a) AS (SELECT 1 UNION ALL SELECT a+1 FROM x) SELECT sum(a) FROM x', timeout=.01)
    assert len(execute(db, 'SELECT * FROM t')['rows']) == 3


def test_extract_only_final_sql_and_preserve_native_channels():
    reasoning = ' Draft:\n```sql\nSELECT 999\n```\nThen correct it. '
    content = '\n```sql\nSELECT 1\n```'
    answer = native_answer(dict(reasoning_content=reasoning, content=content), 'stop')
    assert answer == '<think>' + reasoning + '</think>' + content
    assert extract_sql(answer) == 'SELECT 1'
    for message, finish in ((dict(content=content), 'stop'), (dict(reasoning=reasoning, content=content), 'length')):
        with pytest.raises(ValueError):
            native_answer(message, finish)
    assert extract_sql('<think>draft</think>Explanation:\n```sql\nSELECT 1\n``` extra text') == 'SELECT 1'
    with pytest.raises(ValueError):
        extract_sql('<think>draft</think>```sql\nSELECT 1\n```\n```sql\nSELECT 2\n```')


def test_three_adapters_preserve_native_fields_and_no_gold_prompt(db, tmp_path):
    bird_root = tmp_path / 'bird' / 'demo'
    bird_root.mkdir(parents=True)
    (bird_root / 'demo.sqlite').write_bytes(db.read_bytes())
    bird = tmp_path / 'bird.jsonl'
    question, evidence = 'Original  question?', ' id = 1; original evidence. '
    bird.write_text(json.dumps(dict(db_id='demo', question=question, evidence=evidence, SQL='SELECT name FROM t WHERE id=1'))+'\n')
    row = next(read_bird(dict(questions=str(bird), databases=str(bird_root.parent))))
    assert (row['question'], row['evidence']) == (question, evidence)
    row['reference_sql'] = ['SECRET_REFERENCE_SQL']
    assert 'SECRET_REFERENCE_SQL' not in prompt(row)
    sqale_root = tmp_path / 'sqale'
    sqale_root.mkdir()
    (sqale_root / 'schema_1.db').write_bytes(db.read_bytes())
    sqale = tmp_path / 'sqale.jsonl'
    combined = question + ', evidence: ' + evidence
    sqale.write_text(json.dumps(dict(schema_id='schema_1', question_id='q1', sql='SELECT * FROM t',
        questions=dict(evidence_supported=combined), relevant_tables='["t"]', execution_result='[[1,"a"]]'))+'\n')
    row = next(read_sqale(dict(questions=str(sqale), databases=str(sqale_root))))
    assert (row['question'], row['evidence']) == (question, evidence)
    assert row['metadata']['original_evidence_supported'] == combined
    spatial_root = tmp_path / 'spatial' / 'tourism'
    spatial_root.mkdir(parents=True)
    (spatial_root / 'tourism.sqlite').write_bytes(db.read_bytes())
    text = ('label:G\nquestion:Original question?\nevidence:\nname:an original mapping\n'
            'SQL:SELECT * FROM t %%% SELECT id,name FROM t\nid:s1\n\n'
            'label:G\nquestion:Another?\nevidence:An evidence.\nname:\nSQL:SELECT * FROM t\nid:s2\n')
    (spatial_root / 'QA-tourism-2.txt').write_text(text)
    spatial = list(read_spatial(dict(root=str(spatial_root.parent))))
    assert spatial[0]['evidence'] == ''
    assert len(spatial[0]['reference_sql']) == 2
    assert 'an original mapping' in spatial[0]['schema']
    assert spatial[1]['evidence'] == 'An evidence.'
    assert split_sqale_evidence('No native evidence') == ('', '')


def test_rejection_equivalence_and_publisher_reconstruction(db):
    row = dict(id='a', source='bird', database_path=str(db), reference_sql=['SELECT count(*) FROM t'],
               metadata={}, generated_sql='SELECT count(*) FROM t', extraction_error='')
    checker = SQLExecutionEquivalenceFilter()
    assert checker.check(row)['equivalent']
    assert checker.check(dict(row, generated_sql='SELECT count(DISTINCT id) FROM t'))['reason'] == 'result_mismatch'
    assert checker.check(dict(row, source='sqale', metadata=dict(original_execution_result='[[999]]')))['reason'] == 'reference_execution'
    assert checker.check(dict(row, generated_sql='SELECT missing FROM t'))['reason'] == 'candidate_execution'
    assert not checker.check(dict(row, generated_sql='SELECT id FROM t WHERE 0', reference_sql=['SELECT id FROM t WHERE 0']))['equivalent']


def test_availability_aware_selection():
    rows = [dict(id=f'{source}:{i}', source=source) for source,n in [('bird',100),('sqale',40),('spatial',2)] for i in range(n)]
    picked = select_balanced(rows, 100, dict(bird=70,sqale=28,spatial=2), 42)
    assert len(picked) == len({r['id'] for r in picked}) == 100
    assert {r['source'] for r in picked} == {'bird','sqale','spatial'}
    assert picked == select_balanced(rows,100,dict(bird=70,sqale=28,spatial=2),42)


def test_native_dataflow_operator_chain(db):
    from dataflow.operators.general_text import ContentNullFilter, HashDeduplicateFilter
    from dataflow.operators.core_text import PromptedGenerator
    from loopai.skills.ObtainerCLI.text2sql_distill.operators import SQLAnswerExtractionOperator

    row = dict(id='a', source='bird', question='How many rows?', evidence='Count all rows.',
               database_path=str(db), reference_sql=['SELECT count(*) FROM t'], metadata={}, prompt='q')
    storage = memory_storage([row, dict(row,id='duplicate'), dict(row,id='empty',evidence='')])
    ContentNullFilter().run(storage=storage, input_key='evidence')
    HashDeduplicateFilter().run(storage=storage, input_keys=['database_path','question','evidence'])

    class FakeTeacher:
        def generate_from_input(self, user_inputs, **kwargs):
            return ['<think>Count every row.</think>\n```sql\nSELECT count(*) FROM t\n```' for _ in user_inputs]

    PromptedGenerator(FakeTeacher()).run(storage=storage, input_key='prompt',output_key='answer')
    SQLAnswerExtractionOperator().run(storage=storage)
    SQLExecutionEquivalenceFilter().run(storage=storage)
    output = storage.read('dataframe').to_dict('records')
    assert len(output) == 1
    assert output[0]['question'] == row['question']
    assert output[0]['evidence'] == row['evidence']
    assert output[0]['answer'].startswith('<think>Count every row.</think>')
