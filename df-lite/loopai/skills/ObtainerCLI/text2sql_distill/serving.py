from __future__ import annotations

import functools
import hashlib
import json
import os
import re
import threading
import time
import uuid
from pathlib import Path

import requests
from dataflow.serving import APILLMServing_request
from transformers import AutoTokenizer
from loopai.schema.model_pool import StarterModelPool, chat_completions_url, load_starter_system_config_sync

SYSTEM = ('Solve the original database question using the supplied evidence and schema. '
          'Reason carefully in your native thinking channel. Do not claim to have executed queries. '
          'The final response must contain exactly one complete read-only SQLite query in a ```sql code block. '
          'Use SpatiaLite functions only if the task uses spatial geometry. Return only the requested columns.')
CONTEXT = 16384


@functools.lru_cache(maxsize=1)
def tokenizer():
    return AutoTokenizer.from_pretrained(os.getenv('TEXT2SQL_TOKENIZER',
        '/vepfs-mlp2/c20250602/500050/models/Qwen3-32B'), local_files_only=True)


def prompt(row):
    # Explicit whitelist: neither the reference SQL nor its result can enter generation.
    return '\n\n'.join(f'{title}:\n{row[key]}' for title, key in (
        ('Question', 'question'), ('Evidence', 'evidence'), ('Database schema', 'schema')))


def messages_for(user_prompt):
    return [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': user_prompt}]


def input_tokens(user_prompt):
    return len(tokenizer().apply_chat_template(messages_for(user_prompt), tokenize=True,
               add_generation_prompt=True, enable_thinking=True))


def native_answer(message, finish_reason):
    if finish_reason != 'stop':
        raise ValueError(f'Incomplete completion: {finish_reason}')
    content = message.get('content') or ''
    reasoning = message.get('reasoning_content') or message.get('reasoning') or ''
    if not isinstance(content, str) or not isinstance(reasoning, str):
        raise ValueError('Non-text completion')
    if message.get('reasoning_content') and message.get('reasoning') and message['reasoning_content'] != message['reasoning']:
        raise ValueError('Conflicting native thinking fields')
    if '</think>' in content:
        if reasoning:
            raise ValueError('Duplicate native thinking fields')
        content = content.strip()
        if not content.startswith('<think>'):
            content = '<think>' + content
        if not re.fullmatch(r'<think>[\s\S]*?\S[\s\S]*?</think>[\s\S]*?\S[\s\S]*', content):
            raise ValueError('Missing reasoning or final response')
        return content
    if '<think>' in content or not reasoning.strip() or not content.strip():
        raise ValueError('Missing complete native thinking or final answer')
    if '<think>' in reasoning or '</think>' in reasoning:
        raise ValueError('Malformed native thinking')
    # Keep the reasoning and final text verbatim. The tags serialize the API's two channels.
    return '<think>' + reasoning + '</think>' + content


def recover_request_log(path):
    """Keep completed responses usable after a kill during the last JSONL write."""
    path = Path(path)
    raw = path.read_bytes()
    if raw and not raw.endswith(b'\n'):
        end = raw.rfind(b'\n') + 1
        backup = path.with_name(path.name + f'.interrupted-{uuid.uuid4().hex}.bin')
        backup.write_bytes(raw[end:])
        with path.open('r+b') as stream:
            stream.truncate(end)
            stream.flush()
            os.fsync(stream.fileno())
        raw = raw[:end]
    result = []
    for line in raw.decode('utf-8').splitlines():
        try:
            result.append(json.loads(line))
        except ValueError:
            continue
    return result


class Teacher(APILLMServing_request):
    lock = threading.Lock()

    def __init__(self, directory, max_workers=64):
        pool = StarterModelPool(load_starter_system_config_sync(prefer_db=False))
        entry, _, _ = pool.resolve_role_entry('rollout')
        if entry is None or entry.model_name != 'qwen3-32b':
            raise ValueError('Starter rollout role must resolve to qwen3-32b')
        os.environ['TEXT2SQL_DISTILL_API_KEY'] = entry.resolved_api_key()
        super().__init__(api_url=chat_completions_url(entry.base_url), model_name=entry.model_name,
            key_name_of_api_key='TEXT2SQL_DISTILL_API_KEY', max_workers=min(64, max_workers, entry.maxworker),
            connect_timeout=10, read_timeout=1800, max_retries=0, temperature=0.6,
            top_p=0.95, top_k=20, chat_template_kwargs={'enable_thinking': True})
        self.session.trust_env = False
        self.tokenizer = tokenizer()  # Load once before the 64 worker threads start.
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.response_cache = {}
        log = self.directory / 'teacher_requests.jsonl'
        if log.exists():
            for record in recover_request_log(log):
                try:
                    if record.get('ok'):
                        self.response_cache[record['request_sha256']] = native_answer(
                            record['message'], record['finish_reason'])
                    elif record.get('terminal'):
                        self.response_cache[record['request_sha256']] = ''
                except (ValueError, KeyError):
                    continue

    def _api_chat_id_retry(self, id, payload, model, is_embedding=False, json_schema=None):
        call_id = uuid.uuid4().hex
        count = len(self.tokenizer.apply_chat_template(payload, tokenize=True,
                    add_generation_prompt=True, enable_thinking=True))
        if count + 32 >= CONTEXT:
            return id, ''
        body = dict(model=model, messages=payload, **self.configs, max_tokens=CONTEXT - count - 32)
        request_hash = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
        if request_hash in self.response_cache:
            return id, self.response_cache[request_hash]
        for attempt in range(4):
            record = dict(call_id=call_id, index=id, attempt=attempt + 1, model=model, messages=payload,
                          prompt_tokens=count, max_tokens=body['max_tokens'], context_tokens=CONTEXT,
                          enable_thinking=True, request_sha256=request_hash, ok=False, time=time.time())
            retry = False
            answer = ''
            try:
                response = self.session.post(self.api_url, headers=self.headers, json=body, timeout=self.timeout)
                record['http_status'] = response.status_code
                if response.status_code >= 400:
                    retry = response.status_code in (408, 429, 500, 502, 503, 504)
                    raise ValueError(f'Teacher HTTP {response.status_code}')
                data = response.json()
                choice = data['choices'][0]
                record.update(message=choice['message'], finish_reason=choice['finish_reason'], usage=data.get('usage'))
                if data.get('usage', {}).get('total_tokens', 0) > CONTEXT:
                    raise ValueError('Reported input + reasoning + final tokens exceeds 16K')
                answer = native_answer(choice['message'], choice['finish_reason'])
                record['ok'] = True
            except Exception as exc:
                record['error'] = type(exc).__name__ + ': ' + str(exc)[:300]
                # Only transport failures retry. Incorrect/truncated candidates are rejected directly.
                retry = retry or isinstance(exc, requests.RequestException)
            record['terminal'] = record['ok'] or not retry or attempt == 3
            with self.lock:
                with (self.directory / 'teacher_requests.jsonl').open('a') as stream:
                    stream.write(json.dumps(record, ensure_ascii=False) + '\n')
                    stream.flush()
                    os.fsync(stream.fileno())
            if record['ok'] or not retry:
                self.response_cache[request_hash] = answer
                return id, answer
            if attempt < 3:
                time.sleep(min(2 ** attempt, 8))
        self.response_cache[request_hash] = ''
        return id, ''
