"""Bounded read-only counterexamples for calendar and aggregate populations."""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import sqlglot
from sqlglot import exp
from sqlglot.optimizer.scope import Scope, traverse_scope

from .validation import execute, result_difference, signature


def _columns(path, table):
    con=sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)
    try:
        quoted='"'+table.replace('"','""')+'"'
        return con.execute(f'PRAGMA table_info({quoted})').fetchall()
    finally:
        con.close()


def _base_owner(path, scope, column):
    matches=[]
    for alias,source in scope.sources.items():
        if not isinstance(source,exp.Table): continue
        if column.table and alias.lower()!=column.table.lower(): continue
        if any(c[1].lower()==column.name.lower() for c in _columns(path,source.name)):
            matches.append((alias,source.name))
    return matches[0] if len(matches)==1 else None


def calendar_boundary_check(path, sql, task=''):
    """Find actual answer differences caused by comparing timestamps to days.

    A DATE diagnostic query expresses whole-calendar-day semantics. No generated
    target is rewritten. Explicit clock-time tasks remain for independent review.
    """
    result={'checked':False,'issues':[],'counterexamples':[]}
    if re.search(r'\b\d{1,2}:\d{2}\b|\b(?:midnight|timestamp|instant)\b',task,re.I):
        result['scope_limit']='Explicit time precision requires semantic review';return result
    tree=sqlglot.parse_one(sql,read='sqlite')
    kinds=(exp.GT,exp.GTE,exp.LT,exp.LTE,exp.EQ,exp.NEQ,exp.Between)
    comparisons=[n for n in tree.walk() if isinstance(n,kinds)]
    scope_by_select={id(s.expression):s for s in traverse_scope(tree)}
    original=None
    for index,node in enumerate(comparisons):
        if isinstance(node,exp.Between):
            column,literal,position=node.this,node.args.get('high'),'this'
        else:
            column,literal,position=node.this,node.expression,'this'
            if isinstance(column,exp.Literal) and isinstance(literal,exp.Column):
                column,literal,position=literal,column,'expression'
            # >= day and < day already have whole-day boundaries for ISO text.
            safe=(isinstance(node,(exp.GTE,exp.LT)) if position=='this' else
                  isinstance(node,(exp.LTE,exp.GT)))
            if safe: continue
        if not isinstance(column,exp.Column) or not isinstance(literal,exp.Literal) or not literal.is_string:
            continue
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',literal.this):continue
        scope=scope_by_select.get(id(column.find_ancestor(exp.Select)))
        owner=_base_owner(path,scope,column) if scope else None
        if not owner:continue
        _,table=owner
        qt='"'+table.replace('"','""')+'"';qc='"'+column.name.replace('"','""')+'"'
        day=literal.this  # Strict numeric ISO pattern above; no interpolated task text.
        examples=execute(path,f"SELECT {qc} FROM {qt} WHERE substr({qc},1,10)='{day}' LIMIT 3")
        if not any(isinstance(r[0],str) and re.fullmatch(
                r'\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:\.\d+)?',r[0]) for r in examples):continue
        alternative=tree.copy()
        counter_node=[n for n in alternative.walk() if isinstance(n,kinds)][index]
        counter_node.set(position,exp.Anonymous(this='DATE',expressions=[column.copy()]))
        counter_sql=alternative.sql(dialect='sqlite')
        try:
            if original is None:original=execute(path,sql)
            counter=execute(path,counter_sql)
        except Exception as exc:
            result['scope_limit']=f'Calendar counterexample unavailable: {exc}';continue
        result['checked']=True
        if signature(original)==signature(counter):continue
        result['counterexamples'].append({'field':f'{table}.{column.name}','cutoff_day':day,
            'stored_boundary_examples':examples,'calendar_day_SQL':counter_sql,
            'result_difference':result_difference(original,counter)})
        result['issues'].append('A date-only cutoff compared directly to stored timestamps changes '
                                'the answer at the calendar-day boundary; use explicit calendar/time precision')
    result['issues']=list(dict.fromkeys(result['issues']))
    return result


def baseline_population_check(path, task, sql):
    """Check explicit all-entity means of grouped totals against entity keys.

    Resolve an AVG input through its actual CTE/subquery scope, then compare its
    non-NULL total rows with the declared base-entity population. Complex shapes
    are explicitly unchecked, never proof of correctness.
    """
    result={'checked':False,'issues':[],'baselines':[]}
    if not re.search(r'\b(?:average|mean)\b',task,re.I):return result
    nouns=re.findall(r'\ball\s+([A-Za-z]+)\b(?!\s+(?:who|with|having|that)\b)',task,re.I)
    if not nouns:return result
    forms={n.lower().rstrip('s') for n in nouns}
    tree=sqlglot.parse_one(sql,read='sqlite');seen=set()
    for scope in traverse_scope(tree):
        for avg in scope.expression.find_all(exp.Avg):
            if avg.find_ancestor(exp.Select) is not scope.expression or not isinstance(avg.this,exp.Column):continue
            column=avg.this
            candidates=[s for alias,s in scope.sources.items() if isinstance(s,Scope) and
                        (not column.table or alias.lower()==column.table.lower()) and
                        any(e.alias_or_name.lower()==column.name.lower() for e in s.expression.selects)]
            if len(candidates)!=1:continue
            source=candidates[0]
            if id(source) in seen:continue
            seen.add(id(source));select=source.expression
            if not isinstance(select,exp.Select) or not select.args.get('group'):continue
            metric=next(e for e in select.selects if e.alias_or_name.lower()==column.name.lower())
            value=metric.unalias()
            if not isinstance(value,exp.Sum) and not (isinstance(value,exp.Coalesce) and isinstance(value.this,exp.Sum)):
                continue
            if not all(isinstance(s,exp.Table) for s in source.sources.values()):continue
            summed=value if isinstance(value,exp.Sum) else value.this
            owner=_base_owner(path,source,summed.this) if isinstance(summed.this,exp.Column) else None
            if not owner:continue
            amount_info=next((c for c in _columns(path,owner[1]) if c[1].lower()==summed.this.name.lower()),None)
            if not amount_info or not amount_info[3]:
                result['scope_limit']='Nullable amounts require an explicit missing-value contract';continue
            roots=[(a,s.name) for a,s in source.sources.items() if s.name.lower().rstrip('s') in forms]
            if len(roots)!=1:continue
            alias,table=roots[0];info=_columns(path,table);keys=[c[1] for c in info if c[5]]
            group=select.args['group'].expressions
            if not keys or not all(any(isinstance(c,exp.Column) and c.name.lower()==key.lower() and
                    (not c.table or c.table.lower()==alias.lower()) for c in group) for key in keys):continue
            key_columns=[exp.column(k,table=alias,quoted=True) for k in keys]
            expected=exp.select(*[exp.column(k,quoted=True) for k in keys]).distinct().from_(exp.to_table(table,quoted=True))
            where=select.args.get('where');predicates=[]
            if where:
                terms=list(where.this.flatten()) if isinstance(where.this,exp.And) else [where.this]
                for term in terms:
                    columns=list(term.find_all(exp.Column))
                    if columns and not term.find(exp.Select) and all(_base_owner(path,source,c)==(alias,table) for c in columns):
                        copied=term.copy()
                        for c in copied.find_all(exp.Column):c.set('table',None)
                        predicates.append(copied)
            if predicates:expected=expected.where(*predicates)
            actual=select.copy().select(*key_columns,value.copy(),append=False)
            actual.set('order',None);actual.set('limit',None)
            try:
                expected_rows=execute(path,expected.sql(dialect='sqlite'))
                actual_rows=execute(path,actual.sql(dialect='sqlite'))
            except Exception as exc:
                result['scope_limit']=f'Baseline population probe unavailable: {exc}';continue
            if any(None in r for r in expected_rows):
                result['scope_limit']='Nullable entity keys require semantic review';continue
            expected_keys=set(expected_rows);actual_keys={r[:-1] for r in actual_rows};valid_keys={r[:-1] for r in actual_rows if r[-1] is not None}
            missing=expected_keys-valid_keys
            result['checked']=True
            result['baselines'].append({'entity_table':table,'entity_keys':keys,'expected_entities':len(expected_keys),
                'grouped_entities':len(actual_keys),'non_null_totals_in_AVG':len(valid_keys),
                'missing_entities':len(missing),'missing_keys_preview':sorted(missing,key=repr)[:8],
                'null_total_entities':len(actual_keys-valid_keys)})
            if missing:result['issues'].append('The explicit all-entity average omits base entities or NULL '
                'totals; include the stated population and define zero totals before averaging')
    result['issues']=list(dict.fromkeys(result['issues']))
    return result


def additional_semantic_issues(path, task, sql):
    """Complement the primary probes with reversed/range dates and NULL totals."""
    tree=sqlglot.parse_one(sql,read='sqlite');issues=[]
    comparisons=(exp.GT,exp.GTE,exp.LT,exp.LTE,exp.EQ,exp.NEQ)
    if tree.find(exp.Between) or any(isinstance(n.this,exp.Literal) and isinstance(n.expression,exp.Column)
                                   for n in tree.walk() if isinstance(n,comparisons)):
        issues.extend(calendar_boundary_check(path,sql,task)['issues'])
    if tree.find(exp.Avg) and tree.find(exp.Sum):
        issues.extend(baseline_population_check(path,task,sql)['issues'])
    return list(dict.fromkeys(issues))
