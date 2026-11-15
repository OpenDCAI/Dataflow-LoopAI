"""Bounded review of every original reasoning token, without trimming SFT targets."""
from __future__ import annotations

import json
import re

from .prompts import REASONING_SEGMENT_AUDIT, CANDIDATE_SQL_AUDIT


def reasoning_units(text, *, max_chars=360):
    """Number verbatim source spans; their concatenation is the original text."""
    units, start = [], 0
    while start < len(text):
        end = min(len(text), start + max_chars)
        if end < len(text):
            boundaries = list(re.finditer(r'(?:[.!?](?=\s)|\n)\s*', text[start:end]))
            useful = [m.end() for m in boundaries if m.end() >= max_chars // 3]
            if useful:
                end = start + useful[-1]
            else:
                space = text.rfind(' ', start + max_chars // 2, end)
                if space > start:
                    end = space + 1
        units.append({'id': len(units), 'text': text[start:end]})
        start = end
    return units


def grounded_claim_audit(audit, units):
    """Require every source span, and derive citations from source, never a copy."""
    checks = audit.get('claim_checks') if isinstance(audit, dict) else None
    if not units or not isinstance(checks, list) or len(checks) != len(units):
        raise ValueError('Reasoning audit must check every original source unit')
    expected = {u['id']: u['text'] for u in units}
    seen, grounded, issues = set(), [], []
    for check in checks:
        if not isinstance(check, dict):
            raise ValueError('Invalid source-unit claim check')
        source_id = check.get('source_id')
        if type(source_id) is not int or source_id not in expected or source_id in seen:
            raise ValueError('Missing, duplicate or invented reasoning source ID')
        verdict, basis = check.get('verdict'), check.get('basis')
        if verdict not in ('supported', 'contradicted', 'unverified', 'retracted', 'nonmaterial'):
            raise ValueError('Invalid reasoning claim verdict')
        if not isinstance(basis, str) or not basis.strip():
            raise ValueError('Missing source-unit grounding basis')
        quote = expected[source_id]
        if 'quote' in check and check['quote'] != quote:
            raise ValueError('Reasoning citation differs from its original source unit')
        seen.add(source_id)
        grounded.append(dict(source_id=source_id, quote=quote, verdict=verdict, basis=basis))
        if verdict in ('contradicted', 'unverified'):
            issues.append(f'{verdict}: {quote} — {basis}')
    result = dict(audit, claim_checks=sorted(grounded, key=lambda c:c['source_id']))
    if issues:
        result.update(correct=False, reasoning_valid=False)
        result['issues'] = list(dict.fromkeys(result.get('issues', []) + issues))
    return result


def reasoning_segments(reasoning, payload, tokenizer, *, max_input_tokens=6000, overlap=96, min_segment_tokens=256):
    tokens = tokenizer.encode(reasoning, add_special_tokens=False)
    if not tokens:
        raise ValueError('Missing reasoning for segment review')
    segments = []
    start = 0
    while start < len(tokens):
        low, high, chosen = start + 1, len(tokens), None
        while low <= high:
            end = (low + high) // 2
            # A plausible final SQL previously caused the critic to ignore false
            # statements in the trace. Check the original claims independently.
            context = {k:v for k,v in payload.items() if k!='SQL'}
            units = reasoning_units(tokenizer.decode(tokens[start:end]))
            part = dict(reasoning_units=units, **context,
                        segment_start_token=start, segment_end_token=end, total_reasoning_tokens=len(tokens))
            prompt = REASONING_SEGMENT_AUDIT + json.dumps(part, ensure_ascii=False)
            count = len(tokenizer.apply_chat_template([{'role':'user','content':prompt}],
                        tokenize=True, add_generation_prompt=True, enable_thinking=True))
            if count <= max_input_tokens and len(units) <= 12:
                chosen = (end, prompt, count)
                low = end + 1
            else:
                high = end - 1
        if (chosen is None or chosen[0]-start < min(min_segment_tokens,len(tokens)-start)
                or (segments and chosen[0] <= segments[-1]['end_token'])):
            raise ValueError('Necessary review context leaves no room for reasoning segment')
        end, prompt, count = chosen
        segments.append({'start_token':start, 'end_token':end, 'prompt_tokens':count,
                         'audit_task':prompt})
        if end == len(tokens): break
        start = max(start + 1, end - overlap)
    return segments


def candidate_review_parts(payload, tokenizer, *, max_input_tokens=6000):
    """Split competing alternatives, retaining all schema and current evidence.

    Every partition is required. The caller must never treat one passing pair
    as approval for an unreviewed alternative or an incomplete partition set.
    """
    def assemble(part):
        prompt=CANDIDATE_SQL_AUDIT+json.dumps(part,ensure_ascii=False)
        count=len(tokenizer.apply_chat_template([{'role':'user','content':prompt}],
            tokenize=True,add_generation_prompt=True,enable_thinking=True))
        return {'audit_task':prompt,'prompt_tokens':count}
    whole=assemble(payload)
    if whole['prompt_tokens']<=max_input_tokens:
        return [whole]
    alternatives=[a for a in payload.get('alternatives',[]) if a['SQL']!=payload['SQL']]
    parts=[]
    for index,alternative in enumerate(alternatives or [None]):
        part=dict(payload,alternatives=[alternative] if alternative else [],
                  result_differences=[d for d in payload.get('result_differences',[])
                    if alternative and d['alternative_SQL']==alternative['SQL']],
                  review_partition_index=index,review_partition_count=max(1,len(alternatives)))
        # Differences must be carried exactly once even if an upstream payload
        # has an alternative that is absent from its preview list.
        if index==0:
            represented={a['SQL'] for a in alternatives}
            part['result_differences'] += [d for d in payload.get('result_differences',[])
                                          if d['alternative_SQL'] not in represented]
        prepared=assemble(part)
        if prepared['prompt_tokens']>max_input_tokens:
            raise ValueError('Necessary candidate-review context exceeds the stage input budget')
        parts.append(prepared)
    return parts

