from __future__ import annotations

import collections
import hashlib
import math
import re
import sqlite3
import time
from pathlib import Path

import sqlglot
from sqlglot import exp
from sqlglot.optimizer.scope import Scope, traverse_scope


def parse_sql(text: str) -> str:
    """Accept one complete final SQL answer, with no prefatory/suffix prose."""
    text = text.strip()
    if text.startswith('```'):
        match = re.fullmatch(r'```sql\s*\n(.*?)\n```', text, re.S | re.I)
        if not match:
            raise ValueError('Final answer must contain exactly one SQL block')
        text = match.group(1).strip()
    try:
        statements = sqlglot.parse(text, read='sqlite')
    except sqlglot.errors.ParseError as exc:
        raise ValueError('Final answer is not valid standalone SQLite SQL') from exc
    if len(statements) != 1 or not isinstance(statements[0], exp.Query):
        raise ValueError('Expected exactly one SELECT/WITH query')
    if any(statements[0].find(kind) for kind in (exp.Insert, exp.Update, exp.Delete, exp.Create, exp.Drop, exp.Command)):
        raise ValueError('Query contains a non-read-only operation')
    return text


def quote_draft_identifiers(sql: str) -> str:
    """Draft-only syntax repair; never rewrite a retained teacher answer."""
    tree = sqlglot.parse_one(parse_sql(sql),read='sqlite')
    return tree.sql(dialect='sqlite',identify=True)


def projection_issues(sql: str, answer_fields: list[str]) -> list[str]:
    tree = sqlglot.parse_one(parse_sql(sql),read='sqlite')
    columns = tree.selects
    if not columns or any(isinstance(c.unalias(),exp.Star) or
                          isinstance(c.unalias(),exp.Column) and c.unalias().is_star for c in columns):
        return ['Answer projection must list explicit requested fields']
    if len(columns) != len(answer_fields):
        return [f'Answer has {len(columns)} columns but the independent task specification requests {len(answer_fields)}']
    return []


def split_completion(message: dict, finish_reason: str) -> tuple[str, str]:
    if finish_reason != 'stop':
        raise ValueError('Incomplete or truncated completion')
    content = message.get('content') or ''
    primary = message.get('reasoning_content') or ''
    alternative = message.get('reasoning') or ''
    if primary and alternative and primary != alternative:
        raise ValueError('Conflicting reasoning fields')
    reasoning = primary or alternative
    if not isinstance(reasoning, str) or not isinstance(content, str):
        raise ValueError('Reasoning and final content must be text')
    if '<think>' in content or '</think>' in content:
        match = re.fullmatch(r'\s*(?:<think>)?(.*?)</think>\s*(.*?)\s*', content, re.S)
        if not match or reasoning:
            raise ValueError('Malformed or duplicate thinking section')
        reasoning, content = match.groups()
    if any(tag in reasoning + content for tag in ('<think>', '</think>', '<|im_', '<answer>', '</answer>')):
        raise ValueError('Unexpected protocol markers')
    if not content.strip():
        raise ValueError('Missing final answer')
    return reasoning.strip(), content.strip()


def complete_answer(message: dict, finish_reason: str) -> str:
    reasoning, final = split_completion(message, finish_reason)
    if not reasoning:
        raise ValueError('Missing required CoT')
    if re.search(r"\b(?:I|we)\s+(?:tested|ran|executed)\b|\btesting shows\b|\btests? (?:passed|confirmed)\b", reasoning, re.I):
        raise ValueError('CoT claims a verification action unavailable during answer generation')
    issues = reasoning_issues(reasoning)
    if issues:
        raise ValueError('; '.join(issues))
    sql = parse_sql(final)
    return f'<think>\n{reasoning}\n</think>\n```sql\n{sql}\n```'


def sqlite_dialect_reasoning_issues(reasoning: str) -> list[str]:
    """Catch explicit SQLite bare-column error claims, preserving corrections."""
    errors=[]
    for match in re.finditer(r'\bSQLite\b[^.!?\n]{0,450}',reasoning,re.I):
        clause=match.group()
        if not re.search(r'\bGROUP\s+BY\b',clause,re.I):continue
        if re.search(r'does\s+not|doesn\x27t|not\s+require|other\s+(?:SQL\s+)?(?:dialects|engines)',clause,re.I):continue
        wrong=(re.search(r'not\s+in\s+GROUP\s+BY[\s\S]*?\b(?:will|would)\s+(?:throw|raise|cause)\b[^.!?]*\berror\b',clause,re.I)
               or re.search(r'(?:have\s+to|must|need\s+to)\s+include\s+all\s+non[- ]aggregated\s+columns\s+in\s+GROUP\s+BY',clause,re.I))
        if wrong:errors.append(match.start())
    if not errors:return []
    corrections=[m.start() for m in re.finditer(r'\bSQLite\b[^.!?\n]{0,160}?(?:allows?|permits?|accepts?|does\s+not\s+require|is\s+more\s+lenient)[^.!?\n]{0,120}?(?:bare|non[- ]aggregated|GROUP\s+BY)',reasoning,re.I)]
    if corrections and max(corrections)>max(errors):return []
    return ['CoT falsely claims SQLite requires every non-aggregated SELECT column in GROUP BY or rejects bare columns']


def reasoning_issues(reasoning: str) -> list[str]:
    """Reject explicit, unretracted, universally false FK-to-NOT-NULL claims.

    This narrow invariant supplements full semantic review. It does not infer
    nullability from observed data or reject clearly negated/corrected claims.
    """
    dialect_issues=sqlite_dialect_reasoning_issues(reasoning)
    nonnull = r'(?:not\s+(?:allowed\s+to\s+be\s+|be\s+)?null|non[- ]?null|cannot\s+be\s+null|can\x27t\s+be\s+null|no\s+nulls?)'
    causal = r'(?:ensures?|guarantees?|implies|imply|means?|requires?|enforces?|so|therefore|hence)'
    pattern = re.compile(r'\bforeign\s+keys?\b(?P<before>[^\n]{0,150}?)\b(?P<cause>'+causal+r')\b'
                         r'(?P<after>[^\n]{0,100}?)\b'+nonnull+r'\b',re.I)
    incorrect = []
    for match in pattern.finditer(reasoning):
        before,after = match.group('before'),match.group('after')
        if re.search(r"(?:\bnot|\bnever|doesn\x27t|don\x27t|can\x27t|cannot)\s+(?:\w+\s+){0,2}$",before,re.I):
            continue
        if re.search(r'\b(?:if|when|unless)\s+(?:it\s+is\s+)?$',after,re.I):
            continue
        incorrect.append(match.start())
    if not incorrect: return dialect_issues
    correction = (
        r'\bforeign\s+keys?\b[^\n]{0,90}?(?:(?:do(?:es)?\s+not|don\x27t|doesn\x27t|cannot|can\x27t)'
        r'\s+(?:\w+\s+){0,2}(?:imply|ensure|guarantee|require|mean)[^\n]{0,60}'+nonnull+
        r'|(?:allow|permit|can\s+contain|may\s+contain)\s+(?:\w+\s+){0,3}null)')
    corrections = list(re.finditer('(?='+correction+')',reasoning,re.I))
    if corrections and max(m.start() for m in corrections)>max(incorrect): return dialect_issues
    return dialect_issues+['CoT incorrectly infers NOT NULL from a foreign key without a later explicit correction']


def count_equivalence_facts(path, sql):
    """Read-only counterexamples to replacing a column count by COUNT(1).

    These are diagnostic queries, never changes to the original training SQL.
    A difference is evidence for this database; no difference proves no general
    equivalence. Limit probes while making no claim about unexamined counts.
    """
    tree=sqlglot.parse_one(parse_sql(sql),read='sqlite')
    if not any(j.side.upper()=='LEFT' for j in tree.find_all(exp.Join)): return []
    counts=list(tree.find_all(exp.Count))
    eligible=[i for i,c in enumerate(counts) if isinstance(c.this,exp.Column)]
    if not eligible: return []
    original=execute(path,sql)
    facts=[]
    for index in eligible[:4]:
        alternative=tree.copy()
        list(alternative.find_all(exp.Count))[index].replace(exp.Count(this=exp.Literal.number(1)))
        counter_sql=alternative.sql(dialect='sqlite')
        counter=execute(path,counter_sql)
        if signature(original)==signature(counter): continue
        facts.append({'original_count':counts[index].sql(dialect='sqlite'),
                      'replacement_count':'COUNT(1)','counterexample_SQL':counter_sql,
                      'result_difference':result_difference(original,counter)})
    return facts


def count_reasoning_issues(path, reasoning, sql):
    """Reject narrow, explicit COUNT assertions contradicted by actual results.

    Ordinary exploration, conditional claims and later explicit corrections are
    retained. Full independent reasoning review remains necessary beyond these
    two observed forms of false assertion.
    """
    call=r'COUNT\s*\(\s*(?:1|\*)\s*\)'
    patterns=(
        call+r'\s+(?:would|will)\s+also\s+work(?!\s*,?\s*(?:if|when|provided|assuming)\b)\s*(?=[,.;]|$)',
        call+r'[^.!?\n]{0,220}?(?<!not )resulting\s+in\s+0\b',
    )
    claims=[m for pattern in patterns for m in re.finditer(pattern,reasoning,re.I)]
    if not claims: return []
    correction=(call+r'[^.!?\n]{0,120}?(?:\b(?:is\s+wrong|is\s+incorrect|would\s+not\s+work|'
                r'is\s+not\s+equivalent)|\b(?:counts?|returns?|produces?)\b[^.!?\n]{0,70}'
                r'\b(?:one|1)\b[^.!?\n]{0,40}\b(?:instead|not\s+(?:zero|0)))')
    corrections=list(re.finditer(correction,reasoning,re.I))
    if corrections and max(m.start() for m in corrections)>max(m.start() for m in claims): return []
    facts=count_equivalence_facts(path,sql)
    if not facts: return []
    return ['Original CoT asserts COUNT(1)/COUNT(*) preserves zero-aware counts, but replacing '
            'the counted column with COUNT(1) changes actual query results; no explicit correction follows']


def calendar_boundary_facts(path, sql):
    """Measure raw timestamp-vs-calendar-date boundary counterexamples."""
    tree = sqlglot.parse_one(parse_sql(sql), read='sqlite')
    scopes = {id(s.expression): s for s in traverse_scope(tree)}
    predicates = list(tree.find_all(exp.GT, exp.LTE, exp.EQ, exp.NEQ))
    facts = []
    con = sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro', uri=True)
    try:
        for index, predicate in enumerate(predicates):
            column, literal = predicate.this, predicate.expression
            if not isinstance(column, exp.Column) or not isinstance(literal, exp.Literal): continue
            if not literal.is_string or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', literal.this): continue
            scope = scopes.get(id(predicate.find_ancestor(exp.Select)))
            if not scope: continue
            owners = []
            for alias, (_, source) in scope.selected_sources.items():
                if not isinstance(source, exp.Table) or column.table and column.table.lower()!=alias.lower(): continue
                qt = '"'+source.name.replace('"','""')+'"'
                names = {r[1].lower() for r in con.execute(f'PRAGMA table_info({qt})')}
                if column.name.lower() in names: owners.append(source.name)
            if len(owners)!=1: continue
            table = '"'+owners[0].replace('"','""')+'"'
            field = '"'+column.name.replace('"','""')+'"'
            raw = predicate.copy()
            for c in raw.find_all(exp.Column): c.set('table', None)
            day = raw.copy(); day.this.replace(exp.Date(this=day.this.copy()))
            try:
                changed = execute(path, f'SELECT COUNT(*) FROM {table} WHERE date({field}) IS NOT NULL '
                    f'AND (({raw.sql(dialect="sqlite")}) IS NOT ({day.sql(dialect="sqlite")}))', timeout=1)[0][0]
                if not changed: continue
                examples = execute(path, f'SELECT DISTINCT {field} FROM {table} WHERE date({field})={literal.sql()} '
                    f'AND length({field})>10 LIMIT 3', timeout=1)
                if not examples: continue
                alternative = tree.copy()
                target = list(alternative.find_all(exp.GT,exp.LTE,exp.EQ,exp.NEQ))[index]
                target.this.replace(exp.Date(this=target.this.copy()))
                candidate_rows = execute(path, sql)
                counter_sql = alternative.sql(dialect='sqlite')
                counter_rows = execute(path, counter_sql)
                facts.append({'column':f'{owners[0]}.{column.name}', 'raw_predicate':predicate.sql(dialect='sqlite'),
                    'calendar_day_predicate':day.sql(dialect='sqlite'), 'same_day_timestamp_examples':examples,
                    'different_predicate_rows':changed, 'counterexample_SQL':counter_sql,
                    'result_changed':signature(candidate_rows,has_order(sql))!=signature(counter_rows,has_order(sql)),
                    'result_difference':result_difference(candidate_rows,counter_rows),
                    'meaning':'Raw text timestamp comparison to a date-only literal can include/exclude the boundary calendar day.'})
            except Exception as exc:
                facts.append({'raw_predicate':predicate.sql(dialect='sqlite'),'probe_unavailable':str(exc)})
            if len(facts)>=4: break
    finally:
        con.close()
    return facts


def calendar_boundary_issues(path, sql, question=''):
    # An explicitly requested timestamp is different from a calendar-day task.
    if re.search(r'\b\d{1,2}:\d{2}(?::\d{2})?\b|\bmidnight\b',question,re.I): return []
    return [f'Calendar-date boundary differs from raw timestamp comparison: {f["raw_predicate"]}'
            for f in calendar_boundary_facts(path,sql) if f.get('result_changed')]


def zero_total_average_facts(path, sql):
    """Probe averages over per-entity SUMs that silently omit no-fact entities.

    Only the unfiltered two-source dimension-to-fact shape is covered. Whether
    zero totals belong in the requested population remains a task-semantic check.
    """
    tree = sqlglot.parse_one(parse_sql(sql),read='sqlite')
    if not isinstance(tree,exp.Select): return []
    scopes = list(traverse_scope(tree)); facts = []
    for average_scope in scopes:
        for average in average_scope.expression.find_all(exp.Avg):
            if average.find_ancestor(exp.Select) is not average_scope.expression: continue
            if not isinstance(average.this,exp.Column): continue
            name=average.this.name.lower()
            for alias,(_,source) in average_scope.selected_sources.items():
                if not isinstance(source,Scope) or average.this.table and average.this.table.lower()!=alias.lower(): continue
                aggregate=source.expression
                if not isinstance(aggregate,exp.Select) or not aggregate.args.get('group') or aggregate.args.get('where') or aggregate.args.get('having'):continue
                projections=[e for e in aggregate.expressions if e.alias_or_name.lower()==name]
                if len(projections)!=1 or not isinstance(projections[0].unalias(),exp.Sum):continue
                joins=aggregate.args.get('joins',[])
                if len(joins)!=1 or joins[0].side or joins[0].kind.upper() not in ('','INNER'):continue
                from_=aggregate.args.get('from_');dimension=from_.this if from_ else None
                if not isinstance(dimension,exp.Table) or not isinstance(joins[0].this,exp.Table):continue
                dim_alias=dimension.alias_or_name.lower()
                if not any(isinstance(e,exp.Column) and e.table.lower()==dim_alias for e in aggregate.args['group'].expressions):continue
                summed=projections[0].unalias()
                if not isinstance(summed.this,exp.Column) or summed.this.table.lower()!=joins[0].this.alias_or_name.lower():continue
                fact_table=joins[0].this.name
                connection=sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)
                try:
                    qt='"'+fact_table.replace('"','""')+'"'
                    column_info={r[1].lower():r for r in connection.execute(f'PRAGMA table_info({qt})')}
                finally:connection.close()
                info=column_info.get(summed.this.name.lower())
                # Do not turn unknown observed amounts into zero totals.
                if not info or not info[3]:continue
                alternative=tree.copy()
                aggregates=list(tree.find_all(exp.Select));index=next(i for i,s in enumerate(aggregates) if s is aggregate)
                changed=list(alternative.find_all(exp.Select))[index]
                changed.args['joins'][0].set('side','LEFT');changed.args['joins'][0].set('kind',None)
                selected=next(e for e in changed.expressions if e.alias_or_name.lower()==name)
                total=selected.unalias();total.replace(exp.Coalesce(this=total.copy(),expressions=[exp.Literal.number(0)]))
                try:
                    cte=aggregate.find_ancestor(exp.CTE)
                    if cte is None:continue
                    # Retain the complete WITH graph; expose only the CTE rows.
                    probe=tree.copy();probe.set('expressions',[exp.Star()]);probe.set('from_',exp.From(this=exp.to_table(cte.alias_or_name)))
                    for key in ('joins','where','group','having','order','limit','offset','distinct'):probe.set(key,None)
                    included=execute(path,probe.sql(dialect='sqlite'))
                    expanded=alternative.copy();expanded.set('expressions',[exp.Star()]);expanded.set('from_',exp.From(this=exp.to_table(cte.alias_or_name)))
                    for key in ('joins','where','group','having','order','limit','offset','distinct'):expanded.set(key,None)
                    all_entities=execute(path,expanded.sql(dialect='sqlite'))
                    if len(all_entities)<=len(included):continue
                    before=execute(path,sql);counter_sql=alternative.sql(dialect='sqlite');after=execute(path,counter_sql)
                    facts.append({'dimension_table':dimension.name,'entity_total_field':name,
                        'included_entities':len(included),'entities_including_zero_totals':len(all_entities),
                        'omitted_no_fact_entities':len(all_entities)-len(included),'counterexample_SQL':counter_sql,
                        'result_changed':signature(before,has_order(sql))!=signature(after,has_order(sql)),
                        'result_difference':result_difference(before,after),
                        'meaning':'INNER JOIN omits entities without fact rows before computing the average of entity totals; an all-entity total population includes zeros.'})
                except Exception as exc:
                    facts.append({'dimension_table':dimension.name,'probe_unavailable':str(exc)})
    return facts[:4]


def zero_total_average_check(path, question, evidence, sql):
    facts=zero_total_average_facts(path,sql);issues=[]
    text=question+' '+evidence
    for fact in facts:
        noun=fact['dimension_table'].replace('_',' ').rstrip('s')
        explicit_all=re.search(r'\b(?:average|mean)\b[\s\S]{0,160}?\ball\s+(?:the\s+)?'+re.escape(noun)+r's?\b',text,re.I)
        if explicit_all and fact.get('result_changed'):
            issues.append('Average explicitly covers all '+fact['dimension_table']+
                          f' but omits {fact["omitted_no_fact_entities"]} zero-total entities before averaging')
    return {'facts':facts,'issues':issues}


def unpack_answer(answer: str) -> tuple[str, str]:
    match = re.fullmatch(r'<think>\n(.+?)\n</think>\n(```sql\n.+\n```)', answer, re.S)
    if not match:
        raise ValueError('Expected complete CoT followed by one final SQL block')
    if any(tag in match.group(1) for tag in ('<think>', '</think>', '<|im_')):
        raise ValueError('Unexpected text inside CoT')
    return match.group(1), parse_sql(match.group(2))


def execute(path: str | Path, sql: str, *, timeout: float = 8, row_limit: int = 10000) -> list[tuple]:
    parse_sql(sql)
    con = sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True)
    started = time.monotonic()
    try:
        con.execute('PRAGMA query_only=ON')
        denied = {getattr(sqlite3, key) for key in ('SQLITE_INSERT', 'SQLITE_UPDATE', 'SQLITE_DELETE',
                  'SQLITE_ATTACH', 'SQLITE_DETACH', 'SQLITE_PRAGMA', 'SQLITE_CREATE_TABLE', 'SQLITE_DROP_TABLE')}
        con.set_authorizer(lambda action, *args: sqlite3.SQLITE_DENY if action in denied else sqlite3.SQLITE_OK)
        con.set_progress_handler(lambda: int(time.monotonic() - started > timeout), 1000)
        rows = con.execute(sql).fetchmany(row_limit + 1)
        if len(rows) > row_limit:
            raise ValueError('Result exceeds bounded execution budget')
        return rows
    finally:
        con.close()


def signature(rows: list[tuple], ordered: bool = False):
    # Preserve row multiplicity and positional values. Column aliases are immaterial.
    if ordered:
        return tuple(rows)
    return tuple(sorted(collections.Counter(rows).items(), key=lambda pair: repr(pair[0])))


def result_key(rows: list[tuple], ordered: bool = False) -> str:
    """A durable result key with the same numeric equality as signature()."""
    def canonical(value):
        if value is None: return ('null',)
        if isinstance(value, (int, float)):
            if isinstance(value, float) and not math.isfinite(value):
                return ('nonfinite', repr(value))
            numerator, denominator = value.as_integer_ratio()
            return ('number', numerator, denominator)
        if isinstance(value, bytes): return ('bytes', value.hex())
        return ('text', value)
    normalized = [tuple(canonical(v) for v in row) for row in rows]
    return hashlib.sha256(repr(signature(normalized, ordered)).encode()).hexdigest()


def result_difference(candidate, alternative, *, preview_limit=5):
    """Expose actual multiset differences beyond coincident first-row previews."""
    left, right = collections.Counter(candidate), collections.Counter(alternative)
    added, omitted = left - right, right - left
    def preview(counts):
        return [{'row':row, 'multiplicity':count} for row, count in
                sorted(counts.items(), key=lambda pair:repr(pair[0]))[:preview_limit]]
    return {'candidate_only_rows':sum(added.values()), 'alternative_only_rows':sum(omitted.values()),
            'candidate_only_preview':preview(added), 'alternative_only_preview':preview(omitted)}


def result_column_profiles(rows: list[tuple]) -> list[dict]:
    """Expose numeric extrema/NULLs beyond the initial result preview."""
    if not rows: return []
    profiles = []
    for index in range(len(rows[0])):
        values = [r[index] for r in rows]
        numbers = [v for v in values if isinstance(v,(int,float)) and math.isfinite(v)]
        item = {'index':index,'rows':len(values),'nulls':sum(v is None for v in values),
                'distinct_values':len(set(values)),'numeric_values':len(numbers)}
        if numbers:
            item.update(numeric_min=min(numbers),numeric_max=max(numbers),
                        all_zero=len(numbers)==len(values) and all(v==0 for v in numbers))
        profiles.append(item)
    return profiles


def has_order(sql: str) -> bool:
    return bool(sqlglot.parse_one(sql, read='sqlite').args.get('order'))


def structural_features(sql: str) -> dict:
    tree = sqlglot.parse_one(sql, read='sqlite')
    return {'joins': len(list(tree.find_all(exp.Join))),
            'selects': len(list(tree.find_all(exp.Select))),
            'aggregates': len(list(tree.find_all(exp.AggFunc))),
            'group_by': len(list(tree.find_all(exp.Group))),
            'set_operations': len(list(tree.find_all(exp.SetOperation))),
            'conditions': len(list(tree.find_all(exp.Predicate))),
            'limit': bool(tree.args.get('limit'))}


def question_scope_issues(question: str, sql: str) -> list[str]:
    tree = sqlglot.parse_one(sql, read='sqlite')
    issues = []
    if (re.search(r'\b(highest|lowest|most|least|largest|smallest|best|worst)\b', question, re.I)
            and not re.search(r'\b(rank\w*|sort\w*|(?:list|show|return)\s+(?:all|every)|(?:highest|lowest)\s+first)\b', question, re.I)
            and not tree.args.get('limit') and not tree.find(exp.Max) and not tree.find(exp.Min)):
        issues.append('Question asks an extremum but query returns an unconstrained ranking/population')
    return issues


def temporal_issues(sql: str) -> list[str]:
    tree = sqlglot.parse_one(sql, read='sqlite')
    for function in tree.find_all(exp.Func):
        name = function.name.upper() if isinstance(function, exp.Anonymous) else function.sql_name().upper()
        if name in ('CURRENT_DATE','CURRENT_TIME','CURRENT_TIMESTAMP'):
            return ['Answer depends on the execution clock rather than an explicit task date']
        rendered = function.sql(dialect='sqlite')
        if (re.match(r'^(?:DATE|TIME|DATETIME|JULIANDAY|UNIXEPOCH|STRFTIME)\s*\(', rendered, re.I)
                and (any(l.is_string and l.this.lower() in ('now','today','localtime')
                         for l in function.find_all(exp.Literal)) or re.search(r'\(\s*\)$',rendered))):
            return ['Relative current-time SQL needs an explicit reproducible task date']
    return []


def evidence_issues(evidence: str) -> list[str]:
    plain=evidence.replace('`','')
    qualified_column = r'[A-Za-z_]\w*\.[A-Za-z_]\w*'
    if re.search(r'\b'+qualified_column+r'\s*=\s*'+qualified_column+r'\b',plain):
        return ['Evidence supplies a column-to-column join condition']
    if re.search(r'\bto\s+(?:compute|calculate)\b[^.!?\n]{0,100}\b(?:remove|strip|replace|convert)\b',plain,re.I):
        return ['Evidence supplies a calculation/formatting procedure']
    if re.search(r'\b[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)?\s*(?:>=|<=|=|>|<)\s*[\x27\"]\d{4}-\d{2}-\d{2}',plain):
        return ['Evidence contains a SQL date predicate rather than domain meaning']
    if re.search(r'\b(?:output|answer\s+(?:fields|columns)|return\s+(?:fields|columns))\s*:',plain,re.I) and re.search(r'\b\w+\.\w+\b',plain):
        return ['Evidence supplies SQL output fields instead of domain meaning']
    if re.search(r'\b(?:are|is|were|be)\s+filtered\s+(?:to|by|for)\b',plain,re.I):
        return ['Evidence describes task filtering instead of domain meaning']
    if re.search(r'\b(SELECT|DISTINCT|GROUP BY|INNER JOIN|LEFT JOIN)\b', evidence, re.I):
        return ['Evidence contains a SQL solution recipe']
    if re.search(r'\b[A-Za-z_]\w*`?\s+BETWEEN\s+.+?\s+AND\s+',evidence,re.I):
        return ['Evidence contains a date/range filter expression']
    if re.search(r'(?:→|->).*?(?:→|->)', evidence):
        return ['Evidence contains a multi-step join path']
    if re.search(r'\bvia\s+matching\b|\b(?:after|by)\s+(?:removing|stripping)\b|'
                 r'\busing\s+(?:a\s+)?Julian\s+day\b|\b(?:julianday|strftime|replace|substr|cast)\s*\(',evidence,re.I):
        return ['Evidence supplies a join/function/formatting solution step']
    qualified = re.findall(r'\b[A-Za-z_]\w*\.[A-Za-z_]\w*\b',evidence)
    if len(qualified)>=2 and re.search(r'\blinks?\s+to\b|\bjoin(?:ed|ing)?\s+(?:to|on|via)\b',evidence,re.I):
        return ['Evidence supplies a column-to-column join path']
    if re.search(r'(?:^|[.!?]\s+|\n\s*[-*]?\s*)(?:filters?|filtering|joins?|groups?|aggregates?|excludes?)\b|\bthe query\b',evidence,re.I):
        return ['Evidence describes a query operation instead of domain meaning']
    identifier = r'[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)?'
    if re.search(r'\b' + identifier + r'\s*(?:>=|<=|<>|!=|>|<)\s*' + identifier + r'\b', evidence):
        return ['Evidence spells out a filter inequality rather than domain meaning']
    return []


def evidence_schema_issues(path: str | Path, evidence: str) -> list[str]:
    """Validate explicit table.column mappings without guessing a SQL plan."""
    pairs = re.findall(r'\b([A-Za-z_]\w*)\.([A-Za-z_]\w*)\b',evidence)
    if not pairs: return []
    con = sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)
    try:
        tables = {r[0].lower():r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        issues = []
        for table,column in pairs:
            if table.lower() not in tables: continue  # A domain name need not be a SQL identifier.
            qt = '"'+tables[table.lower()].replace('"','""')+'"'
            names = {r[1].lower() for r in con.execute(f'PRAGMA table_info({qt})')}
            if column.lower() not in names: issues.append(f'Evidence names nonexistent field {table}.{column}')
        return issues
    finally:
        con.close()


def sql_identity(sql: str, database_path: str | Path | None = None) -> str:
    """Deduplicate simple queries modulo table/output aliases, preserving semantics.

    Complex scopes and self joins deliberately retain their aliases. No values,
    predicates, DISTINCT, grouping or ordering are discarded.
    """
    tree = sqlglot.parse_one(sql, read='sqlite')
    if isinstance(tree, exp.Select) and len(list(tree.find_all(exp.Select))) == 1:
        tables = list(tree.find_all(exp.Table))
        if len({t.name.lower() for t in tables}) == len(tables):
            names = {t.alias_or_name.lower(): t.name.lower() for t in tables}
            aliases = {e.alias.lower(): e.this for e in tree.expressions if isinstance(e, exp.Alias)}
            input_columns = None
            if database_path is not None:
                con = sqlite3.connect(Path(database_path).resolve().as_uri()+'?mode=ro',uri=True)
                try:
                    input_columns = set()
                    for table in tables:
                        quoted = '"'+table.name.replace('"','""')+'"'
                        input_columns.update(r[1].lower() for r in con.execute(f'PRAGMA table_info({quoted})'))
                finally:
                    con.close()
            for clause in ('order', 'group', 'having'):
                expression = tree.args.get(clause)
                if expression:
                    for col in list(expression.find_all(exp.Column)):
                        if not col.table and col.name.lower() in aliases:
                            # ORDER BY prefers output aliases. GROUP BY/HAVING
                            # prefer input columns on collisions; without schema
                            # leave their alias references unchanged.
                            if clause == 'order' or (input_columns is not None and col.name.lower() not in input_columns):
                                col.replace(aliases[col.name.lower()].copy())
            for column in tree.find_all(exp.Column):
                if column.table.lower() in names:
                    column.set('table', exp.to_identifier(names[column.table.lower()]))
            for table in tables: table.set('alias', None)
            tree.set('expressions', [e.this if isinstance(e, exp.Alias) else e for e in tree.expressions])
    # AST serialization avoids whitespace/comments differences, without lowercasing literals.
    for identifier in tree.find_all(exp.Identifier):
        identifier.set('this', identifier.name.lower())
    for node in tree.walk(): node.comments = None
    return tree.sql(dialect='sqlite')


def population_check(path: str | Path, question: str, sql: str) -> dict:
    """Ground explicit all-category COUNT questions against the dimension domain.

    Direct category groups, including an entity key plus its display name, are
    handled deterministically. Restricted/complex populations remain for semantic
    review; an unchecked result is never reported as proof of completeness.
    """
    result = {'checked': False, 'issues': []}
    tree = sqlglot.parse_one(sql, read='sqlite')
    group = tree.args.get('group')
    if (not isinstance(tree, exp.Select) or not group
            or not all(isinstance(c, exp.Column) for c in group.expressions) or not tree.find(exp.Count)):
        return result
    group_names = {c.name.lower() for c in group.expressions}
    column = group.expressions[0]
    tables = {t.alias_or_name.lower(): t.name for t in tree.find_all(exp.Table)
              if t.find_ancestor(exp.Select) is tree}
    con = sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True)
    try:
        table_columns, table_keys = {}, {}
        for alias, table in tables.items():
            quoted = '"' + table.replace('"', '""') + '"'
            info = con.execute(f'PRAGMA table_info({quoted})').fetchall()
            table_columns[alias] = {row[1].lower() for row in info}
            table_keys[alias] = {row[1].lower() for row in info if row[5]}
    finally:
        con.close()
    owners = ([column.table.lower()] if column.table else
              [alias for alias, cols in table_columns.items() if column.name.lower() in cols])
    if len(owners) != 1 or owners[0] not in tables: return result
    alias = owners[0]
    if not group_names <= table_columns[alias]: return result
    if any(c.table and c.table.lower() != alias for c in group.expressions): return result
    grouped_entity = bool(table_keys[alias]) and table_keys[alias] <= group_names
    if len(group.expressions) > 1 and not grouped_entity:
        return result
    # SQLite can project a display name while GROUP BY contains only its PK.
    # That still represents a dimension population, and must not evade the probe.
    projected_columns = [e.unalias() for e in tree.expressions if isinstance(e.unalias(), exp.Column)
                         and (e.unalias().table.lower() == alias if e.unalias().table else
                              sum(e.unalias().name.lower() in cs for cs in table_columns.values()) == 1
                              and e.unalias().name.lower() in table_columns[alias])
                         and (grouped_entity or e.unalias().name.lower() in group_names)]
    if not projected_columns: return result
    column = projected_columns[0]
    tokens = re.sub(r'([a-z])([A-Z])', r'\1 \2', column.name).lower().replace('_', ' ').split()
    # locationcity/locationCity, language_name, department, etc. Avoid guessing
    # unrelated nouns from arbitrary question words.
    nouns = set(tokens)
    nouns.update(tables[alias].lower().replace('_', ' ').split())
    nouns.update(noun[:-1] for noun in list(nouns) if noun.endswith('s'))
    for noun in ('city', 'country', 'language', 'department', 'category', 'state', 'year', 'position', 'job'):
        if column.name.lower().endswith(noun): nouns.add(noun)
    forms = [re.escape(noun[:-1]) + r'(?:y|ies)' if noun.endswith('y') else re.escape(noun) + r's?'
             for noun in nouns if noun not in ('name', 'id', 'code')]
    if not forms: return result
    population = re.search(r'\b(?:each|every|all)\s+(?:the\s+)?(?:' + '|'.join(forms) + r')\b', question, re.I)
    tail = question[population.end():] if population else question
    noun_pattern = '(?:' + '|'.join(forms) + ')'
    restricted = re.search(r'\b' + noun_pattern +
        r'\s+(?:with|having|employing|that (?:have|has|employ))\s+'
        r'(?!(?:the|their|number|count|counts|total)\b)\w+', question, re.I)
    if (tree.args.get('having') or tree.args.get('limit') or
            restricted or
            re.search(r'\b(?:with|having|that (?:have|has))\s+(?:at least|one or more|more than|[1-9])', tail, re.I)):
        result['scope_limit'] = 'Explicit restricted population requires semantic review'
        return result
    if len(tables) != len([t for t in tree.find_all(exp.Table) if t.find_ancestor(exp.Select) is tree]):
        return result
    # Restrict the expected domain by predicates solely on this dimension.
    predicates = []
    where = tree.args.get('where')
    if where:
        for term in where.this.flatten() if isinstance(where.this, exp.And) else [where.this]:
            cols = list(term.find_all(exp.Column))
            def own(c):
                if c.table: return c.table.lower()
                matches = [a for a, cs in table_columns.items() if c.name.lower() in cs]
                return matches[0] if len(matches) == 1 else None
            if cols and all(own(c) == alias for c in cols) and not term.find(exp.Select):
                term = term.copy()
                for c in term.find_all(exp.Column): c.set('table', None)
                predicates.append(term)
    dimension = exp.select(exp.column(column.name, quoted=True)).distinct().from_(exp.to_table(tables[alias], quoted=True))
    if predicates: dimension = dimension.where(*predicates)
    projected = [i for i, e in enumerate(tree.expressions)
                 if isinstance(e.unalias(), exp.Column) and e.unalias().name.lower() == column.name.lower()
                 and (not e.unalias().table or e.unalias().table.lower() == alias)]
    if len(projected) != 1: return result
    try:
        expected = {r[0] for r in execute(path, dimension.sql(dialect='sqlite'))}
        actual = {r[projected[0]] for r in execute(path, sql)}
    except Exception as exc:
        result['scope_limit'] = f'Population probe unavailable: {exc}'
        return result
    missing = sorted(expected - actual, key=repr)
    result.update(checked=True, category=f'{tables[alias]}.{column.name}',
                  expected_groups=len(expected), actual_groups=len(actual), missing_groups=missing[:30])
    if missing and (population or re.search(r'\b' + noun_pattern + r'\b', question, re.I)):
        prefix = 'Explicit each/every/all category count' if population else 'Ambiguous grouped-count population'
        result['needs_clarification'] = not bool(population)
        result['issues'].append(f'{prefix} omits {len(missing)} groups, including {missing[:5]!r}')
    return result


def _literal_rows(tree):
    """Known constant rows, used to prove finite category CTEs are unique."""
    if isinstance(tree,exp.Union):
        left,right = _literal_rows(tree.this),_literal_rows(tree.expression)
        if left is None or right is None: return None
        rows = left+right
        return list(dict.fromkeys(rows)) if tree.args.get('distinct') else rows
    if isinstance(tree,exp.Select) and not tree.args.get('from_') and not tree.args.get('joins'):
        expressions = [e.unalias() for e in tree.expressions]
    elif isinstance(tree,exp.Values):
        result = []
        for row in tree.expressions:
            values = _literal_rows(exp.select(*row.expressions))
            if values is None: return None
            result.extend(values)
        return result
    else:
        return None
    row = []
    for e in expressions:
        if isinstance(e,exp.Null): value = None
        elif isinstance(e,exp.Literal):
            value = e.this if e.is_string else int(e.this) if e.is_int else float(e.this)
        else: return None
        row.append(value)
    return [tuple(row)]


def _constant_rows_unique(tree):
    rows = _literal_rows(tree)
    if rows is None or not rows or len(rows)!=len(set(rows)): return False
    # Numeric strings can compare equal after a numeric join partner applies
    # affinity (e.g. '01' and '1'); do not infer a key from such literals.
    return not any(isinstance(v,str) and re.fullmatch(r'[+-]?\d+(?:\.\d+)?',v) for row in rows for v in row)


def _scope_shape(scope, sources):
    """Infer projected columns and unique keys without trusting CTE names.

    GROUP BY and DISTINCT establish derived keys. A simple one-source
    projection can retain a source key; a join cannot silently retain it.
    Unknown shapes deliberately have no inferred key.
    """
    tree = scope.expression
    if isinstance(tree, exp.Values):
        width = len(tree.expressions[0].expressions) if tree.expressions else 0
        columns = [f'column{i+1}' for i in range(width)]
        keys = ([frozenset()] if len(tree.expressions) <= 1 else
                [frozenset(columns)] if _constant_rows_unique(tree) else [])
    elif isinstance(tree, exp.SetOperation):
        first = sources.get('__union_first', ([], []))
        columns = first[0]
        keys = [frozenset(columns)] if columns and (tree.args.get('distinct') is True or _constant_rows_unique(tree)) else []
    elif isinstance(tree, exp.Select):
        def expression_key(value):
            value = value.copy()
            for column in value.find_all(exp.Column):
                if not column.table:
                    owners = [alias for alias, shape in sources.items() if column.name.lower() in shape[0]]
                    if len(owners) == 1: column.set('table', exp.to_identifier(owners[0]))
            for identifier in value.find_all(exp.Identifier):
                identifier.set('this', identifier.name.lower())
            return value.sql(dialect='sqlite')
        columns, projected = [], []
        for expression in tree.expressions:
            value = expression.unalias()
            if isinstance(value, exp.Star) or isinstance(value, exp.Column) and value.is_star:
                aliases = [value.table.lower()] if isinstance(value, exp.Column) and value.table else list(sources)
                for alias in aliases:
                    for name in sources.get(alias, ([], []))[0]:
                        columns.append(name)
                        projected.append(exp.column(name, table=alias))
            else:
                name = expression.alias_or_name or expression.output_name
                columns.append(name.lower() if name else '')
                projected.append(value)
        keys = []
        group = tree.args.get('group')
        if group:
            group_names = []
            for term in group.expressions:
                matches = []
                if isinstance(term, exp.Literal) and term.is_int:
                    index = int(term.this)-1
                    if 0 <= index < len(columns): matches = [columns[index]]
                elif (isinstance(term, exp.Column) and not term.table and term.name.lower() in columns
                      and not any(term.name.lower() in shape[0] for shape in sources.values())):
                    # SQLite GROUP BY prefers an input column over a conflicting
                    # output alias. LOWER(name) AS name GROUP BY name is not a
                    # unique LOWER(name) projection.
                    matches = [term.name.lower()]
                if not matches:
                    matches = [name for name, value in zip(columns, projected)
                               if name and expression_key(value) == expression_key(term)]
                if len(matches) != 1 or not matches[0]: break
                group_names.append(matches[0])
            else:
                keys.append(frozenset(group_names))
        if tree.args.get('distinct') and columns and all(columns):
            keys.append(frozenset(columns))
        plain_aggregate = any(a.find_ancestor(exp.Select) is tree and not a.find_ancestor(exp.Window)
                              for a in tree.find_all(exp.AggFunc))
        limit = tree.args.get('limit')
        singleton = bool(limit and isinstance(limit.expression, exp.Literal) and limit.expression.is_int
                         and int(limit.expression.this) in (0, 1))
        if not group and (plain_aggregate or not sources) or singleton:
            keys.append(frozenset())
        if len(sources) == 1 and not tree.args.get('joins') and not group:
            alias, (_, source_keys) = next(iter(sources.items()))
            mapping = {value.name.lower(): name for name, value in zip(columns, projected)
                       if name and isinstance(value, exp.Column) and
                       (not value.table or value.table.lower() == alias)}
            for key in source_keys:
                if key <= mapping.keys(): keys.append(frozenset(mapping[k] for k in key))
    else:
        return [], []
    # Explicit CTE/subquery column aliases rename keys positionally.
    if scope.outer_columns and len(scope.outer_columns) == len(columns):
        renamed = [name.lower() for name in scope.outer_columns]
        mapping = dict(zip(columns, renamed))
        keys = [frozenset(mapping[k] for k in key) for key in keys if key <= mapping.keys()]
        columns = renamed
    if len(set(columns)) != len(columns) or not all(columns):
        # Ambiguous/unnamed output columns cannot establish a named join key.
        keys = [key for key in keys if not key]
    return columns, keys


def fanout_issues(path: str | Path, sql: str) -> list[str]:
    """Conservative fanout check using real unique keys, separately for each SELECT scope.

    SUM/AVG/COUNT(column) over one table must not be multiplied by another
    table's nonunique join keys. DISTINCT aggregates do not have this fanout.
    Derived GROUP BY keys are resolved by SQL scope, not treated as base tables.
    """
    con = sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True)
    try:
        unique = {}
        table_columns = {}
        table_column_order = {}
        for (table,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'"):
            quote = '"' + table.replace('"', '""') + '"'
            info = con.execute(f'PRAGMA table_info({quote})').fetchall()
            table_columns[table.lower()] = {r[1].lower() for r in info}
            table_column_order[table.lower()] = [r[1].lower() for r in info]
            keys = [frozenset(r[1].lower() for r in info if r[5])] if any(r[5] for r in info) else []
            for idx in con.execute(f'PRAGMA index_list({quote})').fetchall():
                if idx[2] and not idx[4]:
                    index_quote = '"' + idx[1].replace('"', '""') + '"'
                    cols = [r[2] for r in con.execute(f'PRAGMA index_info({index_quote})')]
                    if cols and all(cols): keys.append(frozenset(c.lower() for c in cols))
            unique[table.lower()] = keys
    finally:
        con.close()
    issues = []
    tree = sqlglot.parse_one(sql, read='sqlite')
    shapes = {}
    for scope in traverse_scope(tree):
        sources = {}
        for alias, (_, source) in scope.selected_sources.items():
            if isinstance(source, Scope):
                sources[alias.lower()] = shapes.get(id(source), ([], []))
            else:
                name = source.name.lower()
                sources[alias.lower()] = (table_column_order.get(name, []), unique.get(name, []))
        if isinstance(scope.expression, exp.SetOperation) and scope.union_scopes:
            sources['__union_first'] = shapes.get(id(scope.union_scopes[0]), ([], []))
        shapes[id(scope)] = _scope_shape(scope, sources)
        select = scope.expression
        if not isinstance(select, exp.Select): continue
        tables = set(sources)
        # One aggregate input row plus group constants must determine at most
        # one row in every joined table. Propagate equality and composite keys
        # together; pairwise edges miss keys partly fixed by GROUP BY.
        columns = {alias:set(shape[0]) for alias,shape in sources.items()}
        # An executed qualified reference also identifies a column of an opaque
        # derived source; this propagates values, never invents a unique key.
        for column in scope.columns:
            if column.table.lower() in columns:
                columns[column.table.lower()].add(column.name.lower())
        def column_key(column):
            if column.table:
                alias = column.table.lower()
            else:
                owners = [a for a, cs in columns.items() if column.name.lower() in cs]
                if len(owners) != 1: return None
                alias = owners[0]
            return (alias,column.name.lower()) if alias in tables else None
        equalities, fixed = [], set()
        group = select.args.get('group')
        if group:
            for expression in group.expressions:
                if isinstance(expression,exp.Column):
                    key = column_key(expression)
                    if key: fixed.add(key)
        predicates = [j.args.get('on') for j in select.args.get('joins',[])]
        if select.args.get('where'): predicates.append(select.args['where'].this)
        for predicate in predicates:
            if predicate is None: continue
            terms = predicate.flatten() if isinstance(predicate,exp.And) else [predicate]
            for eq in terms:
                if not isinstance(eq,exp.EQ): continue
                a,b = eq.this,eq.expression
                ka = column_key(a) if isinstance(a,exp.Column) else None
                kb = column_key(b) if isinstance(b,exp.Column) else None
                if ka and kb: equalities.append((ka,kb))
                elif ka and isinstance(b,exp.Literal): fixed.add(ka)
                elif kb and isinstance(a,exp.Literal): fixed.add(kb)
        def determines(source):
            known = fixed | {(source,c) for c in columns[source]}
            determined = {source}
            while True:
                previous = len(known)
                for a,b in equalities:
                    if a in known: known.add(b)
                    if b in known: known.add(a)
                for alias,(_,keys) in sources.items():
                    if any(all((alias,c) in known for c in key) for key in keys):
                        determined.add(alias)
                        known.update((alias,c) for c in columns[alias])
                if len(known) == previous: break
            return determined
        for aggregate in select.find_all(exp.AggFunc):
            if aggregate.find_ancestor(exp.Select) is not select: continue
            if not isinstance(aggregate, (exp.Sum, exp.Avg, exp.Count)) or aggregate.find(exp.Distinct): continue
            aggregate_sources = {key[0] for c in aggregate.find_all(exp.Column) if (key := column_key(c))}
            # COUNT(*)/COUNT(1) also require a defensible row grain. Previously
            # their empty column set silently bypassed the fanout guard.
            if not aggregate_sources and isinstance(aggregate,exp.Count) and len(tables)>1:
                if not any(determines(a) == set(tables) for a in tables):
                    issues.append(f'{aggregate.sql()}: no proven single-table row grain across joined tables')
            for source in aggregate_sources:
                missing = set(tables) - determines(source)
                if missing:
                    issues.append(f'{aggregate.sql()}: unproven many-to-one paths from {source} to {sorted(missing)}')
    return issues
