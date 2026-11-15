"""python -m loopai.skills.ObtainerCLI.text2sql_distill.pipeline --help"""
from __future__ import annotations

import argparse
import collections
import fcntl
import hashlib
import json
import os
import random
from pathlib import Path

import pandas as pd
from dataflow.core import OperatorABC
from dataflow.operators.general_text import ContentNullFilter, HashDeduplicateFilter, WordNumberFilter
from dataflow.operators.core_text import PromptedGenerator, GeneralFilter, PandasOperator
from dataflow.utils.storage import DummyStorage

from .sources import load_sources, records
from .serving import Teacher, SYSTEM, CONTEXT, input_tokens, prompt, tokenizer
from .operators import SQLAnswerExtractionOperator, SQLExecutionEquivalenceFilter


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    with temporary.open('w') as stream:
        stream.write(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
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


class FrameStorage(DummyStorage):
    """Fill the missing ABC method in DataFlow 1.0.10's native DummyStorage."""
    def get_keys_from_dataframe(self):
        return list(self.read('dataframe').columns)


def memory_storage(rows):
    storage = FrameStorage()
    storage.write(pd.DataFrame(rows))
    return storage


def counts(rows):
    return dict(collections.Counter(row['source'] for row in rows))


def substantive_evidence(frame):
    placeholders = {'none', 'null', 'n/a', 'na', '...', '…', '<string>', '-', 'no evidence'}
    return ~frame['evidence'].map(lambda s: s.strip().casefold()).isin(placeholders)


def nonconflicting_reference(frame):
    # Conservatively reject duplicate tasks with conflicting publisher references.
    return frame.groupby('dedup_key')['reference_text'].transform('nunique') == 1


def select_balanced(rows, target, weights, seed):
    """Deterministic availability-aware quotas; never duplicate scarce source rows."""
    groups = collections.defaultdict(list)
    for row in rows:
        groups[row['source']].append(row)
    if target < len(groups):
        raise ValueError('Target must include at least one item per source')
    if len(rows) < target:
        raise ValueError(f'Only {len(rows)} rows survive rules, fewer than requested {target}')
    rng = random.Random(seed)
    for name in sorted(groups):
        rng.shuffle(groups[name])
    allocated = {name: 1 for name in groups}
    for _ in range(target - len(groups)):
        available = [name for name in groups if allocated[name] < len(groups[name])]
        name = min(available, key=lambda key: (allocated[key] / weights[key], key))
        allocated[name] += 1
    selected = [row for name in sorted(groups) for row in groups[name][:allocated[name]]]
    rng.shuffle(selected)
    return selected


class InputBudgetFilter(OperatorABC):
    def __init__(self, min_answer_tokens=4096, cache_path=None):
        self.min_answer_tokens = min_answer_tokens
        self.rejections = []
        self.cache_path = Path(cache_path) if cache_path else None
        self.fingerprint = hashlib.sha256((tokenizer().backend_tokenizer.to_str() +
                            str(tokenizer().chat_template) + SYSTEM).encode()).hexdigest()
        self.cache = {}
        if self.cache_path and self.cache_path.exists():
            data = json.loads(self.cache_path.read_text())
            if data['fingerprint'] == self.fingerprint:
                self.cache = data['tokens']

    def save_cache(self):
        if self.cache_path:
            write_json(self.cache_path, dict(fingerprint=self.fingerprint, tokens=self.cache))

    def run(self, storage):
        frame = storage.read('dataframe').copy()
        prompts, tokens, keep = [], [], []
        for i, row in enumerate(frame.to_dict('records')):
            text = prompt(row)
            key = hashlib.sha256(text.encode()).hexdigest()
            if key not in self.cache:
                self.cache[key] = input_tokens(text)
            size = self.cache[key]
            valid = size + self.min_answer_tokens + 32 <= CONTEXT
            prompts.append(text)
            tokens.append(size)
            keep.append(valid)
            if not valid:
                self.rejections.append(dict(id=row['id'], reason='prompt_budget', prompt_tokens=size))
            if (i + 1) % 1000 == 0:
                print(f'Context budget checked: {i + 1}/{len(frame)}', flush=True)
                self.save_cache()
        frame['prompt'], frame['prompt_tokens'] = prompts, tokens
        storage.write(frame.loc[keep].copy())
        self.save_cache()


def prepare(config_path, output, target=None):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    config = json.loads(Path(config_path).read_text())
    target = target or config.get('candidate_limit', 3000)
    rows = list(records(os.environ['DATAFLOW_INPUT'])) if os.getenv('DATAFLOW_INPUT') else list(load_sources(config))
    if not rows:
        raise ValueError('No source records loaded')
    expected = set(config['sources'])
    if set(counts(rows)) != expected:
        raise ValueError(f'Missing source: expected {expected}, got {counts(rows)}')
    write_jsonl(output / 'normalized.jsonl', rows)
    write_jsonl(output / 'adapter_rejections.jsonl', [dict(id=r['id'], source=r['source'],
        error=r['metadata']['adapter_error']) for r in rows if r['metadata'].get('adapter_error')])
    for row in rows:
        row['reference_text'] = '\n'.join(row['reference_sql'])
        row['dedup_key'] = json.dumps([row[k] for k in ('database_path','question','evidence')], ensure_ascii=False)
    storage = memory_storage(rows)
    stages, rejected = [dict(stage='read', counts=counts(rows), total=len(rows))], []

    def apply(name, operator, **kwargs):
        before = storage.read('dataframe').to_dict('records')
        operator.run(storage=storage, **kwargs)
        after = storage.read('dataframe').to_dict('records')
        kept = {row['id'] for row in after}
        rejected.extend(dict(id=row['id'], source=row['source'], reason=name)
                        for row in before if row['id'] not in kept)
        stages.append(dict(stage=name, counts=counts(after), total=len(after)))
        print(name, stages[-1], flush=True)

    for key in ('question', 'evidence', 'schema', 'reference_text'):
        apply(f'ContentNullFilter:{key}', ContentNullFilter(), input_key=key)
    apply('WordNumberFilter:question', WordNumberFilter(min_words=3, max_words=256), input_key='question')
    apply('GeneralFilter:evidence_and_reference', GeneralFilter([substantive_evidence, nonconflicting_reference]))
    # Deduplicate by actual database + original question/evidence, not by gold SQL.
    apply('HashDeduplicateFilter', HashDeduplicateFilter(hash_func='sha256'),
          input_key='dedup_key')
    budget = InputBudgetFilter(config.get('min_answer_tokens', 4096),
                              config.get('token_cache', output / 'token_cache.json'))
    apply('InputBudgetFilter', budget)
    survivors = storage.read('dataframe').to_dict('records')
    for source in expected:
        if not any(row['source'] == source for row in survivors):
            raise ValueError(f'No eligible rows for {source}; inspect rule_rejections.jsonl')
    def select(frame):
        return pd.DataFrame(select_balanced(frame.to_dict('records'), target,
            config.get('source_weights', {'bird': 70, 'sqale': 28, 'spatial': 2}), config.get('seed', 42)))

    apply('PandasOperator:availability_aware_selection', PandasOperator([select]))
    selected = storage.read('dataframe').to_dict('records')
    write_jsonl(output / 'rule_rejections.jsonl', rejected)
    write_jsonl(output / 'candidates.jsonl', selected)
    databases = sorted({row['database_path'] for row in selected})
    manifest = dict(config=config, stages=stages, candidate_sha256=sha256_file(output / 'candidates.jsonl'),
                    context_tokens=CONTEXT, thinking=True, database_files=[
                        dict(path=p, size=Path(p).stat().st_size, sha256=sha256_file(p)) for p in databases],
                    code_sha256={p.name: sha256_file(p) for p in Path(__file__).parent.glob('*.py')})
    source_paths = {options['questions'] for options in config['sources'].values() if 'questions' in options}
    if 'spatial' in config['sources']:
        source_paths.update(str(p) for p in Path(config['sources']['spatial']['root']).glob('*/QA-*.txt'))
    for row in selected:
        source_paths.update(row['metadata'].get('schema_documentation_files', []))
    manifest['source_files'] = [dict(path=str(p), sha256=sha256_file(p)) for p in sorted(source_paths)]
    write_json(output / 'manifest.json', manifest)
    print(json.dumps(stages[-1], ensure_ascii=False), flush=True)


def run(prepared, output, *, smoke_per_source=0, batch_size=64):
    prepared, output = Path(prepared), Path(output)
    output.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((prepared / 'manifest.json').read_text())
    if sha256_file(prepared / 'candidates.jsonl') != manifest['candidate_sha256']:
        raise ValueError('Prepared candidate file changed')
    if smoke_per_source:
        seen = collections.Counter()
        rows = []
        for row in records(prepared / 'candidates.jsonl'):
            if seen[row['source']] < smoke_per_source:
                rows.append(row)
                seen[row['source']] += 1
            if all(seen[name] >= smoke_per_source for name in manifest['config']['sources']):
                break
    else:
        rows = list(records(prepared / 'candidates.jsonl'))
    selected_databases = {row['database_path'] for row in rows}
    verified = set()
    for database in manifest['database_files']:
        if database['path'] in selected_databases:
            if sha256_file(database['path']) != database['sha256']:
                raise ValueError(f'Database changed: {database["path"]}')
            verified.add(database['path'])
    if verified != selected_databases:
        raise ValueError('Selected database is missing from the prepared manifest')
    teacher = Teacher(output / 'requests')
    run_identity = dict(candidate_sha256=manifest['candidate_sha256'], selected_ids=[r['id'] for r in rows],
                        prepared_manifest_sha256=sha256_file(prepared / 'manifest.json'),
                        system_prompt=SYSTEM, context_tokens=CONTEXT, thinking=True, batch_size=batch_size,
                        teacher=dict(model=teacher.model_name, url=teacher.api_url, configs=teacher.configs,
                                     max_workers=teacher.max_workers),
                        code_sha256={p.name: sha256_file(p) for p in Path(__file__).parent.glob('*.py')})
    identity_file = output / 'run_identity.json'
    if identity_file.exists() and json.loads(identity_file.read_text()) != run_identity:
        raise ValueError('Run inputs or code changed; choose a new output directory')
    write_json(identity_file, run_identity)
    generator = PromptedGenerator(teacher, system_prompt=SYSTEM)
    checker = SQLExecutionEquivalenceFilter(extension=manifest['config'].get('spatialite_extension'),
        timeout=manifest['config'].get('sql_timeout', 10), max_rows=manifest['config'].get('max_result_rows', 50000))
    # One atomic file per batch makes generation + validation resumable without duplicate exports.
    completed = {}
    for file in sorted((output / 'batches').glob('*.json')):
        data = json.loads(file.read_text())
        completed.update({row['id']: row for row in data['rows']})
    export(rows, completed, output, teacher.max_workers)
    for start in range(0, len(rows), batch_size):
        batch = [r for r in rows[start:start + batch_size] if r['id'] not in completed]
        if not batch:
            continue
        directory = output / 'batches' / f'{start:06d}'
        cache = directory / 'generated.jsonl'
        if cache.exists():
            generated = list(records(cache))
            if [r['id'] for r in generated] != [r['id'] for r in batch]:
                raise ValueError('Generated cache does not match this batch')
            storage = memory_storage(generated)
        else:
            storage = memory_storage(batch)
            generator.run(storage=storage, input_key='prompt', output_key='answer')
            generated = storage.read('dataframe').to_dict('records')
        if any('answer' not in row for row in generated):
            raise RuntimeError('Native PromptedGenerator failed to write answers')
        write_jsonl(directory / 'generated.jsonl', generated)
        SQLAnswerExtractionOperator().run(storage=storage)
        extracted = storage.read('dataframe').to_dict('records')
        write_jsonl(directory / 'extracted.jsonl', extracted)
        checker.run(storage=storage)
        kept = {r['id'] for r in storage.read('dataframe').to_dict('records')}
        outcomes = [dict(id=row['id'], source=row['source'], answer=row['answer'],
                         generated_sql=row['generated_sql'], accepted=row['id'] in kept, verdict=verdict)
                    for row, verdict in zip(extracted, checker.verdicts)]
        write_json(output / 'batches' / f'{start:06d}.json', dict(rows=outcomes))
        completed.update({r['id']: r for r in outcomes})
        export(rows, completed, output, teacher.max_workers)
        print(f'Completed {len(completed)}/{len(rows)}; kept {sum(r["accepted"] for r in completed.values())}', flush=True)
    export(rows, completed, output, teacher.max_workers)


def export(rows, completed, output, concurrency):
    with (output / 'export.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        _export(rows, completed, output, concurrency)


def _export(rows, completed, output, concurrency):
    accepted, rejected, audit = [], [], []
    for row in rows:
        result = completed.get(row['id'])
        if result is None:
            continue
        audit.append(dict(result, reference_sql=row['reference_sql'], database_path=row['database_path'],
                          source_id=row['source_id'], metadata=row['metadata']))
        if result['accepted']:
            accepted.append(dict(id=row['id'], source=row['source'], question=row['question'],
                                 evidence=row['evidence'], schema=row['schema'], answer=result['answer']))
        else:
            rejected.append(result)
    write_jsonl(output / 'final.jsonl', accepted)
    write_jsonl(output / 'rejected.jsonl', rejected)
    write_jsonl(output / 'execution_audit.jsonl', audit)
    write_json(output / 'progress.json', dict(total=len(rows), completed=len(completed), kept=len(accepted),
        rejected=len(rejected), kept_by_source=counts(accepted), context_tokens=CONTEXT, thinking=True,
        concurrency=concurrency, status='complete' if len(completed) == len(rows) else 'running'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    prep = commands.add_parser('prepare')
    prep.add_argument('--config', required=True)
    prep.add_argument('--output', default=os.getenv('DATAFLOW_CACHE_DIR', 'outputs/text2sql_three_sources/prepared'))
    prep.add_argument('--target', type=int)
    generation = commands.add_parser('run')
    generation.add_argument('--prepared', required=True)
    generation.add_argument('--output', required=True)
    generation.add_argument('--smoke-per-source', type=int, default=0)
    generation.add_argument('--batch-size', type=int, default=64)
    args = parser.parse_args()
    if args.command == 'prepare':
        prepare(args.config, args.output, args.target)
    else:
        if args.batch_size < 1 or args.batch_size > 64:
            parser.error('batch-size must be between 1 and 64')
        run(args.prepared, args.output, smoke_per_source=args.smoke_per_source, batch_size=args.batch_size)


if __name__ == '__main__':
    main()
