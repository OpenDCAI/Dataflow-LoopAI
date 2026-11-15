from __future__ import annotations

import collections
import json
import re

import pandas as pd
from dataflow.core import OperatorABC
from dataflow.core.prompt import DIYPromptABC
from dataflow.operators.reasoning import ReasoningQuestionFilter
from dataflow.utils.storage import FileStorage

from .common import final_answer, math_equal, read_jsonl


class ExactStringFileStorage(FileStorage):
    """Preserve JSON string answers such as '001' rather than pandas type inference."""
    def _load_local_file(self, file_path, file_type):
        if file_type == 'jsonl':
            return pd.DataFrame(list(read_jsonl(file_path)))
        return super()._load_local_file(file_path, file_type)


class OriginalQuestionPrompt(DIYPromptABC):
    def build_prompt(self, question):
        return question


class StrictReasoningQuestionFilter(ReasoningQuestionFilter):
    """Use native question filtering, replacing its permissive substring parser."""
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.verdicts = []

    def ResolveResponse(self, response):
        try:
            text = response.strip()
            if text.startswith('```'):
                match = re.fullmatch(r'```(?:json)?\s*([\s\S]*?)\s*```', text)
                if not match:
                    raise ValueError('malformed_json_fence')
                text = match[1]
            value = json.loads(text)
            if not isinstance(value, dict) or type(value.get('judgement_test')) is not bool:
                raise ValueError('missing_boolean_judgment')
            result = value['judgement_test']
            self.verdicts.append(dict(accepted=result, reason=str(value.get('reason', ''))))
            return result
        except (ValueError, TypeError, AttributeError):
            self.verdicts.append(dict(accepted=False, reason='invalid_or_empty_judgment_json'))
            return False


class MathAnswerRejectionFilter(OperatorABC):
    """Final-only math equivalence plus complete native reasoning and format gates."""
    def __init__(self):
        self.verdicts = []

    def run(self, storage, input_key='answer', gold_key='gold answer'):
        frame = storage.read('dataframe')
        self.verdicts = []
        extracted, keep = [], []
        for row in frame.to_dict('records'):
            verdict = dict(id=row['id'], source=row['source'], accepted=False, reason='',
                           generated_final_answer='', reference_answer=row[gold_key])
            answer = row.get(input_key, '')
            try:
                candidate = final_answer(answer)
                verdict['generated_final_answer'] = candidate
                # Repetition indicates a broken reasoning completion even if an
                # answer box happens to match. Never rewrite/shorten its trace.
                reasoning = answer.split('</think>', 1)[0][len('<think>'):]
                words = re.findall(r'\w+|[^\w\s]', reasoning)
                if len(words) >= 100:
                    grams = collections.Counter(tuple(words[i:i+20]) for i in range(len(words)-19))
                    if max(grams.values(), default=0) >= 5:
                        raise ValueError('repeated_reasoning_loop')
                if not math_equal(row[gold_key], candidate, row['source']):
                    raise ValueError('math_verify_mismatch_or_unparseable')
                verdict.update(accepted=True, reason='accepted_math_equivalent')
            except Exception as exc:
                verdict['reason'] = str(exc)[:250]
            self.verdicts.append(verdict)
            extracted.append(verdict['generated_final_answer'])
            keep.append(verdict['accepted'])
        frame = frame.copy()
        frame['generated_final_answer'] = extracted
        storage.write(frame.loc[keep].copy())
        return [input_key, gold_key, 'generated_final_answer']
