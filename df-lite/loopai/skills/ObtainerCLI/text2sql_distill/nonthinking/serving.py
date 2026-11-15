from __future__ import annotations

import hashlib
import json
from pathlib import Path
import threading
import time
import uuid

import requests
from dataflow.serving import APILLMServing_request
from loopai.schema.model_pool import StarterModelPool, chat_completions_url, load_starter_system_config_sync
from ..serving import CONTEXT, recover_request_log, tokenizer

SYSTEM = (
    'Solve the original database question using the supplied evidence and schema. '
    'Return exactly one complete read-only SQLite query in a ```sql code block. '
    'Do not include reasoning, analysis, explanations, or thinking tags. '
    'Do not claim to have executed queries. '
    'Use SpatiaLite functions only if the task uses spatial geometry. '
    'Return only the requested columns.'
)
MAX_TOKENS = 4096
MARGIN = 32


def messages_for(text):
    return [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': text}]


def input_tokens(text):
    return len(tokenizer().apply_chat_template(
        messages_for(text), tokenize=True, add_generation_prompt=True, enable_thinking=False))


def direct_answer(message, finish_reason):
    if finish_reason != 'stop':
        raise ValueError('Incomplete completion: ' + str(finish_reason))
    content = message.get('content')
    if not isinstance(content, str) or not content.strip():
        raise ValueError('Empty or non-text SQL answer')
    for field in ['reasoning_content', 'reasoning']:
        reasoning = message.get(field)
        if reasoning is not None and (not isinstance(reasoning, str) or reasoning.strip()):
            raise ValueError('Unexpected reasoning channel in non-thinking mode')
    if any(tag in content.lower() for tag in ['<think', '</think', '<|im_', '<|endoftext|>']):
        raise ValueError('Unexpected thinking or chat tokens in SQL answer')
    return content


def make_body(model, messages, configs, prompt_tokens):
    if prompt_tokens + MAX_TOKENS + MARGIN > CONTEXT:
        raise ValueError('Insufficient context for the full 4096-token generation budget')
    body = dict(model=model, messages=messages, **configs)
    body['max_tokens'] = MAX_TOKENS
    body['chat_template_kwargs'] = {'enable_thinking': False}
    return body


def body_hash(body):
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


class Teacher(APILLMServing_request):
    lock = threading.Lock()

    def __init__(self, directory, max_workers=64):
        import os
        pool = StarterModelPool(load_starter_system_config_sync(prefer_db=False))
        entry, _, _ = pool.resolve_role_entry('rollout')
        if entry is None or entry.model_name != 'qwen3-32b':
            raise ValueError('Current rollout endpoint must serve qwen3-32b')
        bases = os.getenv('TEXT2SQL_NONTHINK_API_BASES',
            'http://192.168.7.137:18080/v1').split(',')
        self.api_urls = [chat_completions_url(base.strip()) for base in bases]
        key_file = Path(os.getenv('TEXT2SQL_NONTHINK_API_KEY_FILE',
            '/vepfs-mlp2/c20250602/500050/lh/binrui/qwen32b-pool/api.key'))
        os.environ['TEXT2SQL_NONTHINK_API_KEY'] = key_file.read_text().strip()
        super().__init__(api_url=self.api_urls[0], model_name=entry.model_name,
            key_name_of_api_key='TEXT2SQL_NONTHINK_API_KEY', max_workers=min(64, max_workers, entry.maxworker),
            connect_timeout=10, read_timeout=1800, max_retries=0,
            temperature=0.6, top_p=0.95, top_k=20,
            chat_template_kwargs={'enable_thinking': False})
        self.session.trust_env = False
        for url in self.api_urls:
            response = self.session.get(url.rsplit('/chat/completions',1)[0]+'/models',
                                        headers=self.headers,timeout=10)
            response.raise_for_status()
            if not any(m.get('id') == self.model_name for m in response.json().get('data',[])):
                raise ValueError('A configured backend does not serve qwen3-32b')
        self.tokenizer = tokenizer()
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.response_cache = {}
        self.successful_requests = {}
        path = self.directory/'teacher_requests.jsonl'
        if path.exists():
            for record in recover_request_log(path):
                key = record.get('request_sha256')
                if not key or record.get('enable_thinking') is not False or record.get('max_tokens') != MAX_TOKENS:
                    raise ValueError('Request cache is not from this non-thinking 4K pipeline')
                try:
                    if record.get('ok'):
                        answer = direct_answer(record['message'], record['finish_reason'])
                        self.response_cache[key] = answer
                        self.successful_requests[key] = record
                    elif record.get('terminal'):
                        self.response_cache[key] = ''
                except (KeyError, ValueError):
                    continue

    def request_hash(self, text):
        return body_hash(make_body(self.model_name, messages_for(text), self.configs, input_tokens(text)))

    def _api_chat_id_retry(self, id, payload, model, is_embedding=False, json_schema=None):
        count = len(self.tokenizer.apply_chat_template(payload, tokenize=True,
                    add_generation_prompt=True, enable_thinking=False))
        body = make_body(model, payload, self.configs, count)
        key = body_hash(body)
        if key in self.response_cache:
            return id, self.response_cache[key]
        for attempt in range(4):
            api_url = self.api_urls[(int(key[:8],16)+attempt)%len(self.api_urls)]
            record = dict(call_id=uuid.uuid4().hex, index=id, attempt=attempt+1,
                model=model, api_url=api_url, messages=payload, prompt_tokens=count, max_tokens=MAX_TOKENS,
                context_tokens=CONTEXT, enable_thinking=False,
                chat_template_kwargs=body['chat_template_kwargs'],
                request_sha256=key, ok=False, time=time.time())
            retry, answer = False, ''
            started = time.monotonic()
            try:
                response = self.session.post(api_url, headers=self.headers, json=body, timeout=self.timeout)
                record['http_status'] = response.status_code
                if response.status_code >= 400:
                    retry = response.status_code in (408,429,500,502,503,504)
                    raise ValueError('Teacher HTTP ' + str(response.status_code))
                data = response.json()
                choice = data['choices'][0]
                usage = data.get('usage') or {}
                record.update(message=choice['message'],finish_reason=choice['finish_reason'],usage=usage)
                if usage.get('completion_tokens',0) > MAX_TOKENS or usage.get('total_tokens',0) > CONTEXT:
                    raise ValueError('API usage exceeded the configured generation/context limit')
                answer = direct_answer(choice['message'],choice['finish_reason'])
                record['ok'] = True
            except Exception as exc:
                record['error'] = type(exc).__name__ + ': ' + str(exc)[:300]
                retry = retry or isinstance(exc, requests.RequestException)
            record['terminal'] = record['ok'] or not retry or attempt == 3
            record['elapsed_seconds'] = time.monotonic()-started
            with self.lock:
                with (self.directory/'teacher_requests.jsonl').open('a') as stream:
                    stream.write(json.dumps(record,ensure_ascii=False)+'\n')
                    stream.flush()
                    # Completed responses survive process restarts, including before a batch commit.
                    import os
                    os.fsync(stream.fileno())
                if record['ok']:
                    self.successful_requests[key] = record
            if record['ok'] or not retry or attempt == 3:
                self.response_cache[key] = answer
                return id,answer
            time.sleep(min(2**attempt,8))
        raise AssertionError('Unreachable retry state')
