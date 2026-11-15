from __future__ import annotations

import ast
import hashlib
import json
import os
import re
from pathlib import Path


def read_jsonl(path):
    with Path(path).open(encoding='utf-8') as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    with tmp.open('w', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())
    tmp.replace(path)


def write_jsonl(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    with tmp.open('w', encoding='utf-8') as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + '\n')
        stream.flush()
        os.fsync(stream.fileno())
    tmp.replace(path)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
        allow_nan=False).encode()).hexdigest()


def file_hash(path):
    value = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for part in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(part)
    return value.hexdigest()


def native_answer(message, finish_reason):
    if finish_reason != 'stop':
        raise ValueError('incomplete_completion:' + str(finish_reason))
    content = message.get('content') or ''
    a, b = message.get('reasoning_content') or '', message.get('reasoning') or ''
    if a and b and a != b:
        raise ValueError('conflicting_reasoning_channels')
    reasoning = a or b
    if not isinstance(content, str) or not isinstance(reasoning, str):
        raise ValueError('nontext_completion')
    if '</think>' in content:
        if reasoning:
            raise ValueError('duplicate_reasoning_channels')
        result = content if content.lstrip().startswith('<think>') else '<think>' + content
    else:
        if not reasoning.strip() or not content.strip():
            raise ValueError('missing_native_reasoning_or_final')
        result = '<think>' + reasoning + '</think>' + content
    split_answer(result)
    return result


def split_answer(answer):
    if not isinstance(answer, str) or answer.count('<think>') != 1 or answer.count('</think>') != 1:
        raise ValueError('invalid_reasoning_boundary')
    match = re.fullmatch(r'\s*<think>([\s\S]+?)</think>([\s\S]+)', answer)
    if not match or not match[1].strip() or not match[2].strip():
        raise ValueError('empty_reasoning_or_final')
    return match[1], match[2]


def extract_code(answer, row=None):
    _, final = split_answer(answer)
    blocks = list(re.finditer(r'```([^\n`]*)\n([\s\S]*?)```', final))
    if not blocks or final.count('```') != 2*len(blocks):
        raise ValueError('expected_complete_code_blocks')
    allowed = ('python','python3','py','')
    if len(blocks)==1:
        if blocks[0][1].strip().lower() not in allowed:
            raise ValueError('non_python_code_block')
        code=blocks[0][2]
    else:
        if row and row['test_type']=='stdio':
            raise ValueError('ambiguous_multiple_stdio_blocks')
        # Keep the answer verbatim; select a unique definition block, never join
        # fragments or choose between competing implementations by test results.
        implementations=[]
        for block in blocks:
            if block[1].strip().lower() not in allowed:
                continue
            try:
                tree=ast.parse(block[2])
            except SyntaxError:
                continue
            if any(isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) for node in tree.body):
                implementations.append(block[2])
        if len(implementations)!=1:
            raise ValueError('ambiguous_multiple_code_blocks')
        code=implementations[0]
        exported={node.name for node in ast.parse(code).body if isinstance(node,
            (ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
        for block in blocks:
            if block[2]==code or block[1].strip().lower() not in allowed:
                continue
            try:
                tree=ast.parse(block[2])
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if isinstance(node,ast.Name) and isinstance(node.ctx,ast.Store) and node.id in exported:
                    raise ValueError('example_rebinds_required_interface')
                if isinstance(node,ast.Attribute) and isinstance(node.ctx,ast.Store) and isinstance(node.value,ast.Name) and node.value.id in exported:
                    raise ValueError('example_modifies_required_interface')
    if not code.strip() or not ast.parse(code).body:
        raise ValueError('empty_code')
    return code


def prompt_for(row):
    prompt = row['question']
    starter = row.get('starter_code', '')
    if starter.strip():
        prompt += '\n\nRequired interface / starter code:\n```python\n' + starter + '\n```'
    if row['test_type'] == 'stdio':
        prompt += '\n\nWrite a complete Python 3 program that reads standard input and writes standard output.'
    else:
        prompt += '\n\nImplement the requested Python 3 function(s) and preserve the required names and signatures.'
        fn = row.get('tests', {}).get('fn_name')
        if fn and fn not in starter:
            prompt += '\nRequired function or method name: ' + str(fn)
    return prompt+'\n\nFinal response format: exactly one Python code block containing the complete solution; no usage examples or extra code blocks.'


def normalized_question(text):
    return re.sub(r'\W+', ' ', text.casefold()).strip()
