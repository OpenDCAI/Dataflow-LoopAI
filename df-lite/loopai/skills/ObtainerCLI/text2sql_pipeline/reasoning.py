"""Narrow factual checks supplementing full original-trace semantic review."""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import sqlglot
from sqlglot import exp


def sqlite_reasoning_issues(reasoning):
    from .validation import sqlite_dialect_reasoning_issues
    return sqlite_dialect_reasoning_issues(reasoning)


def declared_relationship_issues(path, reasoning, sql):
    """Check an explicitly invoked FK constraint against the actual declaration.

    Merely describing a conceptual reference is allowed. This check is limited
    to a named reference followed by an explicit reliance on that FK constraint.
    """
    references=list(re.finditer(r'\b([A-Za-z_]\w*)\.([A-Za-z_]\w*)\s+(?:directly\s+)?references\s+'
        r'(?:the\s+)?(?:([A-Za-z_]\w*)\.([A-Za-z_]\w*)|([A-Za-z_]\w*)\s+in\s+([A-Za-z_]\w*))\b',reasoning,re.I))
    proofs=list(re.finditer(r'\bgiven\s+(?:the\s+)?foreign\s+key\s+constraint\b',reasoning,re.I))
    if not references or not proofs:return []
    tree=sqlglot.parse_one(sql,read='sqlite');aliases={}
    for table in tree.find_all(exp.Table):aliases.setdefault(table.alias_or_name.lower(),set()).add(table.name.lower())
    con=sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)
    try:
        tables={r[0].lower():r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        def table_name(name):
            name=name.lower()
            if name in tables:return tables[name]
            names=aliases.get(name,set())
            return tables.get(next(iter(names))) if len(names)==1 else None
        issues=[]
        for proof in proofs:
            prior=[m for m in references if 0<=proof.start()-m.end()<=1200]
            if not prior:continue
            claim=prior[-1];source,field,dot_table,dot_key,prose_key,prose_table=claim.groups()
            target,key=dot_table or prose_table,dot_key or prose_key
            source,target=table_name(source),table_name(target)
            if not source or not target:continue
            tail=reasoning[proof.end():]
            if re.search(r'\b'+re.escape(field)+r'\b[^.!?\n]{0,80}(?:not\s+declared|no\s+foreign\s+key)',tail,re.I):continue
            quoted='"'+source.replace('"','""')+'"'
            foreign_keys=con.execute(f'PRAGMA foreign_key_list({quoted})').fetchall()
            matches=[f for f in foreign_keys if f[2].lower()==target.lower() and f[3].lower()==field.lower()]
            # An omitted target name references the target's primary key.
            target_quoted='"'+target.replace('"','""')+'"'
            primary=[r[1].lower() for r in con.execute(f'PRAGMA table_info({target_quoted})') if r[5]]
            declared=any((f[4] and f[4].lower()==key.lower()) or
                         (f[4] is None and primary==[key.lower()]) for f in matches)
            if not declared:issues.append(f'CoT invokes an undeclared foreign-key constraint: {source}.{field} -> {target}.{key}')
        return list(dict.fromkeys(issues))
    finally:
        con.close()
