from __future__ import annotations

import functools
import datetime
import uuid
import hashlib
import json
import os
import re
import threading
import time
from pathlib import Path

import requests
from dataflow.serving import APILLMServing_request
from transformers import AutoTokenizer

from loopai.schema.model_pool import StarterModelPool, chat_completions_url, load_starter_system_config_sync
from .validation import complete_answer, split_completion
from .audit import grounded_claim_audit


@functools.lru_cache(maxsize=1)
def tokenizer():
    return AutoTokenizer.from_pretrained(
        os.getenv('TEXT2SQL_TOKENIZER', '/vepfs-mlp2/c20250602/500050/models/Qwen3-32B'),
        local_files_only=True,
    )


def teacher_service_failures(directory: Path) -> list[dict]:
    """Distinguish exhausted transport calls from ordinary candidate rejection."""
    calls = {}
    for file in directory.glob('*/teacher_requests.jsonl'):
        for line in file.read_text().splitlines():
            record = json.loads(line)
            # New logs have stable IDs across format and transport retries.
            if record.get('call_id'):
                calls[(file.parent.name, record['call_id'])] = record
    failures = []
    for (db, call_id), record in calls.items():
        if not record.get('ok') and record.get('transport_failure'):
            failures.append({'db_id': db, 'stage': record['stage'], 'call_id': call_id,
                             'http_status': record.get('http_status'), 'attempts': record['attempt'],
                             'error': 'Teacher service failed after bounded retries'})
    return failures


class Teacher(APILLMServing_request):
    """Native DataFlow serving interface with complete answers and durable evidence.

    Failure returns an empty candidate after bounded retries; downstream native
    filters reject that candidate, while other databases continue to completion.
    """
    capacity = threading.BoundedSemaphore(64)
    audit_lock = threading.Lock()

    def __init__(self, directory: Path, stage: str, *, full_answer: bool = False):
        pool = StarterModelPool(load_starter_system_config_sync(prefer_db=False))
        entry, _, _ = pool.resolve_role_entry('rollout')
        if entry is None or entry.model_name != 'qwen3-32b':
            raise ValueError('Register qwen3-32b as the Starter rollout teacher')
        os.environ['DF_API_KEY'] = entry.resolved_api_key()
        super().__init__(api_url=chat_completions_url(entry.base_url), model_name=entry.model_name,
                         key_name_of_api_key='DF_API_KEY', max_workers=min(64, entry.maxworker),
                         max_retries=2, connect_timeout=10, read_timeout=1800,
                         temperature=0.6, top_p=0.95, top_k=20,
                         chat_template_kwargs={'enable_thinking': True})
        self.session.trust_env = False
        self.stage = stage
        self.full_answer = full_answer
        self.context_tokens = 16384 if full_answer else 8192
        self.output_cap = self.context_tokens
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=True)
        self.audit_file = directory / 'teacher_requests.jsonl'

    def _api_chat_id_retry(self, id, payload, model, is_embedding=False, json_schema=None):
        if is_embedding:
            raise ValueError('Embeddings use a separate serving client')
        format_retry = False
        model_failures = transport_failures = 0
        call_id = uuid.uuid4().hex
        for attempt in range(8):
            started = time.monotonic()
            attempt_payload = payload
            if attempt and format_retry and self.stage in ('correspondence', 'specification', 'candidate_audit', 'audit'):
                requirement = ('Reply with the single word YES or NO only; no explanation or code fence.'
                               if self.stage == 'correspondence' else
                               'Reply with exactly the requested JSON object only; no explanation or code fence.')
                if self.stage == 'specification':
                    requirement += (' Use issues=[] when unambiguous is true. Never use empty issue strings. '
                                    'When unambiguous is false, state the concrete ambiguity.')
                if self.stage == 'audit':
                    requirement += (' Include one claim_checks item for every reasoning_units integer id, '
                                    'using source_id, verdict and basis. Do not generate quotations.')
                attempt_payload = [dict(message) for message in payload]
                attempt_payload[-1]['content'] += '\n\nRequired response format: ' + requirement
            record = {'stage': self.stage, 'attempt': attempt + 1, 'model': model,
                      'call_id': call_id, 'request_index': id,
                      'started_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                      'messages': attempt_payload, 'context_tokens': self.context_tokens,
                      'thinking': True, 'complete_answer_mode': self.full_answer}
            retry_delay, retry = 0, False
            try:
                count = len(tokenizer().apply_chat_template(attempt_payload, tokenize=True,
                            add_generation_prompt=True, enable_thinking=True))
                budget = min(self.output_cap, self.context_tokens - count - 32)
                if budget < 1:
                    raise ValueError('Prompt exceeds stage context window')
                body = {'model': model, 'messages': attempt_payload, **self.configs, 'max_tokens': budget}
                if json_schema:
                    body['response_format'] = {'type': 'json_schema', 'json_schema': {
                        'name': 'answer', 'strict': True, 'schema': json_schema}}
                record.update(prompt_tokens=count, max_tokens=budget,
                              request_sha256=hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest())
                with self.capacity:
                    response = self.session.post(self.api_url, headers=self.headers, json=body, timeout=self.timeout)
                record['http_status'] = response.status_code
                if response.status_code >= 400:
                    # Preserve bounded standard error details, never headers/keys.
                    try:
                        error = response.json()
                        detail = error.get('error', error.get('detail')) if isinstance(error, dict) else None
                        if isinstance(detail, dict):
                            detail = {k: detail.get(k) for k in ('message', 'type', 'code')}
                        record['server_error'] = str(detail)[:1000]
                    except Exception:
                        pass
                response.raise_for_status()
                data = response.json()
                choice = data['choices'][0]
                record.update(usage=data.get('usage'), finish_reason=choice.get('finish_reason'),
                              response=choice['message'])
                if self.full_answer:
                    answer = complete_answer(choice['message'], choice.get('finish_reason'))
                else:
                    _, answer = split_completion(choice['message'], choice.get('finish_reason'))
                    # Retry malformed judge replies instead of silently losing an
                    # affirmative result or parsing an explanatory contradiction.
                    if self.stage == 'correspondence':
                        plain = re.sub(r'^```(?:text|plaintext)?\s*|\s*```$', '', answer.strip(), flags=re.I)
                        if plain.strip().upper() not in ('YES', 'NO'):
                            format_retry = True
                            raise ValueError('Correspondence reply must be exactly YES or NO')
                    elif self.stage in ('audit', 'candidate_audit', 'specification'):
                        format_retry = True
                        plain = re.sub(r'^```(?:json)?\s*|\s*```$', '', answer.strip(), flags=re.I)
                        audit = json.loads(plain)
                        if self.stage == 'specification':
                            fields = audit.get('answer_fields') if isinstance(audit,dict) else None
                            if (not isinstance(fields,list) or not fields or
                                    not all(isinstance(f,str) and f.strip() for f in fields) or
                                    type(audit.get('unambiguous')) is not bool or not isinstance(audit.get('issues'),list)):
                                raise ValueError('Invalid independent task specification')
                            issues=audit['issues']
                            if (any(not isinstance(issue,str) or not issue.strip() for issue in issues)
                                    or audit['unambiguous'] != (issues==[])):
                                raise ValueError('Specification issues must be concrete; unambiguous tasks require issues=[]')
                        else:
                            flags = ('correct', 'bird_style') if self.stage == 'candidate_audit' else ('correct', 'reasoning_valid', 'bird_style')
                            if (not isinstance(audit, dict) or
                                any(type(audit.get(k)) is not bool for k in flags) or
                                not isinstance(audit.get('issues'), list) or
                                audit.get('difficulty') not in ('simple', 'moderate', 'challenging')):
                                raise ValueError('Invalid structured semantic audit')
                            if self.stage=='audit':
                                context = json.loads(payload[-1]['content'].split(
                                    'Candidate and diagnostics follow:\n',1)[1])
                                grounded_claim_audit(audit, context['reasoning_units'])
                        format_retry = False
                record['ok'] = True
                return id, answer
            except Exception as exc:
                status = record.get('http_status')
                network_error = status in (408, 429, 500, 502, 503, 504) or (
                    isinstance(exc, requests.RequestException) and status is None)
                http_error = status is not None and status >= 400
                if network_error:
                    transport_failures += 1
                    retry = transport_failures < 6
                    retry_delay = min(30, 2**transport_failures)
                elif not http_error:
                    model_failures += 1
                    retry = model_failures < 2
                    retry_delay = 1
                record.update(ok=False, error=str(exc), transport_failure=bool(network_error or http_error),
                              exhausted=not retry, retry_delay_seconds=retry_delay if retry else 0)
            finally:
                record['seconds'] = round(time.monotonic() - started, 3)
                with self.audit_lock:
                    with self.audit_file.open('a') as stream:
                        stream.write(json.dumps(record, ensure_ascii=False) + '\n')
            if not retry:
                break
            time.sleep(retry_delay)
        return id, ''
