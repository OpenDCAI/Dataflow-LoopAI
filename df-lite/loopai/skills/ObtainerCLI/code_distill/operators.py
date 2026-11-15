from __future__ import annotations

import ast
import collections
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from dataflow.core import OperatorABC
from dataflow.core.prompt import DIYPromptABC
from dataflow.utils.storage import FileStorage

from .common import digest, extract_code, file_hash, read_jsonl, split_answer, write_json, write_jsonl


class ExactJSONFileStorage(FileStorage):
    """Pandas' default JSON writer rounds nested test floats to 10 digits."""
    def _load_local_file(self,file_path,file_type):
        if file_type=='jsonl':
            return pd.DataFrame(list(read_jsonl(file_path)))
        return super()._load_local_file(file_path,file_type)

    def write(self,data):
        if self.cache_type!='jsonl':
            return super().write(data)
        path=self._get_cache_file_path(self.operator_step+1)
        write_jsonl(path,data.to_dict('records') if isinstance(data,pd.DataFrame) else data)
        return path


class OriginalCodeQuestionPrompt(DIYPromptABC):
    def build_prompt(self, question):
        return question


def checked_judge(row, code, timeout=60):
    from .judge import judge
    result = judge(row,code,timeout=timeout)
    if not isinstance(result,dict) or type(result.get('accepted')) is not bool:
        raise RuntimeError('Malformed execution verdict')
    if str(result.get('reason','')).startswith('sandbox_unavailable'):
        raise RuntimeError('Execution sandbox is unavailable')
    if result['accepted'] and (result.get('tests_total',0) <= 0 or result.get('tests_run') != result.get('tests_total')):
        raise RuntimeError('Execution falsely accepted missing or partial tests')
    return result


class ReferenceExecutionFilter(OperatorABC):
    def __init__(self, directory, workers=16):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True,exist_ok=True)
        self.workers,self.verdicts = workers,[]
        here = Path(__file__).parent
        self.judge_identity = {p.name:file_hash(p) for p in [here/'judge.py',here/'sandbox_worker.py']}

    def check(self,row):
        import json
        key = digest(dict(id=row['id'],source=row['source'],tests=row['tests'],kind=row['test_type'],
            metadata=row.get('metadata',{}),references=row['reference_solutions'],
            judge=self.judge_identity,timeout=60))
        path = self.directory/(key+'.json')
        if path.exists():
            cached=json.loads(path.read_text())
            checksum=cached.pop('cache_sha256',None)
            if checksum!=digest(cached) or cached.get('reference_cache_key')!=key or type(cached.get('accepted')) is not bool:
                raise ValueError('Changed or malformed reference execution cache')
            if cached['accepted'] and (cached.get('reference_code') not in row['reference_solutions'] or
                cached.get('tests_run',0)<=0 or cached.get('tests_run')!=cached.get('tests_total')):
                raise ValueError('Reference cache falsely accepts incomplete tests')
            return cached
        verdict = dict(id=row['id'],source=row['source'],accepted=False,reason='no_passing_python3_reference',
            reference_code='',attempts=[],reference_cache_key=key)
        attempts = 0
        for code in dict.fromkeys(row['reference_solutions']):
            try:
                ast.parse(code)
            except (SyntaxError,ValueError):
                continue
            result = checked_judge(row,code)
            verdict['attempts'].append(dict(code_sha256=digest(code),**result))
            attempts += 1
            if result['accepted']:
                verdict.update(accepted=True,reason='reference_passed_all_tests',reference_code=code,
                    tests_run=result['tests_run'],tests_total=result['tests_total'])
                break
            if attempts >= 5:
                break
        write_json(path,dict(verdict,cache_sha256=digest(verdict)))
        return verdict

    def run(self,storage):
        frame = storage.read('dataframe')
        rows = frame.to_dict('records')
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            self.verdicts = list(pool.map(self.check,rows))
        frame = frame.copy()
        frame['reference_code'] = [v['reference_code'] for v in self.verdicts]
        frame['reference_cache_key'] = [v['reference_cache_key'] for v in self.verdicts]
        storage.write(frame.loc[[v['accepted'] for v in self.verdicts]].copy())
        return ['reference_code','reference_cache_key']


class CodeExtractionFilter(OperatorABC):
    def __init__(self):
        self.verdicts = []

    def run(self,storage,input_key='answer'):
        frame = storage.read('dataframe')
        codes,keep,self.verdicts = [],[],[]
        for row in frame.to_dict('records'):
            code,reason = '','extracted_complete_python_code'
            try:
                reasoning,_ = split_answer(row[input_key])
                words = reasoning.split()
                if len(words) >= 100:
                    repeated = collections.Counter(tuple(words[i:i+20]) for i in range(len(words)-19))
                    if max(repeated.values(),default=0) >= 6:
                        raise ValueError('repeated_reasoning_loop')
                code = extract_code(row[input_key],row)
            except Exception as exc:
                reason = type(exc).__name__+':'+str(exc)[:200]
            accepted = bool(code)
            codes.append(code)
            keep.append(accepted)
            self.verdicts.append(dict(id=row['id'],source=row['source'],accepted=accepted,reason=reason))
        frame = frame.copy()
        frame['code'] = codes
        storage.write(frame.loc[keep].copy())
        return ['code']


class CodeExecutionRejectionFilter(OperatorABC):
    def __init__(self,workers=16):
        self.workers,self.verdicts = workers,[]

    def run(self,storage):
        frame = storage.read('dataframe')
        rows = frame.to_dict('records')
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            results = list(pool.map(lambda row:checked_judge(row,row['code']),rows))
        self.verdicts = [dict(id=row['id'],source=row['source'],**value) for row,value in zip(rows,results)]
        frame = frame.copy()
        frame['execution'] = results
        storage.write(frame.loc[[r['accepted'] for r in results]].copy())
        return ['execution']
