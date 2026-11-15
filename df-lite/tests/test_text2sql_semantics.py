import sqlite3

import pytest

from loopai.skills.ObtainerCLI.text2sql_pipeline.semantics import (
    baseline_population_check,calendar_boundary_check,
)


@pytest.fixture
def facts(tmp_path):
    path=tmp_path/'semantics.sqlite';con=sqlite3.connect(path)
    con.executescript('''
        CREATE TABLE customers(id INTEGER PRIMARY KEY,name TEXT,country TEXT);
        CREATE TABLE payments(id INTEGER PRIMARY KEY,customer_id INTEGER,amount REAL NOT NULL);
        INSERT INTO customers VALUES(1,'A','US'),(2,'B','US'),(3,'C','US');
        INSERT INTO payments VALUES(1,1,100),(2,3,150);
        CREATE TABLE publications(id INTEGER PRIMARY KEY,published_at TEXT,genre TEXT);
        INSERT INTO publications VALUES(1,'1991-06-29 00:00:00.0','old'),
            (2,'1991-06-30 00:00:00.0','boundary'),(3,'1991-07-01 00:00:00.0','new');
    ''');con.close();return path


@pytest.mark.parametrize('operator,issue',[('>',True),('<=',True),('=',True),('!=',True),('>=',False),('<',False)])
def test_calendar_cutoff_checks_real_boundary_effects(facts,operator,issue):
    result=calendar_boundary_check(facts,f"SELECT id FROM publications WHERE published_at {operator} '1991-06-30'",
                                   'List publication IDs after June 30, 1991.')
    assert bool(result['issues']) is issue
    if issue:assert result['counterexamples'][0]['result_difference']['candidate_only_rows']+result['counterexamples'][0]['result_difference']['alternative_only_rows']>0


def test_calendar_check_retains_explicit_time_and_no_actual_boundary_effect(facts):
    raw="SELECT id FROM publications WHERE published_at>'1991-06-30'"
    assert not calendar_boundary_check(facts,raw,'After the timestamp midnight.')['issues']
    assert not calendar_boundary_check(facts,raw+" AND genre='new'",'After June 30.')['issues']
    assert not calendar_boundary_check(facts,"SELECT id FROM publications WHERE date(published_at)>'1991-06-30'",'After June 30.')['issues']
    assert calendar_boundary_check(facts,"SELECT id FROM publications WHERE '1991-06-30'<published_at",'After June 30.')['issues']
    assert calendar_boundary_check(facts,"SELECT id FROM publications WHERE published_at BETWEEN '1991-06-29' AND '1991-06-30'",'Through June 30.')['issues']


def query(join,metric):
    return f'''WITH totals AS (
        SELECT c.id,c.name,c.country,{metric} AS total_payment FROM customers c
        {join} payments p ON p.customer_id=c.id GROUP BY c.id,c.name,c.country),
        country_avg AS (SELECT country,AVG(total_payment) AS avg_payment FROM totals GROUP BY country)
        SELECT t.name,t.total_payment FROM totals t JOIN country_avg a ON t.country=a.country
        WHERE t.total_payment>a.avg_payment'''


@pytest.mark.parametrize('join,metric,missing',[
    ('JOIN','SUM(p.amount)',1),
    ('LEFT JOIN','SUM(p.amount)',1),
    ('LEFT JOIN','COALESCE(SUM(p.amount),0)',0),
])
def test_mean_population_tracks_missing_entities_and_null_totals(facts,join,metric,missing):
    sql=query(join,metric)
    result=baseline_population_check(facts,'Compare against the average total for all customers in the same country.',sql)
    assert result['checked']
    assert result['baselines'][0]['expected_entities']==3
    assert result['baselines'][0]['missing_entities']==missing
    assert bool(result['issues']) is bool(missing)


def test_restricted_paying_population_is_not_redefined_as_every_customer(facts):
    sql=query('JOIN','SUM(p.amount)')
    assert not baseline_population_check(facts,'Average totals of paying customers.',sql)['issues']
    assert not baseline_population_check(facts,'Average totals across all customers who made payments.',sql)['issues']


@pytest.mark.parametrize('text,reject',[
    ("In SQLite, if you have a column in the SELECT that's not in GROUP BY and not aggregated, it will throw an error.",True),
    ("In SQLite, if a column is not in GROUP BY, it would raise an error.",True),
    ("SQLite allows bare columns in aggregate queries.",False),
    ("In SQLite, if a column is not in GROUP BY, it will not throw an error.",False),
    ("In SQLite, if a column is not in GROUP BY, it will throw an error. Actually SQLite permits bare columns.",False),
])
def test_bare_column_fact_claims_allow_negation_and_explicit_correction(facts,text,reject):
    from loopai.skills.ObtainerCLI.text2sql_pipeline.reasoning import sqlite_reasoning_issues
    assert bool(sqlite_reasoning_issues(text)) is reject
    con=sqlite3.connect(facts)
    assert con.execute('SELECT name,COUNT(*) FROM customers').fetchone()[1]==3
    con.close()


def test_named_fk_constraint_is_checked_but_conceptual_reference_is_allowed(tmp_path):
    from loopai.skills.ObtainerCLI.text2sql_pipeline.reasoning import declared_relationship_issues
    path=tmp_path/'relationships.sqlite';con=sqlite3.connect(path)
    con.executescript('''CREATE TABLE statuses(id INTEGER PRIMARY KEY);
        CREATE TABLE records(id INTEGER PRIMARY KEY,status_id INTEGER,parent_id INTEGER REFERENCES statuses(id));''')
    con.close();sql='SELECT r.id FROM records r JOIN statuses s ON r.status_id=s.id'
    reference='records.status_id references statuses.id.'
    assert not declared_relationship_issues(path,reference,sql)
    assert declared_relationship_issues(path,reference+" Given the foreign key constraint, it is safe.",sql)
    valid='records.parent_id references statuses.id. Given the foreign key constraint, it is safe.'
    assert not declared_relationship_issues(path,valid,sql)
    prose='records.status_id directly references the id in statuses. Given the foreign key constraint, it is safe.'
    assert declared_relationship_issues(path,prose,sql)
    corrected=reference+' Given the foreign key constraint, it is safe. Actually status_id is not declared as a foreign key.'
    assert not declared_relationship_issues(path,corrected,sql)


@pytest.mark.parametrize('flag,issues',[(True,['']),(True,['An ambiguity']),(False,[])])
def test_specification_issue_protocol_retries_inconsistent_output(tmp_path,monkeypatch,flag,issues):
    import json
    from types import SimpleNamespace
    from loopai.skills.ObtainerCLI.text2sql_pipeline import serving
    calls=[]
    good={'answer_fields':['customer name'],'unambiguous':True,'issues':[]}
    bad={**good,'unambiguous':flag,'issues':issues}
    def post(url,**kw):
        calls.append(kw['json'])
        data={'choices':[{'finish_reason':'stop','message':{'content':json.dumps(bad if len(calls)==1 else good)}}]}
        return SimpleNamespace(status_code=200,raise_for_status=lambda:None,json=lambda:data)
    monkeypatch.setattr(serving,'tokenizer',lambda:SimpleNamespace(apply_chat_template=lambda *a,**kw:[0]*3))
    monkeypatch.setattr(serving.time,'sleep',lambda _:None)
    teacher=serving.Teacher.__new__(serving.Teacher);teacher.stage='specification';teacher.full_answer=False
    teacher.context_tokens=8192;teacher.output_cap=8192;teacher.configs={};teacher.headers={}
    teacher.api_url='http://unit-test.invalid';teacher.timeout=(1,1);teacher.session=SimpleNamespace(post=post)
    teacher.audit_file=tmp_path/'requests.jsonl';prompt='Which customers paid above their country average, sorted by total?'
    _,answer=teacher._api_chat_id_retry(0,[{'role':'user','content':prompt}],'qwen3-32b')
    assert json.loads(answer)==good and len(calls)==2
    assert calls[0]['messages'][0]['content']==prompt
    assert calls[1]['messages'][0]['content'].startswith(prompt)
    assert [json.loads(l)['ok'] for l in teacher.audit_file.read_text().splitlines()]==[False,True]
