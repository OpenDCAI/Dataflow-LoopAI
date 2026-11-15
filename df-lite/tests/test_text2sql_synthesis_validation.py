import sqlite3

import pytest

from loopai.skills.ObtainerCLI.text2sql_pipeline.validation import (
    complete_answer, execute, fanout_issues, parse_sql, signature, unpack_answer,
    question_scope_issues,
    population_check, sql_identity, result_key, result_difference, temporal_issues, evidence_issues,
    quote_draft_identifiers, projection_issues,
)
from loopai.skills.ObtainerCLI.text2sql_pipeline.prompts import TransparentCoTPrompt, BirdQuestionPrompt


@pytest.fixture
def database(tmp_path):
    path = tmp_path / 'books.sqlite'
    con = sqlite3.connect(path)
    con.executescript('''
        CREATE TABLE titles(id INTEGER PRIMARY KEY, title TEXT);
        CREATE TABLE sales(id INTEGER PRIMARY KEY, title_id INTEGER, qty INTEGER);
        CREATE TABLE authors(id INTEGER PRIMARY KEY, name TEXT);
        CREATE TABLE titleauthor(title_id INTEGER, author_id INTEGER, PRIMARY KEY(title_id, author_id));
        INSERT INTO titles VALUES(1, 'Book');
        INSERT INTO sales VALUES(1, 1, 10), (2, 1, 20);
        INSERT INTO authors VALUES(1, 'A'), (2, 'B');
        INSERT INTO titleauthor VALUES(1, 1), (1, 2);
    ''')
    con.close()
    return path


def test_join_fanout_is_detected_and_preaggregation_is_safe(database):
    wrong = '''SELECT t.title, SUM(s.qty) FROM sales s
        JOIN titles t ON s.title_id=t.id
        JOIN titleauthor ta ON t.id=ta.title_id
        JOIN authors a ON ta.author_id=a.id GROUP BY t.id'''
    assert execute(database, wrong) == [('Book', 60)]
    assert fanout_issues(database, wrong)
    assert fanout_issues(database, wrong.replace('SUM(s.qty)', 'SUM(qty)'))
    assert fanout_issues(database, wrong.replace('SUM(s.qty)', 'COUNT(s.id)'))
    correct = '''SELECT t.title, SUM(s.qty) FROM sales s
        JOIN titles t ON s.title_id=t.id GROUP BY t.id'''
    assert execute(database, correct) == [('Book', 30)]
    assert not fanout_issues(database, correct)


@pytest.mark.parametrize('reasoning,reject',[
    ('Alternatively, COUNT(1) would also work, but use COUNT(s.id).',True),
    ("COUNT(*) would count all rows, including those with no match (resulting in 0 for those).",True),
    ('COUNT(1) would not work; it counts an unmatched row.',False),
    ('COUNT(1) would also work if every dimension has a match.',False),
    ('COUNT(1) would also work, if every dimension has a match.',False),
    ('COUNT(1) would also work. Actually COUNT(1) returns one instead of zero.',False),
    ('Count the matching non-null key, so unmatched dimensions have zero.',False),
])
def test_count_claims_use_real_zero_group_counterexamples_and_keep_corrected_exploration(database,reasoning,reject):
    from loopai.skills.ObtainerCLI.text2sql_pipeline.validation import count_reasoning_issues,count_equivalence_facts
    sql='SELECT a.name,COUNT(s.id) FROM authors a LEFT JOIN sales s ON s.title_id=a.id GROUP BY a.id'
    before=execute(database,sql)
    assert before==[('A',2),('B',0)]
    facts=count_equivalence_facts(database,sql)
    assert len(facts)==1
    assert execute(database,facts[0]['counterexample_SQL'])==[('A',2),('B',1)]
    assert bool(count_reasoning_issues(database,reasoning,sql)) is reject
    assert execute(database,sql)==before


def test_count_equivalence_on_existing_matches_is_not_falsely_rejected(database):
    from loopai.skills.ObtainerCLI.text2sql_pipeline.validation import count_reasoning_issues
    base='SELECT a.name,COUNT(s.id) FROM authors a LEFT JOIN sales s ON s.title_id=a.id WHERE a.id=1 GROUP BY a.id'
    assert not count_reasoning_issues(database,'COUNT(1) would also work.',base)
    inner=base.replace('LEFT JOIN','INNER JOIN')
    assert not count_reasoning_issues(database,'COUNT(1) would also work.',inner)


def test_bag_and_order_equivalence():
    assert signature([(1,), (1,)]) != signature([(1,)])
    assert signature([(1,), (2,)]) == signature([(2,), (1,)])
    assert signature([(1,), (2,)], True) != signature([(2,), (1,)], True)


def test_durable_execution_groups_preserve_numeric_equality_without_losing_duplicates():
    assert result_key([(30,)]) == result_key([(30.0,)])
    assert result_key([(1,),(2.0,)]) == result_key([(2,),(1.0,)])
    assert result_key([(1,),(1,)]) != result_key([(1,)])
    assert result_key([(1,),(2,)], True) != result_key([(2,),(1,)], True)
    assert result_key([('1',)]) != result_key([(1,)])


def test_alternative_result_differences_expose_rows_beyond_identical_previews():
    original=[(i,) for i in range(100)]+[(100,),(100,)]
    filtered=[(i,) for i in range(100)]
    assert original[:12]==filtered[:12]
    diff=result_difference(filtered,original)
    assert diff['candidate_only_rows']==0 and diff['alternative_only_rows']==2
    assert diff['alternative_only_preview']==[{'row':(100,),'multiplicity':2}]


def test_cot_preserved_and_final_sql_separate():
    msg = {'reasoning_content': 'We count the rows in sales.', 'content': '```sql\nSELECT COUNT(*) FROM sales\n```'}
    answer = complete_answer(msg, 'stop')
    reasoning, sql = unpack_answer(answer)
    assert reasoning == msg['reasoning_content']
    assert sql == 'SELECT COUNT(*) FROM sales'
    assert answer.count('<think>') == answer.count('</think>') == 1
    assert complete_answer({'reasoning': msg['reasoning_content'], 'content': msg['content']}, 'stop') == answer
    with pytest.raises(ValueError, match='Conflicting'):
        complete_answer({**msg, 'reasoning': 'different trace'}, 'stop')


@pytest.mark.parametrize('message,finish', [
    ({'content': '<think>still thinking'}, 'length'),
    ({'content': 'SELECT 1'}, 'stop'),
    ({'reasoning_content': 'Done.', 'content': 'Here is the answer: SELECT 1'}, 'stop'),
    ({'reasoning_content': 'Done.', 'content': '```sql\nSELECT 1\n```\nHope this helps.'}, 'stop'),
    ({'content': '<think>unfinished'}, 'stop'),
])
def test_incomplete_or_contaminated_answers_are_rejected(message, finish):
    with pytest.raises(ValueError): complete_answer(message, finish)


@pytest.mark.parametrize('sql', ['DELETE FROM sales', 'SELECT 1; DELETE FROM sales', 'PRAGMA writable_schema=ON'])
def test_mutation_is_rejected(database, sql):
    with pytest.raises(ValueError): execute(database, sql)
    assert execute(database, 'SELECT COUNT(*) FROM sales') == [(2,)]


def test_reserved_identifier_repair_is_draft_only_and_preserves_literals(database):
    con=sqlite3.connect(database)
    con.executescript('CREATE TABLE "transaction"(id INTEGER PRIMARY KEY, label TEXT); '
                      "INSERT INTO \"transaction\" VALUES(1,'Good'),(2,'good');")
    con.close()
    source="SELECT label, 'FROM transaction' FROM transaction WHERE label='Good'"
    with pytest.raises(sqlite3.OperationalError): execute(database,source)
    repaired=quote_draft_identifiers(source)
    assert execute(database,repaired)==[('Good','FROM transaction')]
    assert "'Good'" in repaired and "'FROM transaction'" in repaired
    answer=complete_answer({'reasoning':'Use the table named in the schema.','content':source},'stop')
    assert unpack_answer(answer)[1]==source  # No silent rewriting of a training answer.


def test_canonical_category_context_depends_only_on_task_and_keeps_whole_domains():
    from loopai.skills.ObtainerCLI.text2sql_pipeline.metadata import task_categories
    from loopai.skills.ObtainerCLI.text2sql_pipeline.prompts import CanonicalPrompt
    values={'book_language.language_name':['English','British English','United States English'],
            'location.locationcity':['Boston','Los Angeles'],
            'employee.firstname':['UnrelatedPersonName']}
    question='Count English books in all cities.'
    picked=task_categories(values,question,'')
    assert picked=={k:v for k,v in values.items() if not k.startswith('employee.')}
    fields={(question,''):['city','number of English books']}
    teacher=TransparentCoTPrompt('FULL_SCHEMA',values,fields)
    a=teacher.build_prompt('ignored',question,'SECRET_REFERENCE_A','')
    b=teacher.build_prompt('ignored',question,'SECRET_REFERENCE_B','')
    exported=CanonicalPrompt('FULL_SCHEMA',values,fields).build_prompt('ignored',question,'','sqlite')
    assert a==b==exported and 'SECRET_REFERENCE' not in a
    assert 'British English' in a and 'Los Angeles' in a and 'UnrelatedPersonName' not in a
    assert 'Required answer fields, in order: ["city", "number of English books"]' in a
    assert task_categories({'HOF.category':['Player','Builder']},'Which Hall of Fame players won both awards?','') == {'HOF.category':['Player','Builder']}


def test_ranking_metric_is_not_automatically_an_answer_column():
    wrong='SELECT territory,SUM(creditLimit) FROM customers GROUP BY territory ORDER BY SUM(creditLimit) DESC LIMIT 1'
    right='SELECT territory FROM customers GROUP BY territory ORDER BY SUM(creditLimit) DESC LIMIT 1'
    assert projection_issues(wrong,['territory'])
    assert not projection_issues(right,['territory'])
    assert not projection_issues(wrong,['territory','total credit limit'])
    assert not projection_issues('SELECT COUNT(*) FROM customers',['number of customers'])
    assert projection_issues('SELECT customers.* FROM customers',['customer name'])


def test_draft_auxiliary_context_is_bounded_without_trimming_training_definitions():
    from loopai.skills.ObtainerCLI.text2sql_pipeline.metadata import draft_context
    from loopai.skills.ObtainerCLI.text2sql_pipeline.serving import tokenizer
    tok=tokenizer()
    ddl='CREATE TABLE facts(id INTEGER PRIMARY KEY, amount REAL);'
    docs={f'facts.amount_{i}':'Official unit definition. '*60 for i in range(100)}
    schema=ddl+'\nOfficial TRAIN column meanings:\n'+'\n'.join(f'{k}: {v}' for k,v in docs.items())
    seed={'sample_id':'budget','raw_schema':ddl,'schema':schema,'column_metadata':docs,
          'database_values':{f'facts.state_{i}':['CA','NY','MA'] for i in range(100)}}
    draft=draft_context(seed,[],tok)
    assert ddl in draft and 'NOT exhaustive' in draft and len(tok.encode(draft))<1600
    canonical=TransparentCoTPrompt(schema).build_prompt('unused','Question','SECRET','')
    assert all(value in canonical for value in docs.values())
    assert 'facts.amount_99' in canonical and 'SECRET' not in canonical


def test_canonical_answer_prompt_does_not_leak_reference():
    prompt = TransparentCoTPrompt().build_prompt('SCHEMA', 'QUESTION', 'SECRET_REFERENCE_SQL', 'EVIDENCE')
    assert 'SECRET_REFERENCE_SQL' not in prompt
    assert all(x in prompt for x in ['SCHEMA', 'QUESTION', 'EVIDENCE'])


def test_native_question_prompt_contract():
    prompt, question_type = BirdQuestionPrompt('SCHEMA').build_prompt('SELECT 1', 'db', {}, 'sqlite')
    assert 'SELECT 1' in prompt and 'SCHEMA' in prompt
    assert question_type == 'BIRD_concise'


def test_native_voting_requires_two_matching_complete_answers(database):
    import pandas as pd
    from loopai.skills.ObtainerCLI.text2sql_pipeline.pipeline import StrictCoTVote, execution_groups

    class Storage:
        def __init__(self, rows): self.frame = pd.DataFrame(rows)
        def read(self, kind): return self.frame
        def write(self, frame): self.frame = frame

    def answer(sql): return f'<think>\nCompute the required query on the supplied table.\n</think>\n```sql\n{sql}\n```'

    # The official frozenset voting would collapse the duplicate 1 rows.
    wrong = {'sample_id': 'duplicates', 'database_path': str(database), 'db_id': 'books',
             'SQL': 'SELECT 1 FROM sales',
             'cot_responses': [answer('SELECT 1'), answer('SELECT 1'), 'truncated']}
    vote = StrictCoTVote.__new__(StrictCoTVote)
    storage = Storage([wrong])
    vote.run(storage)
    assert storage.frame.empty
    assert vote.decisions[0]['reference_matching_votes'] == 0
    # One reference-matching candidate is insufficient, even when others fail.
    wrong['cot_responses'] = [answer('SELECT 1 FROM sales'), '', 'truncated']
    storage = Storage([wrong]); vote.run(storage)
    assert storage.frame.empty
    correct = {**wrong, 'SQL': 'SELECT SUM(qty) FROM sales',
               'cot_responses': [answer('SELECT SUM(qty) FROM sales'), answer('SELECT 10 + 20'), 'truncated']}
    # Agreement alone cannot replace a grounded semantic check.
    storage = Storage([correct]); vote.run(storage)
    assert storage.frame.empty
    groups, _ = execution_groups(correct)
    correct['candidate_audits'] = {key: {'correct': True, 'reasoning_valid': True,
        'bird_style': True, 'issues': []} for key in groups}
    storage = Storage([correct]); vote.run(storage)
    assert len(storage.frame) == 1
    assert storage.frame.iloc[0]['vote_evidence']['reference_matching_votes'] == 2
    assert execute(database,unpack_answer(storage.frame.iloc[0]['cot_reasoning'])[1]) == [(30,)]


@pytest.fixture
def city_database(tmp_path):
    path = tmp_path / 'cities.sqlite'
    con = sqlite3.connect(path)
    con.executescript('''CREATE TABLE location(id INTEGER PRIMARY KEY, city TEXT, state TEXT);
        CREATE TABLE employee(id INTEGER PRIMARY KEY, location_id INTEGER REFERENCES location(id), performance TEXT);
        INSERT INTO location VALUES(1,'Boston','MA'),(2,'Los Angeles','CA'),(3,'Salt Lake City','UT');
        INSERT INTO employee VALUES(1,1,'Good'),(2,1,'Good'),(3,3,'Poor');''')
    con.close()
    return path


def test_each_city_count_requires_zero_groups_and_respects_dimension_filters(city_database):
    wrong = "SELECT l.city,COUNT(*) FROM employee e JOIN location l ON e.location_id=l.id WHERE e.performance='Good' GROUP BY l.city"
    correct = "SELECT l.city,COUNT(e.id) FROM location l LEFT JOIN employee e ON e.location_id=l.id AND e.performance='Good' GROUP BY l.city"
    check = population_check(city_database, 'How many Good employees are in each city?', wrong)
    assert check['checked'] and check['expected_groups'] == 3 and check['actual_groups'] == 1
    assert check['missing_groups'] == ['Los Angeles', 'Salt Lake City'] and check['issues']
    assert not population_check(city_database, 'List each city and its Good employee count.', correct)['issues']
    assert not population_check(city_database, 'Count Good employees for cities with Good employees.', wrong)['checked']
    restricted = wrong.replace("e.performance='Good'", "e.performance='Good' AND l.state='MA'")
    assert not population_check(city_database, 'How many Good employees are in each city in Massachusetts?', restricted)['issues']
    assert not population_check(city_database, 'List each city with at least one Good employee and their count.', wrong)['checked']
    ambiguous=wrong.replace('GROUP BY l.city','GROUP BY l.id,l.city')
    check=population_check(city_database,'List cities with the number of Good employees.',ambiguous)
    assert check['checked'] and check['needs_clarification'] and check['issues']
    pk_only=wrong.replace('GROUP BY l.city','GROUP BY l.id')
    check=population_check(city_database,'List cities with the number of Good employees.',pk_only)
    assert check['checked'] and check['actual_groups']==1 and check['expected_groups']==3 and check['needs_clarification']
    assert not population_check(city_database,'List cities with at least one Good employee and their counts.',ambiguous)['issues']


def test_correct_zero_aware_branch_can_survive_a_wrong_synthetic_reference(city_database):
    import pandas as pd
    from loopai.skills.ObtainerCLI.text2sql_pipeline.pipeline import StrictCoTVote, execution_groups
    class Storage:
        def __init__(self, row): self.frame = pd.DataFrame([row])
        def read(self, kind): return self.frame
        def write(self, frame): self.frame = frame
    def answer(sql): return f'<think>\nPreserve every city and count matching employee keys, including zero matches.\n</think>\n```sql\n{sql}\n```'
    wrong = "SELECT l.city,COUNT(*) FROM employee e JOIN location l ON e.location_id=l.id WHERE e.performance='Good' GROUP BY l.city"
    correct = "SELECT l.city,COUNT(e.id) FROM location l LEFT JOIN employee e ON e.location_id=l.id AND e.performance='Good' GROUP BY l.city"
    row = {'sample_id':'population','database_path':str(city_database),'SQL':wrong,
           'question':'List each city and its Good employee count.',
           'cot_responses':[answer(wrong)]*3+[answer(correct)]*2}
    groups, failures = execution_groups(row)
    assert len(groups) == 1 and len(failures) == 3
    row['candidate_audits'] = {key:{'correct':True,'reasoning_valid':True,'bird_style':True,'issues':[]} for key in groups}
    vote = StrictCoTVote.__new__(StrictCoTVote); storage = Storage(row); vote.run(storage)
    assert len(storage.frame) == 1
    selected = storage.frame.iloc[0]
    assert selected['result_rows'] == 3 and not selected['vote_evidence']['selected_matches_reference']
    assert selected['vote_evidence']['selected_matching_votes'] == 2
    assert selected['vote_evidence']['reference_matching_votes'] == 0


def test_semantically_conflicting_result_groups_are_not_resolved_by_majority(database):
    import pandas as pd
    from loopai.skills.ObtainerCLI.text2sql_pipeline.pipeline import StrictCoTVote, execution_groups
    def answer(sql): return f'<think>\nUse the stated measure.\n</think>\n```sql\n{sql}\n```'
    row = {'sample_id':'ambiguous','database_path':str(database),'SQL':'SELECT SUM(qty) FROM sales',
           'cot_responses':[answer('SELECT SUM(qty) FROM sales')]*3+[answer('SELECT COUNT(*) FROM sales')]*2}
    groups,_=execution_groups(row)
    row['candidate_audits']={key:{'correct':True,'reasoning_valid':True,'bird_style':True,'issues':[]} for key in groups}
    class Storage:
        def __init__(self): self.frame=pd.DataFrame([row])
        def read(self, kind): return self.frame
        def write(self, frame): self.frame=frame
    storage=Storage();vote=StrictCoTVote.__new__(StrictCoTVote);vote.run(storage)
    assert storage.frame.empty
    assert vote.decisions[0]['semantically_approved_result_groups']==2


def test_sql_dedup_handles_aliases_but_preserves_filters_multiplicity_and_order():
    a="SELECT l.city, COUNT(*) AS count_good FROM employee e JOIN location l ON e.location_id=l.id WHERE e.performance='Good' GROUP BY l.city ORDER BY count_good DESC"
    b="SELECT location.city, COUNT(*) AS n FROM employee JOIN location ON employee.location_id=location.id WHERE employee.performance='Good' GROUP BY location.city ORDER BY n DESC"
    assert sql_identity(a)==sql_identity(b)
    assert sql_identity(a)!=sql_identity(a.replace("'Good'", "'good'"))
    assert sql_identity(a)!=sql_identity(a.replace('COUNT(*)', 'COUNT(DISTINCT e.id)'))
    assert sql_identity(a)!=sql_identity(a.replace('DESC', 'ASC'))


def test_authoritative_column_meanings_reach_canonical_cot_without_gold(tmp_path, database):
    import json
    from loopai.skills.ObtainerCLI.text2sql_pipeline.metadata import enrich_seeds, review_context
    docs = tmp_path / 'database_description'
    docs.mkdir()
    (docs / 'institutions.csv').write_text(
        'original_column_name,column_name,column_description,data_format,value_description\n'
        'grad_100_value,graduation 100 value,Percentage completing within 100 percent of expected time,real,percent\n')
    path = tmp_path / 'seeds.jsonl'
    seed = {'db_id': 'db', 'database_path': str(database), 'schema': 'CREATE TABLE institutions(grad_100_value REAL);',
            'database_description_path': str(docs)}
    path.write_text(json.dumps(seed) + '\n')
    row = enrich_seeds([seed], path)[0]
    prompt = TransparentCoTPrompt(row['schema']).build_prompt('raw schema', 'Question', 'SECRET_SQL', '')
    assert '100 percent of expected time' in prompt
    assert '150 percent' not in prompt and 'SECRET_SQL' not in prompt
    assert row['metadata_sources'][0]['sha256']
    row['SQL'] = 'SELECT grad_100_value FROM institutions'
    assert '100 percent of expected time' in review_context(row)


def test_scope_distinguishes_extreme_from_full_ranking():
    sql = 'SELECT carrier, AVG(delay) FROM flights GROUP BY carrier ORDER BY AVG(delay) DESC'
    assert question_scope_issues('Which airline has the highest average delay?', sql)
    assert not question_scope_issues('Rank all airlines by average delay, highest first.', sql)
    assert not question_scope_issues('Which airline has the highest average delay?', sql + ' LIMIT 1')


def test_claimed_execution_is_not_accepted_as_genuine_cot():
    with pytest.raises(ValueError, match='verification action'):
        complete_answer({'reasoning_content': 'Testing shows this query works.', 'content': 'SELECT 1'}, 'stop')


def test_reproducible_dates_and_domain_evidence_do_not_leak_filter_recipes():
    assert temporal_issues("SELECT DATE('now','-30 days')")
    assert temporal_issues('SELECT CURRENT_TIMESTAMP')
    assert temporal_issues("SELECT strftime('%Y','now')")
    assert not temporal_issues("SELECT DATE('2005-06-01','-30 days')")
    assert not temporal_issues("SELECT name FROM status WHERE name='now'")
    assert evidence_issues('institution_details.awards_per_value > awards_per_state_value indicates higher completions.')
    assert not evidence_issues('DEP_DELAY > 0 indicates delayed flights.')
    assert not evidence_issues('awards_per_value is completions per 100 FTE; awards_per_state_value is the state/sector average.')
    assert not evidence_issues('Revenue = quantity × price; graduate percentage = graduates / entrants × 100.')


def test_native_correspondence_parser_accepts_bare_yes_without_false_positives():
    from loopai.skills.ObtainerCLI.text2sql_pipeline.pipeline import SQLiteCorrespondenceFilter
    f = SQLiteCorrespondenceFilter.__new__(SQLiteCorrespondenceFilter)
    for text in ['YES', 'yes', '```\nYES\n```', '```text\nYES\n```']:
        assert f._parse_consistency_response(text)
    for text in ['NO', 'Not YES', '```\nNO, not YES\n```', None]:
        assert not f._parse_consistency_response(text)


def test_small_category_profiles_preserve_regional_variants(database):
    from loopai.skills.ObtainerCLI.text2sql_pipeline.metadata import category_profiles
    con = sqlite3.connect(database)
    con.executescript('''CREATE TABLE language(name TEXT);
        INSERT INTO language VALUES('English'), ('United States English'), ('British English');''')
    con.close()
    assert category_profiles(str(database))['language.name'] == ['British English', 'English', 'United States English']


@pytest.mark.parametrize('stage', ['correspondence', 'specification', 'candidate_audit', 'audit', 'cot'])
def test_format_recovery_is_bounded_and_never_coaches_canonical_answer_generation(tmp_path, monkeypatch, stage):
    import json
    from types import SimpleNamespace
    from loopai.skills.ObtainerCLI.text2sql_pipeline import serving
    audit = json.dumps({'correct':True,'reasoning_valid':True,'bird_style':True,'difficulty':'simple','issues':[],
                        'claim_checks':[{'source_id':0,'verdict':'supported','basis':'Test fixture schema'}]})
    spec=json.dumps({'answer_fields':['territory'],'unambiguous':True,'issues':[]})
    final = {'correspondence':'YES','specification':spec,'candidate_audit':audit,'audit':audit,'cot':'```sql\nSELECT 1\n```'}[stage]
    bad = final + '\nExtra explanation.'
    calls=[]
    def post(url, **kwargs):
        calls.append(kwargs['json'])
        response={'choices':[{'finish_reason':'stop','message':{'reasoning':'Derive the requested result.',
                                                              'content':bad if len(calls)==1 else final}}]}
        return SimpleNamespace(status_code=200,raise_for_status=lambda:None,json=lambda:response)
    monkeypatch.setattr(serving,'tokenizer',lambda:SimpleNamespace(apply_chat_template=lambda *a,**k:[1,2,3]))
    monkeypatch.setattr(serving.time,'sleep',lambda _:None)
    teacher=serving.Teacher.__new__(serving.Teacher)
    teacher.stage=stage;teacher.full_answer=stage=='cot';teacher.context_tokens=16384 if stage=='cot' else 8192
    teacher.output_cap=4096;teacher.configs={};teacher.api_url='http://unit-test.invalid';teacher.headers={}
    teacher.timeout=(1,1);teacher.session=SimpleNamespace(post=post);teacher.audit_file=tmp_path/'requests.jsonl'
    canonical=[{'role':'user','content':'Canonical task and necessary schema.'}]
    if stage=='audit':
        canonical[0]['content'] += '\nCandidate and diagnostics follow:\n' + json.dumps(
            {'reasoning_units':[{'id':0,'text':'Derive the requested result.'}]})
    original_content=canonical[0]['content']
    _,answer=teacher._api_chat_id_retry(0,canonical,'qwen3-32b')
    assert answer and len(calls)==2 and canonical[0]['content']==original_content
    assert calls[0]['messages']==canonical
    if stage=='cot':
        assert calls[1]['messages']==canonical
        assert unpack_answer(answer)[1]=='SELECT 1'
    else:
        assert 'Required response format' in calls[1]['messages'][-1]['content']
    records=[json.loads(l) for l in teacher.audit_file.read_text().splitlines()]
    assert [r['ok'] for r in records]==[False,True]


def test_long_reasoning_is_fully_reviewed_in_overlapping_bounded_segments():
    import json
    from loopai.skills.ObtainerCLI.text2sql_pipeline.audit import reasoning_segments
    from loopai.skills.ObtainerCLI.text2sql_pipeline.serving import tokenizer
    tok=tokenizer()
    reasoning='Preserve every city, including cities with no matching employee. Count the non-null employee key. '*500
    payload={'question':'Count Good employees in each city.','SQL':'SELECT 1','schema':'CREATE TABLE city(id INTEGER PRIMARY KEY);'}
    original=tok.encode(reasoning,add_special_tokens=False)
    parts=reasoning_segments(reasoning,payload,tok,max_input_tokens=1800)
    assert len(parts)>1 and parts[0]['start_token']==0 and parts[-1]['end_token']==len(original)
    end=0
    for part in parts:
        assert part['start_token']<=end and part['end_token']>end
        context=json.loads(part['audit_task'].split('Candidate and diagnostics follow:\n',1)[1])
        assert ''.join(u['text'] for u in context['reasoning_units'])==tok.decode(original[part['start_token']:part['end_token']])
        assert 1<=len(context['reasoning_units'])<=12
        assert part['prompt_tokens']<=1800
        end=part['end_token']
    with pytest.raises(ValueError,match='leaves no room'):
        reasoning_segments(reasoning,payload,tok,max_input_tokens=1)


def test_count_star_fanout_and_group_bound_composite_keys(database):
    unsafe = """SELECT t.title,COUNT(*) FROM sales s
        JOIN titles t ON s.title_id=t.id
        JOIN titleauthor ta ON t.id=ta.title_id
        JOIN authors a ON ta.author_id=a.id GROUP BY t.id"""
    assert fanout_issues(database,unsafe)
    # Within an author group, author_id fixes the second component of the
    # titleauthor composite key; each sale then joins to at most one mapping.
    per_author = unsafe.replace('t.title,COUNT(*)','a.name,SUM(s.qty)').replace('GROUP BY t.id','GROUP BY a.id')
    assert execute(database,per_author)==[('A',30),('B',30)]
    assert not fanout_issues(database,per_author)
    assert not fanout_issues(database,per_author.replace('SUM(s.qty)','COUNT(*)'))


def test_count_star_does_not_silently_accept_duplicate_catalog_join(database):
    con=sqlite3.connect(database)
    con.executescript("""CREATE TABLE catalog(app TEXT,category TEXT);
        CREATE TABLE reviews(app TEXT,sentiment TEXT);
        INSERT INTO catalog VALUES('A','GAME'),('A','GAME'),('B','TOOLS');
        INSERT INTO reviews VALUES('A','Negative'),('B','Negative');""")
    con.close()
    sql='SELECT c.category,COUNT(*) FROM catalog c JOIN reviews r ON c.app=r.app GROUP BY c.category'
    assert execute(database,sql)==[('GAME',2),('TOOLS',1)]
    assert fanout_issues(database,sql)
    from loopai.skills.ObtainerCLI.text2sql_pipeline.metadata import join_grain_facts
    facts=join_grain_facts({'SQL':sql,'database_path':str(database)})
    catalog=next(f for f in facts if f['table']=='catalog')
    assert catalog['observed_unique_nonnull_join_key'] is False
    assert catalog['duplicate_key_examples']==[('A',2)]


def test_scope_and_partial_solution_evidence_are_rejected():
    sql='SELECT category FROM apps GROUP BY category ORDER BY COUNT(*) DESC'
    assert question_scope_issues('Which categories have the highest app count, ordered descending?',sql)
    assert not question_scope_issues('Rank all categories by app count, highest first.',sql)
    assert evidence_issues("2020 is implied by status_date BETWEEN '2020-01-01' AND '2020-12-31'.")
    assert evidence_issues('Country is determined via cust_order.dest_address_id → address → country.')
    assert not evidence_issues("status_value = 'Delivered' means the order was delivered.")


def test_judge_context_includes_unused_cohort_dimensions():
    from loopai.skills.ObtainerCLI.text2sql_pipeline.metadata import review_context
    row={'SQL':'SELECT AVG(rate) FROM institutions','schema':'CREATE TABLE institutions(rate REAL,year INT,gender TEXT);',
         'column_metadata':{'institutions.rate':'Institution rate percentage',
                            'institutions.year':'Cohort year; overlapping observations',
                            'institutions.gender':'B for both genders',
                            'state_sector_grads.grad_rate':'Reported pooled state sector rate'},
         'database_values':{'institutions.gender':['B','F','M']}}
    context=review_context(row)
    assert 'Cohort year' in context and 'B for both genders' in context
    assert 'Reported pooled state sector rate' in context and '"B", "F", "M"' in context


def test_full_trace_review_can_reject_shorter_candidate_without_rewriting(database,monkeypatch,tmp_path):
    from loopai.skills.ObtainerCLI.text2sql_pipeline import pipeline
    from types import SimpleNamespace
    import json
    sql='SELECT SUM(qty) FROM sales'
    def answer(reason): return f'<think>\n{reason}\n</think>\n```sql\n{sql}\n```'
    short=answer('UNSUPPORTED assertion.')
    long=answer('The requested total is the sum of quantities across sale rows, so sum qty.')
    candidates=[{'answer':a,'SQL':sql,'response_index':i,'result_rows':1,'result_preview':[(30,)]}
                for i,a in enumerate([short,long])]
    row={'sample_id':'recovery','database_path':str(database),'question':'What is the total quantity sold?',
         'evidence':'','schema':'CREATE TABLE sales(qty INT);','SQL':sql,'cot_reasoning':short,
         'result_preview':[(30,)],'result_rows':1,'approved_cot_candidates':candidates,'vote_evidence':{}}
    trial=pipeline.DatabaseTrial.__new__(pipeline.DatabaseTrial)
    trial.teachers={'audit':None}
    monkeypatch.setattr(pipeline,'PromptedGenerator',lambda *a,**k:SimpleNamespace())
    def stage(name,operator,rows,**kwargs):
        for r in rows:
            good='UNSUPPORTED' not in r['audit_task']
            context=json.loads(r['audit_task'].split('Candidate and diagnostics follow:\n',1)[1])
            assert 'SQL' not in context
            r['audit_response']=json.dumps({'correct':True,'reasoning_valid':True,'bird_style':True,
                'difficulty':'simple','issues':[],
                'claim_checks':[{'source_id':u['id'],
                    'verdict':'supported' if good else 'contradicted','basis':'Grounded test facts'}
                    for u in context['reasoning_units']]})
        return rows
    trial.stage=stage
    output=trial.review_reasoning([row])[0]
    assert output['cot_reasoning']==long and output['SQL']==sql
    assert output['vote_evidence']['selected_response_index']==1
    assert output['semantic_audit']['reasoning_valid']
    assert [r['passed'] for r in output['reasoning_candidate_audits']]==[False,True]


@pytest.mark.parametrize('status,expected_calls',[(503,3),(401,1)])
def test_transport_backoff_preserves_canonical_task_and_stops_on_auth_failure(tmp_path,monkeypatch,status,expected_calls):
    import json
    import requests
    from types import SimpleNamespace
    from loopai.skills.ObtainerCLI.text2sql_pipeline import serving
    calls,delays=[],[]
    def post(url,**kwargs):
        calls.append(kwargs['json'])
        code=status if len(calls)<3 else 200
        def raise_status():
            if code>=400: raise requests.HTTPError(f'HTTP {code}')
        data=({'detail':'Temporarily unavailable'} if code>=400 else
              {'choices':[{'finish_reason':'stop','message':{'reasoning':'Derive the query.','content':'SELECT 1'}}]})
        return SimpleNamespace(status_code=code,raise_for_status=raise_status,json=lambda:data)
    monkeypatch.setattr(serving,'tokenizer',lambda:SimpleNamespace(apply_chat_template=lambda *a,**k:[1,2,3]))
    monkeypatch.setattr(serving.time,'sleep',lambda n:delays.append(n))
    teacher=serving.Teacher.__new__(serving.Teacher)
    teacher.stage='cot';teacher.full_answer=True;teacher.context_tokens=16384;teacher.output_cap=16384
    teacher.configs={};teacher.api_url='http://unit-test.invalid';teacher.headers={};teacher.timeout=(1,1)
    teacher.session=SimpleNamespace(post=post);teacher.audit_file=tmp_path/'teacher_requests.jsonl'
    task=[{'role':'user','content':'Canonical question and necessary schema.'}]
    _,answer=teacher._api_chat_id_retry(0,task,'qwen3-32b')
    assert len(calls)==expected_calls
    assert all(c['messages']==task for c in calls)
    records=[json.loads(l) for l in teacher.audit_file.read_text().splitlines()]
    assert len({r['call_id'] for r in records})==1
    if status==503:
        assert answer and delays==[2,4] and records[-1]['ok']
    else:
        assert not answer and not delays and records[-1]['transport_failure'] and records[-1]['exhausted']


def test_exhausted_service_failure_is_not_reported_as_quality_filtering(tmp_path):
    import json
    from loopai.skills.ObtainerCLI.text2sql_pipeline.serving import teacher_service_failures
    db=tmp_path/'database';db.mkdir()
    records=[{'call_id':'recovered','stage':'sql','attempt':1,'ok':False,'transport_failure':True,'http_status':503},
             {'call_id':'recovered','stage':'sql','attempt':2,'ok':True},
             {'call_id':'unavailable','stage':'cot','attempt':6,'ok':False,'transport_failure':True,'http_status':503},
             {'call_id':'bad_format','stage':'audit','attempt':2,'ok':False,'transport_failure':False}]
    (db/'teacher_requests.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in records))
    errors=teacher_service_failures(tmp_path)
    assert len(errors)==1 and errors[0]['call_id']=='unavailable' and errors[0]['attempts']==6


def test_empty_draft_repair_keeps_nested_information_need_and_reexecutes(database,monkeypatch):
    from loopai.skills.ObtainerCLI.text2sql_pipeline import pipeline
    from types import SimpleNamespace
    original='SELECT a.name FROM authors a WHERE NOT EXISTS (SELECT 1 FROM titleauthor ta JOIN sales s ON ta.title_id=s.title_id WHERE ta.author_id=a.id AND s.qty>0)'
    repaired=original.replace('s.qty>0','s.qty>20')
    assert execute(database,original)==[] and execute(database,repaired)==[('A',),('B',)]
    row={'sample_id':'repair','database_path':str(database),'SQL':original,'schema':'CREATE TABLE authors(id INTEGER PRIMARY KEY,name TEXT);',
         'target_difficulty':'challenging','objective':'Analyze absence conditions','generation_requirement':'Use NOT EXISTS or EXCEPT.'}
    trial=pipeline.DatabaseTrial.__new__(pipeline.DatabaseTrial);trial.teachers={'sql':None};trial.stages=[];trial.rejects=[]
    monkeypatch.setattr(pipeline,'PromptedGenerator',lambda *a,**k:SimpleNamespace())
    def stage(name,operator,rows,**kwargs):
        assert name=='sql_repair' and len(rows)==1
        assert 'Empty SQL result' in rows[0]['draft_repair_task']
        for r in rows:r['draft_repair_response']=f'```sql\n{repaired}\n```'
        return rows
    trial.stage=stage
    result=trial.prepare_drafts([row])
    assert len(result)==1 and result[0]['target_difficulty']=='challenging'
    assert result[0]['SQL']==repaired and 'NOT EXISTS' in result[0]['SQL']
    assert result[0]['draft_validation_attempts'][0]['SQL']==original
    assert result[0]['draft_validation_attempts'][-1]['passed']
    assert not trial.rejects


def test_draft_repair_samples_actual_values_and_never_sqlite_quoted_missing_columns(database):
    from loopai.skills.ObtainerCLI.text2sql_pipeline.metadata import repair_value_samples
    row={'database_path':str(database),'SQL':'SELECT id FROM sales WHERE qty>999'}
    samples=repair_value_samples(row)
    assert samples['sales.qty']['observed_min_max']==(10,20)
    assert samples['sales.qty']['nonexhaustive_examples']==[10,20]
    row['SQL']='SELECT s.id FROM sales s WHERE s.nonexistent>100'
    assert repair_value_samples(row)=={}


def test_non_iso_dates_are_grounded_in_canonical_context_without_reference_sql(database):
    import json
    from loopai.skills.ObtainerCLI.text2sql_pipeline.metadata import date_storage_profiles,review_context
    from loopai.skills.ObtainerCLI.text2sql_pipeline.prompts import CanonicalPrompt
    con=sqlite3.connect(database)
    con.executescript("""CREATE TABLE flights(FL_DATE DATE,delay REAL);
        INSERT INTO flights VALUES('2018/8/1',10),('2018/8/1',20),('2018/8/2',5);""")
    con.close()
    profiles=date_storage_profiles(str(database))
    assert profiles['flights.FL_DATE']==['2018/8/1','2018/8/2']
    assert execute(database,"SELECT delay FROM flights WHERE FL_DATE='2018-08-01'")==[]
    assert execute(database,"SELECT delay FROM flights WHERE FL_DATE='2018/8/1'")==[(10.0,),(20.0,)]
    schema='CREATE TABLE flights(FL_DATE DATE,delay REAL);\nObserved date storage examples (NOT exhaustive):\n'+json.dumps(profiles)
    question='List delays for flights on August 1, 2018.'
    canonical=CanonicalPrompt(schema).build_prompt('unused',question,'','sqlite')
    actual=TransparentCoTPrompt(schema).build_prompt('unused',question,'SECRET_REFERENCE','')
    assert actual==canonical and '2018/8/1' in actual and 'SECRET_REFERENCE' not in actual
    context=review_context({'SQL':'SELECT delay FROM flights','schema':schema,'date_storage':profiles})
    assert '2018/8/1' in context
    from loopai.skills.ObtainerCLI.text2sql_pipeline.prompts import SQLiteCorrespondencePrompt
    correspondence=SQLiteCorrespondencePrompt(dates=profiles,schema=schema).build_prompt(question,'SELECT delay FROM flights','MALFORMED_NATIVE_SCHEMA')
    assert '2018/8/1' in correspondence and 'MALFORMED_NATIVE_SCHEMA' not in correspondence


@pytest.mark.parametrize('sql',[
    '''WITH totals AS (SELECT title_id,SUM(qty) AS total_qty FROM sales GROUP BY title_id)
       SELECT a.name,SUM(t.total_qty) FROM authors a JOIN titleauthor ta ON a.id=ta.author_id
       JOIN totals t ON ta.title_id=t.title_id GROUP BY a.id''',
    '''SELECT a.name,SUM(t.total_qty) FROM authors a JOIN titleauthor ta ON a.id=ta.author_id
       JOIN (SELECT title_id,SUM(qty) AS total_qty FROM sales GROUP BY title_id) t
       ON ta.title_id=t.title_id GROUP BY a.id''',
    '''WITH totals(key,total_qty) AS (SELECT title_id,SUM(qty) FROM sales GROUP BY 1)
       SELECT a.name,SUM(t.total_qty) FROM authors a JOIN titleauthor ta ON a.id=ta.author_id
       JOIN totals t ON ta.title_id=t.key GROUP BY a.id''',
])
def test_preaggregated_derived_fact_remains_safe_per_author(database,sql):
    assert execute(database,sql)==[('A',30),('B',30)]
    assert not fanout_issues(database,sql)


@pytest.mark.parametrize('source',[
    'SELECT title_id, SUM(qty) AS total_qty FROM sales GROUP BY title_id',
    'SELECT DISTINCT title_id FROM sales',
    'SELECT title_id FROM sales UNION SELECT title_id FROM sales',
])
def test_derived_unique_group_key_does_not_multiply_sales(database,source):
    sql=f'WITH dimension AS ({source}) SELECT SUM(s.qty) FROM sales s JOIN dimension d ON s.title_id=d.title_id'
    assert execute(database,sql)==[(30,)]
    assert not fanout_issues(database,sql)


@pytest.mark.parametrize('source',[
    'SELECT title_id FROM sales',
    'SELECT title_id FROM sales UNION ALL SELECT title_id FROM sales',
])
def test_cte_name_or_projection_does_not_invent_uniqueness(database,source):
    sql=f'WITH dimension AS ({source}) SELECT SUM(s.qty) FROM sales s JOIN dimension d ON s.title_id=d.title_id'
    assert execute(database,sql)[0][0]>30
    assert fanout_issues(database,sql)


def test_cte_scope_resolution_preserves_fact_grain_and_checks_inner_fanout(database):
    unsafe='''WITH dimension AS (SELECT title_id,qty FROM sales)
        SELECT a.name,SUM(d.qty) FROM authors a JOIN titleauthor ta ON a.id=ta.author_id
        JOIN dimension d ON ta.title_id=d.title_id GROUP BY a.id'''
    # Each sale belongs once to each author: lack of a key on the fact CTE
    # does not make aggregating its own rows unsafe at the author grain.
    assert execute(database,unsafe)==[('A',30),('B',30)]
    assert not fanout_issues(database,unsafe)
    nested='''WITH totals AS (
        SELECT s.title_id,SUM(s.qty) AS quantity FROM sales s
        JOIN titleauthor ta ON s.title_id=ta.title_id GROUP BY s.title_id)
        SELECT SUM(quantity) FROM totals'''
    assert execute(database,nested)==[(60,)]
    assert fanout_issues(database,nested)


def test_nested_cte_names_resolve_to_their_own_scope(database):
    query='''WITH dimension AS (SELECT title_id FROM sales)
        SELECT SUM(s.qty) FROM sales s JOIN (
            WITH dimension AS (SELECT DISTINCT title_id FROM sales)
            SELECT title_id FROM dimension
        ) d ON s.title_id=d.title_id'''
    assert execute(database,query)==[(30,)]
    assert not fanout_issues(database,query)
    inverse=query.replace('WITH dimension AS (SELECT title_id FROM sales)',
                          'WITH dimension AS (SELECT DISTINCT title_id FROM sales)',1)
    inverse=inverse.replace('WITH dimension AS (SELECT DISTINCT title_id FROM sales)\n            SELECT',
                            'WITH dimension AS (SELECT title_id FROM sales)\n            SELECT')
    assert execute(database,inverse)==[(60,)]
    assert fanout_issues(database,inverse)


def test_group_alias_collision_does_not_invent_a_derived_unique_key(database):
    con=sqlite3.connect(database);con.execute("INSERT INTO authors VALUES(3,'a')");con.commit();con.close()
    sql="""SELECT SUM(s.qty) FROM sales s JOIN
        (SELECT LOWER(name) AS name FROM authors GROUP BY name) d ON d.name='a'"""
    assert execute(database,sql)==[(60,)]
    assert fanout_issues(database,sql)


def test_literal_category_union_preserves_safe_zero_aware_count_without_trusting_duplicate_ctes(database):
    correct="""WITH categories AS (SELECT 1 AS id,'Book' AS title UNION ALL SELECT 2,'Missing')
        SELECT c.title,COUNT(s.id) FROM categories c LEFT JOIN sales s ON c.id=s.title_id
        GROUP BY c.id,c.title"""
    assert execute(database,correct)==[('Book',2),('Missing',0)]
    assert not fanout_issues(database,correct)
    repeated=correct.replace("SELECT 2,'Missing'","SELECT 1,'Book'")
    assert execute(database,repeated)==[('Book',4)]
    assert fanout_issues(database,repeated)


def test_result_profiles_expose_negative_intervals_beyond_preview_and_do_not_hide_nulls():
    from loopai.skills.ObtainerCLI.text2sql_pipeline.validation import result_column_profiles
    rows=[('business',100.0)]*12+[('business',-23.0),('business',None)]
    profile=result_column_profiles(rows)[1]
    assert min(r[1] for r in rows[:12])==100
    assert profile['numeric_min']==-23 and profile['numeric_max']==100
    assert profile['nulls']==1 and profile['distinct_values']==3 and not profile['all_zero']
    assert result_column_profiles([('x',0),('y',0)])[1]['all_zero']


def test_dedup_keeps_sqlite_group_and_having_alias_collisions_distinct(database):
    con=sqlite3.connect(database);con.execute("INSERT INTO authors VALUES(3,'a')");con.commit();con.close()
    group_input='SELECT LOWER(name) AS name,COUNT(*) AS n FROM authors GROUP BY name'
    group_output='SELECT LOWER(name) AS label,COUNT(*) AS n FROM authors GROUP BY LOWER(name)'
    assert signature(execute(database,group_input))!=signature(execute(database,group_output))
    assert sql_identity(group_input)!=sql_identity(group_output)
    assert sql_identity(group_input,database)!=sql_identity(group_output,database)
    having_input="SELECT LOWER(name) AS name FROM authors GROUP BY id HAVING name='a'"
    having_output=having_input.replace("HAVING name='a'","HAVING LOWER(name)='a'")
    assert signature(execute(database,having_input))!=signature(execute(database,having_output))
    assert sql_identity(having_input,database)!=sql_identity(having_output,database)


def test_dedup_normalizes_unambiguous_group_and_having_aliases_with_schema(database):
    a='SELECT title_id AS title,SUM(qty) AS total FROM sales GROUP BY title HAVING total>15 ORDER BY total DESC'
    b='SELECT title_id AS book,SUM(qty) AS amount FROM sales GROUP BY book HAVING amount>15 ORDER BY amount DESC'
    assert execute(database,a)==execute(database,b)==[(1,30)]
    assert sql_identity(a,database)==sql_identity(b,database)


def test_cte_star_aliases_follow_actual_sqlite_column_order(database):
    con=sqlite3.connect(database)
    con.executescript("CREATE TABLE labels(payload TEXT,code INTEGER PRIMARY KEY); INSERT INTO labels VALUES('1',1),('1',2);")
    con.close()
    wrong='WITH d(label,key) AS (SELECT * FROM labels) SELECT SUM(s.qty) FROM sales s JOIN d ON s.title_id=d.label'
    right=wrong.replace('d.label','d.key')
    assert execute(database,wrong)==[(60,)] and fanout_issues(database,wrong)
    assert execute(database,right)==[(30,)] and not fanout_issues(database,right)


@pytest.mark.parametrize('reasoning',[
    'Assuming that the foreign key constraint ensures that App is not null.',
    'A foreign key guarantees a non-null value in the referencing field.',
    'Since it is a foreign key, therefore it cannot be NULL.',
])
def test_unretracted_foreign_key_nonnull_inference_is_rejected(reasoning):
    from loopai.skills.ObtainerCLI.text2sql_pipeline.validation import reasoning_issues
    assert reasoning_issues(reasoning)
    with pytest.raises(ValueError,match='foreign key'):
        complete_answer({'reasoning':reasoning,'content':'SELECT 1'},'stop')


@pytest.mark.parametrize('reasoning',[
    'Foreign keys do not guarantee non-null values.',
    "A foreign key doesn't imply that App is not null.",
    'A foreign key ensures references exist when not null.',
    'The foreign key guarantees non-null values. Actually, foreign keys allow NULL values, so use NOT EXISTS.',
])
def test_negated_conditional_or_explicitly_corrected_constraint_reasoning_is_preserved(reasoning):
    from loopai.skills.ObtainerCLI.text2sql_pipeline.validation import reasoning_issues
    assert not reasoning_issues(reasoning)
    assert unpack_answer(complete_answer({'reasoning':reasoning,'content':'SELECT 1'},'stop'))[0]==reasoning


def test_evidence_query_operations_are_repaired_before_any_final_generation(database,monkeypatch):
    from loopai.skills.ObtainerCLI.text2sql_pipeline import pipeline
    from types import SimpleNamespace
    import json
    row={'sample_id':'evidence','database_path':str(database),'SQL':'SELECT name FROM authors',
         'schema':'CREATE TABLE authors(id INTEGER PRIMARY KEY,name TEXT);',
         'question':'List author names.','evidence':'Filter authors and use the query result.'}
    assert evidence_issues(row['evidence'])
    trial=pipeline.DatabaseTrial.__new__(pipeline.DatabaseTrial);trial.teachers={'question':None}
    monkeypatch.setattr(pipeline,'PromptedGenerator',lambda *a,**k:SimpleNamespace())
    def stage(name,operator,rows,**kwargs):
        assert name=='repair_evidence'
        for r in rows:r['evidence_repair_response']=json.dumps({'question':'List author names.','evidence':''})
        return rows
    trial.stage=stage
    fixed=trial.repair_evidence([row])[0]
    assert fixed['question']==row['question'] and fixed['evidence']==''
    assert fixed['evidence_repair_original']['evidence']==row['evidence']


def test_retrieval_family_does_not_silently_turn_into_an_aggregate(database):
    from loopai.skills.ObtainerCLI.text2sql_pipeline.pipeline import DatabaseTrial
    trial=DatabaseTrial.__new__(DatabaseTrial)
    row={'database_path':str(database),'SQL':'SELECT SUM(qty) FROM sales','query_family':'retrieval'}
    with pytest.raises(ValueError,match='individual records'):trial.validate_draft(row)
    row['SQL']='SELECT qty FROM sales WHERE qty>10'
    trial.validate_draft(row)


def test_grain_facts_measure_filtered_distinct_entity_fields(database):
    from loopai.skills.ObtainerCLI.text2sql_pipeline.metadata import join_grain_facts
    con=sqlite3.connect(database)
    con.executescript("""CREATE TABLE catalog(app TEXT,category TEXT,rating REAL,kind TEXT);
        INSERT INTO catalog VALUES('A','GAME',4,'Free'),('A','GAME',2,'Free'),('B','GAME',5,'Paid');""")
    con.close()
    row={'database_path':str(database),'SQL':"SELECT category,AVG(rating),COUNT(DISTINCT app) FROM catalog WHERE kind='Free' GROUP BY category"}
    facts=join_grain_facts(row)
    app=next(f for f in facts if f.get('join_columns')==['app'])
    assert app['key_role']=='distinct entity field'
    assert app['observed_rows']==2 and app['distinct_key_values']==1
    assert app['observed_unique_nonnull_join_key'] is False
    assert any('Free' in c for c in app['applied_local_conditions'])


@pytest.mark.parametrize('valid_votes,expected',[(2,1),(1,0)])
def test_same_execution_result_does_not_approve_a_rejected_sql_variant(database,valid_votes,expected):
    import pandas as pd
    from loopai.skills.ObtainerCLI.text2sql_pipeline.pipeline import StrictCoTVote,execution_groups,sql_variant_key
    def answer(sql):return f'<think>\nUse the supplied quantity records.\n</think>\n```sql\n{sql}\n```'
    good='SELECT SUM(qty) FROM sales';wrong='SELECT 10+20'
    row={'sample_id':'variants','database_path':str(database),'db_id':'books','SQL':good,
         'cot_responses':[answer(good)]*valid_votes+[answer(wrong)]*2}
    groups,_=execution_groups(row);assert len(groups)==1
    row['candidate_audits']={key:{'correct':True,'bird_style':True,'issues':[]} for key in groups}
    row['candidate_sql_audits']={sql_variant_key(good,database):{'correct':True,'bird_style':True,'issues':[]},
                               sql_variant_key(wrong,database):{'correct':False,'bird_style':True,'issues':['Constant ignores the table']}}
    class Storage:
        def __init__(self):self.frame=pd.DataFrame([row])
        def read(self,kind):return self.frame
        def write(self,frame):self.frame=frame
    storage=Storage();vote=StrictCoTVote.__new__(StrictCoTVote);vote.run(storage)
    assert len(storage.frame)==expected
    assert vote.decisions[0]['executable_candidates']==valid_votes
    if expected:assert unpack_answer(storage.frame.iloc[0]['cot_reasoning'])[1]==good


def test_source_units_preserve_original_text_and_ground_every_claim_even_with_green_flags():
    from loopai.skills.ObtainerCLI.text2sql_pipeline.audit import reasoning_units,grounded_claim_audit
    text=('Use the quantity column.\n\n' + 'Quoted Unicode “names” and SQL COUNT(*) remain intact. '*20)
    units=reasoning_units(text)
    assert ''.join(u['text'] for u in units)==text
    assert len(units)>1 and all(len(u['text'])<=360 for u in units)
    checks=[{'source_id':u['id'],'verdict':'supported','basis':'Schema qty is the quantity.'} for u in units]
    checks[-1]['verdict']='contradicted'
    audit={'correct':True,'reasoning_valid':True,'bird_style':True,'difficulty':'simple','issues':[],
           'claim_checks':checks}
    checked=grounded_claim_audit(audit,units)
    assert not checked['correct'] and not checked['reasoning_valid']
    assert checked['claim_checks'][-1]['quote']==units[-1]['text'] and checked['issues']


@pytest.mark.parametrize('fault',['missing','duplicate','invented','bool_id','changed_quote','no_basis'])
def test_source_unit_audit_cannot_skip_or_replace_original_reasoning(fault):
    from loopai.skills.ObtainerCLI.text2sql_pipeline.audit import grounded_claim_audit
    units=[{'id':0,'text':'Count records. '},{'id':1,'text':'Foreign keys may be NULL.'}]
    checks=[{'source_id':u['id'],'verdict':'supported','basis':'Grounded schema facts.'} for u in units]
    if fault=='missing':checks.pop()
    elif fault=='duplicate':checks[1]['source_id']=0
    elif fault=='invented':checks[1]['source_id']=99
    elif fault=='bool_id':checks[1]['source_id']=True
    elif fault=='changed_quote':checks[1]['quote']='Foreign keys are NOT NULL.'
    elif fault=='no_basis':checks[1]['basis']=' '
    with pytest.raises(ValueError):grounded_claim_audit({'claim_checks':checks},units)


def test_candidate_partitioning_preserves_every_alternative_difference_and_full_context():
    import json
    from loopai.skills.ObtainerCLI.text2sql_pipeline.audit import candidate_review_parts
    from loopai.skills.ObtainerCLI.text2sql_pipeline.serving import tokenizer
    alternatives=[{'SQL':f'SELECT {i} /* '+('term '*220)+'*/','result_rows':1} for i in range(6)]
    payload={'SQL':'SELECT 10','schema':'CREATE TABLE facts(id INTEGER PRIMARY KEY,amount REAL);',
             'question':'What is the total amount?','critical_meaning':'amount is money',
             'alternatives':alternatives,'result_differences':[{'alternative_SQL':a['SQL'],
             'candidate_only_rows':1,'alternative_only_rows':1} for a in alternatives]}
    parts=candidate_review_parts(payload,tokenizer(),max_input_tokens=1800)
    assert len(parts)==6
    actual_alternatives=[];actual_differences=[]
    for part in parts:
        assert part['prompt_tokens']<=1800
        context=json.loads(part['audit_task'].split('Candidate and diagnostics follow:\n',1)[1])
        assert context['schema']==payload['schema'] and context['SQL']==payload['SQL']
        assert context['critical_meaning']==payload['critical_meaning']
        actual_alternatives.extend(context['alternatives']);actual_differences.extend(context['result_differences'])
    assert actual_alternatives==alternatives
    assert actual_differences==payload['result_differences']



@pytest.mark.parametrize('failure',['missing','negative'])
def test_one_good_candidate_partition_cannot_approve_incomplete_or_rejected_comparison(database,monkeypatch,failure):
    import json
    from types import SimpleNamespace
    from loopai.skills.ObtainerCLI.text2sql_pipeline import pipeline
    sql='SELECT SUM(qty) FROM sales'
    row={'sample_id':'parts','database_path':str(database),'schema':'CREATE TABLE sales(qty INT);',
         'question':'What is the total quantity?','evidence':'','SQL':sql,
         'cot_responses':[f'<think>\nSum the quantities.\n</think>\n```sql\n{sql}\n```']}
    trial=pipeline.DatabaseTrial.__new__(pipeline.DatabaseTrial);trial.teachers={'candidate_audit':None};trial.rejects=[]
    monkeypatch.setattr(pipeline,'PromptedGenerator',lambda *a,**k:SimpleNamespace())
    monkeypatch.setattr(pipeline,'candidate_review_parts',lambda *a,**kw:[{'audit_task':'part0'},{'audit_task':'part1'}])
    def stage(name,operator,rows,**kw):
        if failure=='missing': rows=rows[:1]
        for r in rows:
            good=r['review_part_index']==0
            r['audit_response']=json.dumps({'correct':good,'bird_style':True,'difficulty':'simple',
                                           'issues':[] if good else ['Second alternative disproves the candidate']})
        return rows
    trial.stage=stage
    result=trial.review_candidates([row])[0]
    assert not any(a['correct'] for a in result['candidate_sql_audits'].values())
    assert not any(a['correct'] for a in result['candidate_audits'].values())



@pytest.mark.parametrize('stage,prompt_size,window',[('sql',2500,8192),('candidate_audit',6000,8192),('cot',3000,16384)])
def test_teacher_uses_remaining_stage_window_without_an_unnecessary_4k_output_cutoff(tmp_path,monkeypatch,stage,prompt_size,window):
    import json
    from types import SimpleNamespace
    from loopai.skills.ObtainerCLI.text2sql_pipeline import serving
    calls=[]
    def post(url,**kw):
        calls.append(kw['json'])
        content=(json.dumps({'correct':True,'bird_style':True,'difficulty':'simple','issues':[]})
                 if stage=='candidate_audit' else '```sql\nSELECT 1\n```')
        data={'choices':[{'finish_reason':'stop','message':{'reasoning':'Return the requested constant.','content':content}}]}
        return SimpleNamespace(status_code=200,raise_for_status=lambda:None,json=lambda:data)
    entry=SimpleNamespace(model_name='qwen3-32b',base_url='http://unit-test.invalid/v1',maxworker=64,
                          resolved_api_key=lambda:'test-key')
    monkeypatch.setenv('DF_API_KEY','test-key')
    monkeypatch.setattr(serving,'load_starter_system_config_sync',lambda **kw:None)
    monkeypatch.setattr(serving,'StarterModelPool',lambda _:SimpleNamespace(resolve_role_entry=lambda role:(entry,None,None)))
    def base_init(self,**kw):
        self.api_url=kw['api_url'];self.headers={};self.configs={};self.timeout=(1,1)
        self.session=SimpleNamespace(post=post,trust_env=True)
    monkeypatch.setattr(serving.APILLMServing_request,'__init__',base_init)
    monkeypatch.setattr(serving,'tokenizer',lambda:SimpleNamespace(apply_chat_template=lambda *a,**kw:[0]*prompt_size))
    teacher=serving.Teacher(tmp_path,stage,full_answer=stage=='cot')
    _,answer=teacher._api_chat_id_retry(0,[{'role':'user','content':'Canonical input.'}],'qwen3-32b')
    assert answer and len(calls)==1
    assert calls[0]['max_tokens']==window-prompt_size-32
    assert teacher.context_tokens==window
    if stage=='sql': assert calls[0]['max_tokens']>4096


def test_date_only_comparison_does_not_silently_include_boundary_timestamps(database):
    from loopai.skills.ObtainerCLI.text2sql_pipeline.validation import calendar_boundary_facts,calendar_boundary_issues
    con=sqlite3.connect(database)
    con.executescript("""CREATE TABLE publications(id INTEGER PRIMARY KEY,published TEXT);
        INSERT INTO publications VALUES(1,'1991-06-30 00:00:00.0'),(2,'1991-07-01 12:00:00.0'),(3,'1991-06-29');""")
    con.close()
    wrong="SELECT p.id FROM publications p WHERE p.published>'1991-06-30'"
    correct=wrong.replace('p.published>', 'date(p.published)>')
    assert execute(database,wrong)==[(1,),(2,)] and execute(database,correct)==[(2,)]
    facts=calendar_boundary_facts(database,wrong)
    assert facts[0]['different_predicate_rows']==1 and facts[0]['result_changed']
    assert calendar_boundary_issues(database,wrong,'Which publications appeared after June 30, 1991?')
    assert not calendar_boundary_issues(database,correct)
    assert not calendar_boundary_issues(database,wrong,'Which appeared after midnight on June 30, 1991?')
    assert not calendar_boundary_issues(database,wrong.replace("'1991-06-30'","'1991-06-30 00:00:00.0'"))


def test_all_entity_average_includes_zero_totals_without_banning_payer_only_tasks(database):
    from loopai.skills.ObtainerCLI.text2sql_pipeline.validation import zero_total_average_facts,zero_total_average_check
    con=sqlite3.connect(database)
    con.executescript("""CREATE TABLE customers(id INTEGER PRIMARY KEY,country TEXT);
        CREATE TABLE payments(customer_id INT,amount REAL NOT NULL);
        INSERT INTO customers VALUES(1,'A'),(2,'A'),(3,'A');
        INSERT INTO payments VALUES(1,20),(2,10);""")
    con.close()
    wrong="""WITH totals AS (SELECT c.id,c.country,SUM(p.amount) AS total
        FROM customers c JOIN payments p ON c.id=p.customer_id GROUP BY c.id,c.country),
        means AS (SELECT country,AVG(total) AS average FROM totals GROUP BY country)
        SELECT t.id FROM totals t JOIN means m ON t.country=m.country WHERE t.total>m.average"""
    all_entities=wrong.replace('SUM(p.amount) AS total','COALESCE(SUM(p.amount),0) AS total').replace('JOIN payments p','LEFT JOIN payments p')
    assert execute(database,wrong)==[(1,)]
    facts=zero_total_average_facts(database,wrong)
    assert facts[0]['omitted_no_fact_entities']==1
    assert zero_total_average_check(database,'List customers above their country average.','Average across all customers.',wrong)['issues']==[] # result unchanged in this particular data
    # A fourth zero-total customer changes the threshold and returned population.
    con=sqlite3.connect(database);con.execute("INSERT INTO customers VALUES(4,'A')");con.commit();con.close()
    assert execute(database,all_entities)==[(1,),(2,)]
    assert zero_total_average_check(database,'List customers above their country average.','Average across all customers.',wrong)['issues']
    assert not zero_total_average_check(database,'List paying customers above the average of paying customers in their country.','',wrong)['issues']
    assert not zero_total_average_facts(database,all_entities)


def test_declared_constraint_context_never_invents_relationships_or_single_column_keys(database):
    from loopai.skills.ObtainerCLI.text2sql_pipeline.metadata import schema_constraint_summary
    con=sqlite3.connect(database)
    con.executescript('''CREATE TABLE address_status(status_id INTEGER PRIMARY KEY,label TEXT);
        CREATE TABLE customer_address(customer_id INT,address_id INT,status_id INT,
            PRIMARY KEY(customer_id,address_id),FOREIGN KEY(address_id) REFERENCES titles(id));''')
    con.close()
    summary=schema_constraint_summary(str(database))['customer_address']
    assert summary['primary_key_columns']==['customer_id','address_id']
    assert summary['foreign_keys']==[{'column':'address_id','references':['titles','id']}]
    assert 'status_id' in summary['id_columns_without_declared_foreign_keys']
    assert ['customer_id'] not in summary['other_unique_keys']


@pytest.mark.parametrize('reasoning,reject',[
    ("In SQLite, if you have a column in the SELECT that's not in GROUP BY and not aggregated, it will throw an error.",True),
    ('For SQLite, you have to include all non-aggregated columns in GROUP BY.',True),
    ('SQLite does not require all non-aggregated columns in GROUP BY.',False),
    ('Other SQL dialects require grouping all selected columns. SQLite permits bare columns in GROUP BY queries.',False),
    ('For SQLite, you have to include all non-aggregated columns in GROUP BY. Actually SQLite permits bare non-aggregated columns outside GROUP BY.',False),
])
def test_sqlite_dialect_claims_are_checked_against_actual_runtime_behavior(reasoning,reject):
    from loopai.skills.ObtainerCLI.text2sql_pipeline.validation import sqlite_dialect_reasoning_issues
    con=sqlite3.connect(':memory:');con.executescript('CREATE TABLE t(k INT PRIMARY KEY,v TEXT);INSERT INTO t VALUES(1,"A");')
    assert con.execute('SELECT k,v,COUNT(*) FROM t GROUP BY k').fetchall()==[(1,'A',1)]
    con.close()
    assert bool(sqlite_dialect_reasoning_issues(reasoning)) is reject


def test_field_specification_gets_legitimate_schema_but_no_draft_or_review_hints(database,monkeypatch):
    import json
    from types import SimpleNamespace
    from loopai.skills.ObtainerCLI.text2sql_pipeline import pipeline
    row={'sample_id':'spec','question':'List author names ordered by total sales.','evidence':'',
         'schema':'CREATE TABLE authors(id INT,name TEXT);','raw_schema':'CREATE TABLE authors(id INT,name TEXT);',
         'SQL':'SELECT name,SUM(qty) FROM authors','semantic_audit':{'review_hint':'forbidden'}}
    trial=pipeline.DatabaseTrial.__new__(pipeline.DatabaseTrial);trial.teachers={'specification':None}
    monkeypatch.setattr(pipeline,'PromptedGenerator',lambda *a,**kw:SimpleNamespace())
    def stage(name,operator,rows,**kw):
        for r in rows:
            payload=json.loads(r['spec_task'].split('Task follows:\n',1)[1])
            assert set(payload)=={'question','evidence','schema'}
            assert payload['schema']==row['raw_schema']
            assert row['SQL'] not in r['spec_task'] and 'forbidden' not in r['spec_task']
            r['spec_response']=json.dumps({'answer_fields':['author name'],'unambiguous':True,'issues':[]})
        return rows
    trial.stage=stage
    assert trial.specify_tasks([row])[0]['answer_fields']==['author name']
