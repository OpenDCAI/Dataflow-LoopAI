from __future__ import annotations

import functools
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests
from dataflow.serving import APILLMServing_request
from transformers import AutoTokenizer

from loopai.schema.model_pool import StarterModelPool, chat_completions_url, load_starter_system_config_sync
from .common import digest, native_answer, read_jsonl, write_json

CONTEXT = 16384
SYSTEM = ('Solve the programming problem in Python 3. Reason carefully in your native thinking channel. '
          'Respect the required interface, constraints, input/output format, and edge cases. '
          'Do not claim you executed code or tests. After reasoning, give your complete implementation '
          'in exactly one fenced python code block. Use only the Python standard library.')


@functools.lru_cache(maxsize=1)
def tokenizer():
    return AutoTokenizer.from_pretrained(os.environ.get('CODE_TOKENIZER',
        '/vepfs-mlp2/c20250602/500050/models/Qwen3-32B'), local_files_only=True)


def prompt_tokens(messages):
    return len(tokenizer().apply_chat_template(messages, tokenize=True,
        add_generation_prompt=True, enable_thinking=True))


class CodeServing(APILLMServing_request):
    def __init__(self, directory, max_workers=64):
        pool = StarterModelPool(load_starter_system_config_sync(prefer_db=False))
        entry, _, _ = pool.resolve_role_entry('rollout')
        if entry is None:
            raise ValueError('No configured rollout teacher')
        os.environ['CODE_DISTILL_API_KEY'] = entry.resolved_api_key()
        super().__init__(api_url=chat_completions_url(entry.base_url), model_name=entry.model_name,
            key_name_of_api_key='CODE_DISTILL_API_KEY', max_workers=min(max_workers, entry.maxworker, 64),
            connect_timeout=10, read_timeout=1800, max_retries=0)
        self.session.trust_env = False
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.log = self.directory / 'teacher_requests.jsonl'
        self.lock = threading.Lock()
        self.cache, self.records = {}, {}
        tokenizer()
        if self.log.exists():
            raw = self.log.read_bytes()
            if raw and not raw.endswith(b'\n'):
                end = raw.rfind(b'\n') + 1
                self.log.with_suffix(f'.interrupted-{time.time_ns()}.bin').write_bytes(raw[end:])
                with self.log.open('r+b') as stream:
                    stream.truncate(end)
            for record in read_jsonl(self.log):
                if record.get('terminal'):
                    body,_ = self.body(record['messages'])
                    if digest(body) != record['request_sha256']:
                        raise ValueError('Changed cached request parameters')
                    if record.get('ok') and native_answer(record['message'],record['finish_reason']) != record.get('output'):
                        raise ValueError('Cached output differs from native API response')
                    self.cache[record['request_sha256']] = record.get('output', '')
                    self.records[record['request_sha256']] = record
        write_json(self.directory / 'config.json', dict(model=self.model_name, api_url=self.api_url,
            max_workers=self.max_workers, context_tokens=CONTEXT, thinking=True, system=SYSTEM,
            temperature=0.6, top_p=0.95, top_k=20))

    def generate_from_input(self, user_inputs, system_prompt=None, json_schema=None):
        # Native DataFlow's base pool swallows worker exceptions into None.
        # Transport outages must leave the chunk pending, never delete its rows.
        results = ['']*len(user_inputs)
        errors = []
        with ThreadPoolExecutor(max_workers=self.max_workers) as pool:
            futures = [pool.submit(self._api_chat_id_retry,id=i,
                payload=[dict(role='system',content=system_prompt or SYSTEM),dict(role='user',content=prompt)],
                model=self.model_name,json_schema=json_schema) for i,prompt in enumerate(user_inputs)]
            for future in as_completed(futures):
                try:
                    index,value = future.result()
                    results[index] = value
                except Exception as exc:
                    errors.append(type(exc).__name__)
        if errors:
            raise RuntimeError('Teacher infrastructure failed; chunk remains uncommitted: '+','.join(errors))
        return results

    def body(self, payload):
        count = prompt_tokens(payload)
        if CONTEXT - count - 32 < 2048:
            raise ValueError('insufficient_completion_budget')
        return dict(model=self.model_name, messages=payload, max_tokens=CONTEXT - count - 32,
            temperature=0.6, top_p=0.95, top_k=20, chat_template_kwargs={'enable_thinking':True}), count

    def evidence(self, prompt):
        body, _ = self.body([dict(role='system', content=SYSTEM), dict(role='user', content=prompt)])
        return self.records.get(digest(body), {})

    def _api_chat_id_retry(self, id, payload, model, is_embedding=False, json_schema=None):
        body, count = self.body(payload)
        key = digest(body)
        with self.lock:
            if key in self.cache:
                return id, self.cache[key]
        for attempt in range(4):
            record = dict(request_sha256=key, messages=payload, model=model, prompt_tokens=count,
                max_tokens=body['max_tokens'], context_tokens=CONTEXT, thinking=True,
                attempt=attempt+1, time=time.time(), ok=False, output='')
            retry = False
            try:
                response = self.session.post(self.api_url, headers=self.headers, json=body, timeout=self.timeout)
                record['http_status'] = response.status_code
                if not response.ok:
                    retry = response.status_code in (408,429,500,502,503,504)
                    raise ValueError('HTTP ' + str(response.status_code))
                data = response.json()
                choice = data['choices'][0]
                record.update(message=choice['message'], finish_reason=choice['finish_reason'], usage=data.get('usage',{}))
                if data.get('usage',{}).get('total_tokens',0) > CONTEXT:
                    raise ValueError('reported_context_exceeded')
                record.update(output=native_answer(choice['message'], choice['finish_reason']), ok=True)
            except Exception as exc:
                # Never persist credential-bearing request exceptions or response bodies.
                record['error'] = type(exc).__name__ + (':' + str(exc)[:150] if isinstance(exc,ValueError) else '')
                retry = retry or isinstance(exc, requests.RequestException)
            configuration_error = record.get('http_status') in (401,403,404)
            record['terminal'] = record['ok'] or (not retry and not configuration_error)
            with self.lock:
                with self.log.open('a', encoding='utf-8') as stream:
                    stream.write(json.dumps(record, ensure_ascii=False) + '\n')
                    stream.flush()
                    os.fsync(stream.fileno())
                if record['terminal']:
                    self.cache[key], self.records[key] = record['output'], record
            if configuration_error:
                raise RuntimeError('Teacher endpoint configuration error')
            if record['terminal']:
                return id, record['output']
            if attempt == 3:
                raise RuntimeError('Teacher transient retries exhausted; response remains pending')
            time.sleep(2**attempt)
        return id, ''
