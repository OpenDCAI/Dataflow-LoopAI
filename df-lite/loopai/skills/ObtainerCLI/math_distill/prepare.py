from __future__ import annotations

import collections
import hashlib
import json
import os
import random
from pathlib import Path

import pandas as pd
from dataflow.operators.core_text import GeneralFilter
from dataflow.operators.general_text import ContentNullFilter, HashDeduplicateFilter
from dataflow.utils.storage import DummyStorage

from .common import complete_text, parse_math, quality_payload, question_key, read_jsonl, reference_math, sha256_file, write_json, write_jsonl
from .serving import ANSWER_CONTEXT, ANSWER_SYSTEM, QUALITY_CONTEXT, QUALITY_SYSTEM, prompt_tokens


class FrameStorage(DummyStorage):
    def get_keys_from_dataframe(self):
        return list(self.read('dataframe').columns)


def prepare(root, output, *, input_path=None, lineage_path=None, seed=42):
    root, output = Path(root).resolve(), Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    input_path = Path(input_path or os.environ.get('DATAFLOW_INPUT') or root / 'math_candidates.jsonl')
    lineage_path = Path(lineage_path or root / 'math_candidates.sources.jsonl')
    rows, lineage = list(read_jsonl(input_path)), list(read_jsonl(lineage_path))
    if len(rows) != len(lineage):
        raise ValueError('Unified input/lineage length mismatch')
    normalized = []
    for i, (row, meta) in enumerate(zip(rows, lineage)):
        if set(row) != {'question', 'gold answer'} or meta['row_index'] != i:
            raise ValueError('Unified interface schema or lineage ordering mismatch')
        if hashlib.sha256(row['question'].encode()).hexdigest() != meta['question_sha256']:
            raise ValueError('Unified input provenance mismatch')
        key = question_key(row['question'])
        normalized.append(dict(row, id=hashlib.sha256(key.encode()).hexdigest(), source=meta['source'],
            source_row_index=meta['source_row_index'], unified_row_index=i, dedup_key=key))
    write_jsonl(output / 'normalized.jsonl', normalized)
    storage = FrameStorage()
    storage.write(pd.DataFrame(normalized))
    rejected, stages = [], []

    def apply(name, operator, **kwargs):
        before = storage.read('dataframe').to_dict('records')
        operator.run(storage=storage, **kwargs)
        after = storage.read('dataframe').to_dict('records')
        # Include source in the key so duplicate provenance rows are accounted for.
        keys = {r['unified_row_index'] for r in after}
        rejected.extend(dict(id=r['id'], source=r['source'], unified_row_index=r['unified_row_index'],
                             reason=name) for r in before if r['unified_row_index'] not in keys)
        stages.append(dict(stage=name, total=len(after), by_source=dict(collections.Counter(r['source'] for r in after))))
        print('prepare', stages[-1], flush=True)

    for key in ['question', 'gold answer']:
        apply('ContentNullFilter:' + key, ContentNullFilter(), input_key=key)
    apply('GeneralFilter:complete_question_and_gold', GeneralFilter([
        lambda df: df['question'].map(lambda text: not complete_text(text) and len(text.strip()) >= 12),
        lambda df: df['gold answer'].map(lambda text: not complete_text(text, max_chars=4000)),
    ]))
    apply('GeneralFilter:conflicting_reference_group', GeneralFilter([
        lambda df: df.groupby('dedup_key')['gold answer'].transform('nunique') == 1]))
    apply('HashDeduplicateFilter:question', HashDeduplicateFilter(hash_func='sha256'), input_key='dedup_key')
    survivors = storage.read('dataframe').to_dict('records')
    prepared = []
    for i, row in enumerate(survivors):
        reason = ''
        try:
            canonical_reference = reference_math(row['gold answer'],row['source'])
            if not parse_math(canonical_reference):
                reason = 'unparseable_complete_reference'
            payload = quality_payload(row)
            qt = prompt_tokens([dict(role='system', content=QUALITY_SYSTEM), dict(role='user', content=payload)], True)
            at = prompt_tokens([dict(role='system', content=ANSWER_SYSTEM), dict(role='user', content=row['question'])], True)
            if qt + 1536 + 32 > QUALITY_CONTEXT or at + 4096 + 32 > ANSWER_CONTEXT:
                reason = 'prompt_budget'
            row.update(quality_payload=payload, verification_reference=canonical_reference, answer_prompt_tokens=at, quality_prompt_tokens=qt)
        except Exception as exc:
            reason = 'reference_or_tokenizer_error:' + type(exc).__name__
        if reason:
            rejected.append(dict(id=row['id'], source=row['source'], unified_row_index=row['unified_row_index'], reason=reason))
        else:
            prepared.append(row)
        if (i + 1) % 2000 == 0:
            print('validated gold and context', i + 1, '/', len(survivors), flush=True)
    groups = collections.defaultdict(list)
    for row in prepared:
        groups[row['source']].append(row)
    rng = random.Random(seed)
    for source in sorted(groups):
        rng.shuffle(groups[source])
    # Balanced candidate order; run until 6K successful examples, rather than
    # mistaking a 6K-candidate input for a 6K-accepted deliverable.
    queue = []
    for i in range(max(map(len, groups.values()), default=0)):
        for source in sorted(groups):
            if i < len(groups[source]):
                queue.append(groups[source][i])
    if len(groups) != 6:
        raise ValueError(f'All six sources must survive rules: {list(groups)}')
    if len(queue) < 6000:
        raise ValueError(f'Only {len(queue)} usable questions before semantic screening')
    write_jsonl(output / 'candidates.jsonl', queue)
    write_jsonl(output / 'rule_rejections.jsonl', rejected)
    write_json(output / 'manifest.json', dict(input=str(input_path.resolve()), input_sha256=sha256_file(input_path),
        lineage_sha256=sha256_file(lineage_path), input_rows=len(rows), candidate_rows=len(queue),
        candidate_sha256=sha256_file(output / 'candidates.jsonl'), by_source={k:len(v) for k,v in groups.items()},
        stages=stages, rules_rejected=len(rejected), seed=seed,
        question_policy='Verbatim original questions; deterministic complete-text, original-gold parseability and duplicate/conflict rules; LLM semantic screening runs before rollout.',
        context_tokens={'answer':ANSWER_CONTEXT, 'quality':QUALITY_CONTEXT}))
    return output / 'candidates.jsonl'
