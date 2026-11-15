from __future__ import annotations

import csv
import hashlib
import json
import re
import sqlite3
from pathlib import Path

import sqlglot
from sqlglot import exp


def task_categories(values: dict, question: str, evidence: str) -> dict:
    """Select whole categorical domains from task text only, never from an answer."""
    task = question + '\n' + evidence
    selected = {}
    for key, domain in values.items():
        name = key.rsplit('.',1)[-1]
        tokens = re.sub(r'([a-z])([A-Z])', r'\1 \2', name).replace('_',' ').split()
        for suffix in ('city','country','language','performance','award','category','state','type','status'):
            if name.lower().endswith(suffix): tokens.append(suffix)
        names = [t for t in tokens if len(t)>2 and t.lower() not in ('name','code','value')]
        match = any(re.search(r'\b'+(re.escape(t[:-1])+r'(?:y|ies)' if t.lower().endswith('y')
                    else re.escape(t)+r's?')+r'\b', task, re.I) for t in names)
        if not match:
            def value_pattern(value):
                if value.isalpha() and len(value)>2:
                    return re.escape(value[:-1])+r'(?:y|ies)' if value.lower().endswith('y') else re.escape(value)+r's?'
                return re.escape(value)
            match = any(isinstance(v,str) and len(v)>1 and
                re.search(r'(?<!\w)'+value_pattern(v)+r'(?!\w)', task, re.I) for v in domain)
        if match: selected[key] = domain
    return selected


def draft_context(seed: dict, inserts: list[str], tokenizer) -> str:
    """Keep full DDL; budget draft-only auxiliary context to leave thinking room.

    Final training tasks retain ALL authoritative column definitions. These
    small value samples are explicitly non-exhaustive and used only for drafting.
    """
    def priority(key):
        important = re.search(r'grad|fte|rate|percent|level|control|cohort|gender|race|award|amount|price|qty|score|date|year|type|category|status|performance|country|state|city', key, re.I)
        rotate = hashlib.sha256((seed.get('sample_id','')+key).encode()).hexdigest()
        return (not bool(important), rotate)
    meanings = []
    used = 0
    for key, value in sorted(seed.get('column_metadata',{}).items(),key=lambda p:priority(p[0])):
        line = f'{key}: {value}'
        size = len(tokenizer.encode(line))
        if used+size <= 900:
            meanings.append(line);used += size
    samples, used = {}, 0
    for key, domain in sorted(seed.get('database_values',{}).items(),key=lambda p:priority(p[0])):
        if not domain: continue
        offset = int(hashlib.sha256((seed.get('sample_id','')+key).encode()).hexdigest()[:8],16)%len(domain)
        sample = (domain[offset:]+domain[:offset])[:3]
        size = len(tokenizer.encode(json.dumps({key:sample},ensure_ascii=False)))
        if used+size <= 350:
            samples[key]=sample;used+=size
    rows, used = [], 0
    for statement in inserts:
        size = len(tokenizer.encode(statement))
        if used+size <= 300:
            rows.append(statement);used+=size
    return (seed.get('raw_schema',seed['schema'])+'\nSelected authoritative column meanings for drafting:\n'
            +'\n'.join(meanings)+'\nObserved value samples (NOT exhaustive domains):\n'
            +json.dumps(samples,ensure_ascii=False)+'\nObserved date storage examples (NOT exhaustive):\n'
            +json.dumps(seed.get('date_storage',{}),ensure_ascii=False)
            +'\nObserved complete example rows:\n'+'\n'.join(rows))


def enrich_seeds(seeds: list[dict], input_file: Path) -> list[dict]:
    """Use only official TRAIN column documentation, never question/answer examples."""
    manifest = []
    for parent in (input_file.parent, *list(input_file.parents)[:3]):
        path = parent / 'database_manifest.json'
        if path.exists():
            manifest = json.loads(path.read_text())
            break
    by_db = {row['db_id']: row for row in manifest}
    loaded = {}
    for seed in seeds:
        db = seed['db_id']
        if db not in loaded:
            record = by_db.get(db, {})
            if record and Path(record['database_path']).resolve() != Path(seed['database_path']).resolve():
                raise ValueError('Metadata manifest does not match the isolated database')
            source = seed.get('database_description_path')
            if not source and record.get('source_database_path'):
                source = str(Path(record['source_database_path']).parent / 'database_description')
            columns, evidence = {}, []
            if source:
                for file in sorted(Path(source).glob('*.csv')):
                    evidence.append({'path': str(file), 'sha256': hashlib.sha256(file.read_bytes()).hexdigest()})
                    with file.open(encoding='utf-8-sig', errors='replace', newline='') as stream:
                        for row in csv.DictReader(stream):
                            name = (row.get('original_column_name') or '').strip()
                            if not name: continue
                            # Keep authoritative meaning and units; omit verbose sample value catalogues.
                            parts = [(row.get(key) or '').strip() for key in ('column_name', 'column_description', 'value_description')]
                            columns[f'{file.stem}.{name}'] = ' | '.join(part for part in parts if part)[:1000]
            loaded[db] = columns, evidence, schema_constraint_summary(seed['database_path'])
        columns, evidence, constraints = loaded[db]
        seed['raw_schema'] = seed['schema']
        seed['column_metadata'] = columns
        seed['metadata_sources'] = evidence
        seed['schema_constraints'] = constraints
        seed['schema'] = seed['raw_schema'] + '\n\nComplete declared schema constraints (SQLite PRAGMA):\n' + json.dumps(
            constraints,ensure_ascii=False) + '\n\nOfficial TRAIN column meanings:\n' + '\n'.join(
            f'{key}: {value}' for key, value in columns.items())
    return seeds


def schema_constraint_summary(database_path: str) -> dict:
    """Describe actual declarations, independently of questions or SQL answers."""
    con=sqlite3.connect(Path(database_path).resolve().as_uri()+'?mode=ro',uri=True)
    summary={}
    quote=lambda name:'"'+name.replace('"','""')+'"'
    try:
        tables=[r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        for table in tables:
            columns=list(con.execute(f'PRAGMA table_info({quote(table)})'))
            primary=[r[1] for r in sorted(columns,key=lambda r:r[5]) if r[5]]
            foreign=[{'column':r[3],'references':[r[2],r[4]]} for r in con.execute(f'PRAGMA foreign_key_list({quote(table)})')]
            unique=[]
            for index in con.execute(f'PRAGMA index_list({quote(table)})').fetchall():
                if not index[2] or index[4]:continue
                names=[r[2] for r in con.execute(f'PRAGMA index_info({quote(index[1])})')]
                if all(isinstance(n,str) for n in names) and names!=primary:unique.append(names)
            foreign_names={r['column'].lower() for r in foreign}
            nonforeign_ids=[r[1] for r in columns if re.search(r'(?:_id|ID)$',r[1]) and r[1].lower() not in foreign_names and r[1] not in primary]
            summary[table]={'primary_key_columns':primary,'other_unique_keys':unique,'foreign_keys':foreign,
                'declared_not_null_columns':[r[1] for r in columns if r[3]],'id_columns_without_declared_foreign_keys':nonforeign_ids}
    finally:con.close()
    return summary


def review_context(row: dict, *, documentation_budget=1600, category_budget=500) -> str:
    """Expose unused dimensions and competing metric definitions to judges.

    Documentation is budgeted as whole entries, with used columns first. Full
    raw DDL is always present. Final canonical tasks retain all definitions.
    """
    from .serving import tokenizer
    tok = tokenizer()
    tree = sqlglot.parse_one(row['SQL'], read='sqlite')
    names = {c.name.lower() for c in tree.find_all(exp.Column)}
    tables = {t.name.lower() for t in tree.find_all(exp.Table)}
    def priority(key):
        table,name = key.rsplit('.',1)
        return (0 if name.lower() in names else
                1 if table.lower() in tables and re.search(r'year|gender|race|cohort|level|control|status',name,re.I) else
                2 if 'sector' in table.lower() and re.search(r'grad_150_rate|grad_cohort|cohort|year|gender|race',name,re.I) else
                3 if re.search(r'average|avg|sector|state|natl|cohort|grad|award|date|time|price|quantity|purchase|sale|order|payment|balance|unit',key,re.I) else
                4 if table.lower() in tables else 5, key)
    docs, used = [], 0
    for key,value in sorted(row.get('column_metadata',{}).items(),key=lambda pair:priority(pair[0])):
        if priority(key)[0] == 5: continue
        line = f'{key}: {value}'
        size = len(tok.encode(line))
        if used+size <= documentation_budget:
            docs.append(line); used += size
    categories, used = {}, 0
    for key,value in sorted(row.get('database_values',{}).items(),key=lambda pair:priority(pair[0])):
        if priority(key)[0] == 5: continue
        size = len(tok.encode(json.dumps({key:value},ensure_ascii=False)))
        if used+size <= category_budget:
            categories[key]=value;used+=size
    constraints={t:v for t,v in row.get('schema_constraints',{}).items() if t.lower() in tables}
    return (row.get('raw_schema', row['schema']) + '\n\nDeclared constraints for referenced tables:\n'+json.dumps(constraints,ensure_ascii=False)
            + '\n\nSelected official column meanings (not exhaustive):\n' + '\n'.join(docs)
            + '\nObserved complete category sets for selected fields:\n' + json.dumps(categories, ensure_ascii=False)
            + '\nObserved date storage examples (NOT exhaustive):\n' + json.dumps(row.get('date_storage',{}),ensure_ascii=False))


def date_storage_profiles(database_path: str) -> dict:
    """Bounded real textual date examples, independent of any task or SQL answer."""
    from .validation import execute
    from .serving import tokenizer
    con = sqlite3.connect(Path(database_path).resolve().as_uri()+'?mode=ro',uri=True)
    profiles, used = {}, 0
    try:
        tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        for table in tables:
            qt = '"'+table.replace('"','""')+'"'
            for column in con.execute(f'PRAGMA table_info({qt})').fetchall():
                name, kind = column[1], column[2].upper()
                tokens = re.sub(r'([a-z])([A-Z])',r'\1 \2',name).lower().split('_')
                words = set(' '.join(tokens).split())
                if not ('DATE' in kind or 'TIME' in kind or words & {'date','datetime','timestamp'}
                        or name.lower().endswith(('date','datetime','timestamp'))): continue
                qc = '"'+name.replace('"','""')+'"'
                try:
                    values = [r[0] for r in execute(database_path,
                        f'SELECT DISTINCT {qc} FROM {qt} WHERE {qc} IS NOT NULL LIMIT 3',timeout=1,row_limit=3)]
                    if not values or not all(isinstance(v,str) and len(v)<100 and
                            re.match(r'^\d{1,4}[-/]\d{1,2}[-/]\d{1,4}(?:\b|[ T])',v) for v in values): continue
                    entry = {f'{table}.{name}':values}
                    size = len(tokenizer().encode(json.dumps(entry,ensure_ascii=False)))
                    if used+size<=500:
                        profiles.update(entry);used+=size
                except Exception:
                    continue
    finally:
        con.close()
    return profiles


def join_grain_facts(row: dict) -> list[dict]:
    """Measure join/projected/distinct-entity keys, including local task filters.

    Observed multiplicity is data evidence, never a schema uniqueness guarantee.
    Local predicates do not replace other joins or the complete task population.
    """
    from .validation import execute
    from .serving import tokenizer
    tree = sqlglot.parse_one(row['SQL'],read='sqlite')
    facts, seen, used = [], set(), 0
    for select in tree.find_all(exp.Select):
        tables = {t.alias_or_name.lower():t.name for t in select.find_all(exp.Table)
                  if t.find_ancestor(exp.Select) is select}
        con = sqlite3.connect(Path(row['database_path']).resolve().as_uri()+'?mode=ro',uri=True)
        try:
            columns = {}
            for alias,table in tables.items():
                qt='"'+table.replace('"','""')+'"'
                columns[alias]={r[1].lower() for r in con.execute(f'PRAGMA table_info({qt})')}
        finally:
            con.close()
        def owner(column):
            if column.table:
                return column.table.lower() if column.table.lower() in tables else None
            aliases=[a for a,cs in columns.items() if column.name.lower() in cs]
            return aliases[0] if len(aliases)==1 else None
        probes = []
        predicates = [j.args.get('on') for j in select.args.get('joins',[])]
        if select.args.get('where'): predicates.append(select.args['where'].this)
        for predicate in predicates:
            if predicate is None: continue
            keys = {}
            for eq in predicate.find_all(exp.EQ):
                if not isinstance(eq.this,exp.Column) or not isinstance(eq.expression,exp.Column): continue
                if eq.find_ancestor(exp.Select) is not select: continue
                for column in (eq.this,eq.expression):
                    alias=owner(column)
                    if alias: keys.setdefault(alias,set()).add(column.name)
            probes.extend((a,tuple(sorted(cs)),'join key') for a,cs in keys.items())
        for column in select.find_all(exp.Column):
            if column.find_ancestor(exp.Select) is not select: continue
            role = ('distinct entity field' if column.find_ancestor(exp.Distinct) else
                    'projected field' if any(e.unalias() is column for e in select.expressions) else None)
            alias=owner(column)
            if role and alias: probes.append((alias,(column.name,),role))
        for alias,names,role in probes:
            if not all(name.lower() in columns[alias] for name in names): continue
            table=tables[alias]
            conditions=[]
            for predicate in predicates:
                if predicate is None: continue
                terms=predicate.flatten() if isinstance(predicate,exp.And) else [predicate]
                for term in terms:
                    cs=list(term.find_all(exp.Column))
                    if cs and not term.find(exp.Select) and all(owner(c)==alias for c in cs):
                        local=term.copy()
                        for c in local.find_all(exp.Column): c.set('table',None)
                        conditions.append(local.sql(dialect='sqlite'))
            conditions=sorted(set(conditions))
            identity=(table,names,tuple(conditions))
            if identity in seen: continue
            seen.add(identity)
            qt='"'+table.replace('"','""')+'"'
            quoted=['"'+c.replace('"','""')+'"' for c in names]
            selection=','.join(quoted)
            predicate=' AND '.join([c+' IS NOT NULL' for c in quoted]+['('+c+')' for c in conditions])
            fact={'table':table,'alias':alias,'join_columns':list(names),'key_role':role,
                  'scope':'Non-NULL base-table keys under local conditions only; observed uniqueness is not a schema constraint',
                  'applied_local_conditions':conditions}
            try:
                duplicates=execute(row['database_path'],f'SELECT {selection},COUNT(*) FROM {qt} WHERE {predicate} '
                    f'GROUP BY {selection} HAVING COUNT(*)>1 ORDER BY COUNT(*) DESC LIMIT 3',timeout=1,row_limit=3)
                count=execute(row['database_path'],f'SELECT COUNT(*) FROM {qt} WHERE {predicate}',timeout=1,row_limit=1)[0][0]
                distinct=execute(row['database_path'],f'SELECT COUNT(*) FROM (SELECT DISTINCT {selection} '
                    f'FROM {qt} WHERE {predicate})',timeout=1,row_limit=1)[0][0]
                fact.update(observed_unique_nonnull_join_key=not bool(duplicates),duplicate_key_examples=duplicates,
                            observed_rows=count,distinct_key_values=distinct)
            except Exception as exc:
                fact['probe_unavailable']=str(exc)
            size=len(tokenizer().encode(json.dumps(fact,ensure_ascii=False)))
            if used+size>650:
                facts.append({'scope_limit':'Additional measured grain facts omitted from this judge payload budget'})
                return facts
            facts.append(fact);used+=size
    return facts


def repair_value_samples(row: dict) -> dict:
    """Bounded observed values for failed draft filters, never final answers."""
    from .validation import execute
    from .serving import tokenizer
    try:
        tree = sqlglot.parse_one(row.get('SQL',''),read='sqlite')
    except Exception:
        return {}
    if tree is None: return {}
    con = sqlite3.connect(Path(row['database_path']).resolve().as_uri()+'?mode=ro',uri=True)
    table_columns = {}
    try:
        for table in tree.find_all(exp.Table):
            quoted = '"'+table.name.replace('"','""')+'"'
            table_columns[table.name] = {r[1].lower() for r in con.execute(f'PRAGMA table_info({quoted})')}
    finally:
        con.close()
    result, used = {}, 0
    for column in tree.find_all(exp.Column):
        if not (column.find_ancestor(exp.Where) or
                re.search(r'date|time|year',column.name,re.I)):
            continue
        scope = column.find_ancestor(exp.Select)
        tables = {t.alias_or_name.lower():t.name for t in scope.find_all(exp.Table)
                  if t.find_ancestor(exp.Select) is scope} if scope else {}
        if column.table:
            table = tables.get(column.table.lower())
        else:
            owners = [t for t in tables.values() if column.name.lower() in table_columns.get(t,set())]
            table = owners[0] if len(owners)==1 else None
        # SQLite's double-quoted string fallback can otherwise turn a missing
        # identifier into an apparently observed literal value.
        if not table or column.name.lower() not in table_columns.get(table,set()): continue
        key = f'{table}.{column.name}'
        if key in result: continue
        qt = '"'+table.replace('"','""')+'"'
        qc = '"'+column.name.replace('"','""')+'"'
        try:
            samples = execute(row['database_path'],f'SELECT {qc} FROM {qt} WHERE {qc} IS NOT NULL LIMIT 3',timeout=1,row_limit=3)
            bounds = execute(row['database_path'],f'SELECT MIN({qc}),MAX({qc}) FROM {qt}',timeout=1,row_limit=1)
            value = {'nonexhaustive_examples':[r[0] for r in samples], 'observed_min_max':bounds[0]}
            if any(len(str(v))>160 for v in value['nonexhaustive_examples']+list(bounds[0])): continue
            size = len(tokenizer().encode(json.dumps({key:value},ensure_ascii=False)))
            if used+size<=450:
                result[key]=value;used+=size
            if len(result)>=6: break
        except Exception:
            continue
    return result


def category_profiles(database_path: str) -> dict:
    """Document small categorical domains without inventing labels or definitions."""
    from .validation import execute
    con = sqlite3.connect(Path(database_path).resolve().as_uri() + '?mode=ro', uri=True)
    profiles = {}
    try:
        tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        for table in tables:
            quoted_table = '"' + table.replace('"', '""') + '"'
            for column in con.execute(f'PRAGMA table_info({quoted_table})').fetchall():
                if not any(kind in column[2].upper() for kind in ('TEXT', 'CHAR', 'CLOB')):
                    continue
                quoted_col = '"' + column[1].replace('"', '""') + '"'
                try:
                    rows = execute(database_path,
                        f'SELECT DISTINCT {quoted_col} FROM {quoted_table} WHERE {quoted_col} IS NOT NULL LIMIT 33',
                        timeout=0.5, row_limit=33)
                    if rows and len(rows) < 33 and all(len(str(r[0])) < 160 for r in rows):
                        profiles[f'{table}.{column[1]}'] = sorted([r[0] for r in rows], key=str)
                except Exception:
                    # A timeout/high-cardinality column is not represented as an exhaustive domain.
                    continue
    finally:
        con.close()
    return profiles
