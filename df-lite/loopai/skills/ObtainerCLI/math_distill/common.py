from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path


def read_jsonl(path):
    # Iterate actual LF-delimited records: str.splitlines also splits valid Unicode
    # separators occurring inside a JSON string.
    with Path(path).open() as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    with temporary.open('w') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


def write_jsonl(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    with temporary.open('w') as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + '\n')
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def question_key(question):
    return re.sub(r'\s+', ' ', question).strip()


def escaped(text, index):
    n = 0
    index -= 1
    while index >= 0 and text[index] == '\\':
        n += 1
        index -= 1
    return n % 2 == 1


def boxed_answers(text):
    """Balanced, complete brace-form boxes only; never regex-match nested LaTeX."""
    answers = []
    matches = list(re.finditer(r'\\(?:boxed|fbox)\s*\{', text))
    for match in matches:
        depth = 1
        for i in range(match.end(), len(text)):
            if escaped(text, i):
                continue
            if text[i] == '{':
                depth += 1
            elif text[i] == '}':
                depth -= 1
            if depth == 0:
                answers.append(text[match.end():i].strip())
                break
        else:
            raise ValueError('unclosed_answer_box')
    return answers


def complete_text(text, *, max_chars=12000):
    if not isinstance(text, str) or not text.strip():
        return 'empty_or_nonstring'
    if len(text) > max_chars:
        return 'oversize_text'
    if text.strip().casefold() in {'none', 'null', 'n/a', 'nan', 'unknown', 'proof', '略', '解析略'}:
        return 'placeholder'
    if '\ufffd' in text or '<think>' in text or '</think>' in text:
        return 'corrupt_or_reasoning_text'
    if re.search(r'(?:\.\.\.|…|\\(?:frac|sqrt|text|boxed)\s*\{?)\s*$', text):
        return 'apparently_truncated'
    depth = 0
    for i, char in enumerate(text):
        if escaped(text, i):
            continue
        if char == '{':
            depth += 1
        elif char == '}':
            depth -= 1
        if depth < 0:
            return 'unbalanced_latex_braces'
    return 'unbalanced_latex_braces' if depth else ''


def parse_math(answer):
    from math_verify import LatexExtractionConfig, parse
    # Require an actual parsed mathematical object, never a text fallback or
    # an arbitrary last number recovered from a partially parsed explanation.
    return parse('\\boxed{' + answer + '}', extraction_config=[LatexExtractionConfig()],
                 fallback_mode='no_fallback', extraction_mode='first_match', parsing_timeout=2)


def reference_math(answer, source=''):
    """Translate Conic's documented expression-style symbols, retaining raw gold.

    Bare pi/pm are otherwise parsed as products of Latin variables by LaTeX
    parsers. Unsupported expression constructs fail closed rather than eval().
    """
    if source != 'conic10k':
        return answer
    if re.search(r'ApplyUnit|\bAbs\s*\(|arccos\d', answer):
        raise ValueError('unsupported_conic_reference_notation')
    value = answer.replace('**', '^')
    value = re.sub(r'(?<![A-Za-z\\])pm(?![A-Za-z])\s*\*?', lambda _: r'\pm ', value)
    # sqrt(...) must become a complete LaTeX radical, especially after \pm.
    # Work inside-out so nested radicals retain their complete arguments.
    for match in reversed(list(re.finditer(r'(?<![A-Za-z\\])sqrt\s*\(',value))):
        depth = 1
        for i in range(match.end(),len(value)):
            if value[i]=='(':
                depth += 1
            elif value[i]==')':
                depth -= 1
            if depth==0:
                value = value[:match.start()]+'\\sqrt{'+value[match.end():i]+'}'+value[i+1:]
                break
        else:
            raise ValueError('unclosed_conic_radical')
    for name, latex in [('pi',r'\pi'),('oo',r'\infty'),('alpha',r'\alpha'),
                        ('beta',r'\beta'),('gamma',r'\gamma'),('theta',r'\theta')]:
        value = re.sub(r'(?<![A-Za-z\\])'+name+r'(?![A-Za-z])', lambda _, s=latex:s, value)
    for name in ['Sin','Cos','Tan']:
        value = re.sub(r'\b'+name+r'(?=\s*\()', lambda _, s=name:'\\'+s.lower(), value)
    return value


def quality_payload(row):
    value = dict(question=row['question'], reference_answer=reference_math(row['gold answer'],row.get('source','')))
    if value['reference_answer'] != row['gold answer']:
        value['source_reference_answer'] = row['gold answer']
    return json.dumps(value,ensure_ascii=False)


def math_structure(value, nested=False):
    """Preserve answer containers before Math-Verify's permissive conversions.

    Math-Verify deliberately equates some open intervals, tuples and finite
    sets to accommodate ambiguous notation. That is unsafe for curated labels:
    an interval cannot be replaced by its endpoints, and an ordered point
    cannot become an unordered set. Nested assignment labels must also survive.
    """
    from sympy import FiniteSet, Interval, MatrixBase, Set, Tuple
    from sympy.core.relational import Relational
    if isinstance(value, MatrixBase):
        return ('matrix', value.rows, value.cols)
    if isinstance(value, Interval):
        return ('interval', bool(value.left_open), bool(value.right_open))
    if isinstance(value, Tuple):
        return ('tuple', len(value), tuple(math_structure(v, True) for v in value))
    if isinstance(value, FiniteSet):
        return ('finite_set', len(value), tuple(sorted(math_structure(v, True) for v in value)))
    if isinstance(value, Set):
        return ('set_expression', value.func.__name__, tuple(sorted(math_structure(v, True) for v in value.args)))
    if isinstance(value, Relational):
        return ('relation', value.rel_op)
    # A bare expression cannot replace a requested equation. Conservative
    # rejection also avoids silently losing variables from a relation.
    return ('scalar',)


def math_equal(gold, candidate, source=''):
    from math_verify import verify
    left, right = parse_math(reference_math(gold,source)), parse_math(candidate)
    if len(left) != 1 or len(right) != 1 or math_structure(left[0]) != math_structure(right[0]):
        return False
    return bool(verify(left, right, strict=True, timeout_seconds=2))


def final_answer(native_answer):
    if not isinstance(native_answer, str) or native_answer.count('<think>') != 1 or native_answer.count('</think>') != 1:
        raise ValueError('missing_or_duplicate_thinking_boundary')
    match = re.fullmatch(r'<think>([\s\S]+?)</think>([\s\S]+)', native_answer)
    if not match or not match[1].strip() or not match[2].strip():
        raise ValueError('empty_reasoning_or_final')
    final = match[2]
    if complete_text(final, max_chars=40000):
        raise ValueError('incomplete_final_text')
    boxes = boxed_answers(final)
    if not boxes or any(not answer for answer in boxes):
        raise ValueError('missing_or_empty_final_box')
    if any(answer != boxes[-1] for answer in boxes):
        raise ValueError('multiple_distinct_final_boxes')
    if complete_text(boxes[-1], max_chars=4000):
        raise ValueError('incomplete_box_content')
    return boxes[-1]
