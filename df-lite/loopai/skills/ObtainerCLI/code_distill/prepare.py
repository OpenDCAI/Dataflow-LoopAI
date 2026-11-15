from __future__ import annotations

import collections
import json
import random
import re
from pathlib import Path

import pandas as pd
from dataflow.operators.core_text import GeneralFilter
from dataflow.operators.general_text import ContentNullFilter, HashDeduplicateFilter
from dataflow.utils.storage import DummyStorage

from .common import digest, file_hash, normalized_question, prompt_for, read_jsonl, write_json, write_jsonl
from .serving import CONTEXT, SYSTEM, prompt_tokens

SOURCES = ('taco', 'codecontests', 'apps', 'kodcode', 'mbpp', 'codeforces')


class FrameStorage(DummyStorage):
    def get_keys_from_dataframe(self):
        return list(self.read('dataframe').columns)


def platform_keys(row):
    text = ' '.join(str(row.get(k, '')) for k in ('url','source_problem_id'))
    keys = set()
    meta = row.get('metadata') or {}
    if row.get('source') == 'codeforces' or row.get('benchmark') == 'codeforces':
        for value in [row.get('source_problem_id',''), *(meta.get('aliases') or []), *(row.get('aliases') or [])]:
            if re.fullmatch(r'\d+/[A-Za-z]\d*', str(value)):
                keys.add('codeforces:' + str(value).casefold())
    for match in re.finditer(r'codeforces\.com/(?:problemset/problem|contest)/(\d+)/(?:problem/)?([A-Za-z]\d*)', text):
        keys.add('codeforces:' + match[1] + '/' + match[2].lower())
    for match in re.finditer(r'atcoder\.jp/contests/[^/\s]+/tasks/([\w-]+)', text):
        keys.add('atcoder:' + match[1].casefold())
    for match in re.finditer(r'leetcode\.com/problems/([\w-]+)', text):
        keys.add('leetcode:' + match[1].casefold())
    platform = str(row.get('platform',meta.get('platform',''))).casefold()
    pid = row.get('source_problem_id','')
    if platform in ('atcoder','codeforces','leetcode') and pid:
        keys.add(platform + ':' + str(pid).casefold())
    return keys


def shingles(text):
    words = normalized_question(text).split()
    return {' '.join(words[i:i+4]) for i in range(len(words)-3)}


class NearDuplicateIndex:
    """Exact shingle overlap, indexed to avoid a full all-pairs comparison."""
    def __init__(self):
        self.values, self.inverted = [], collections.defaultdict(list)

    def match(self, text, threshold=0.82, containment=False):
        grams = shingles(text)
        if not grams:
            return None
        hits = [gram for gram in grams if self.inverted.get(gram)]
        hits.sort(key=lambda gram:(len(self.inverted[gram]),gram))
        # Evaluation exclusions use every matching shingle: rare-prefix sampling
        # can miss an entire embedded benchmark question in a longer wrapper.
        # The training-pool near-dedup index is an approximate acceleration;
        # exact normalized questions and platform aliases are always exhaustive.
        probes = hits if containment else hits[:48]
        overlaps = collections.Counter(i for gram in probes for i in self.inverted[gram])
        for index,_ in overlaps.most_common():
            other, label = self.values[index]
            shared = len(grams & other)
            denominator = min(len(grams),len(other)) if containment else len(grams) + len(other) - shared
            if shared / max(denominator,1) >= threshold and (not containment or min(len(grams),len(other)) >= 8):
                return label
        return None

    def add(self, text, label):
        grams = shingles(text)
        index = len(self.values)
        self.values.append((grams,label))
        for gram in grams:
            self.inverted[gram].append(index)


def validate_structure(row):
    if row.get('split') != 'train' or row.get('source') not in SOURCES:
        return 'not_authorized_train_source'
    question = row.get('question')
    if not isinstance(question,str) or len(question.strip()) < 12 or len(question) > 70000:
        return 'invalid_question'
    if '\ufffd' in question or re.search(r'<image>|!\[[^\]]*\]\(https?://', question, re.I):
        return 'missing_image_or_corrupt_question'
    if not row.get('reference_solutions') or not all(isinstance(v,str) for v in row['reference_solutions']):
        return 'missing_reference_code'
    tests = row.get('tests',{})
    if not isinstance(tests,dict) or tests.get('checker'):
        return 'unsupported_checker_or_test_format'
    kind = row.get('test_type')
    if kind not in ('stdio','function','pytest'):
        return 'unsupported_test_type'
    if 'inputs' in tests:
        inputs, outputs = tests.get('inputs',[]), tests.get('outputs',[])
        if not inputs or len(inputs) != len(outputs):
            return 'empty_or_unpaired_tests'
        if kind == 'stdio' and not all(isinstance(v,str) for v in inputs+outputs):
            return 'nonstring_stdio_tests'
        seen, unique = {}, []
        for inp, out in zip(inputs,outputs):
            try:
                key, value = digest(inp), digest(out)
            except (TypeError,ValueError):
                return 'nonfinite_or_invalid_json_test_values'
            if key in seen and seen[key] != value:
                return 'conflicting_test_outputs'
            if key not in seen:
                seen[key] = value
                unique.append((inp,out))
        tests['inputs'],tests['outputs'] = [v[0] for v in unique], [v[1] for v in unique]
        if len(unique) < 3:
            return 'fewer_than_three_distinct_tests'
        if kind == 'function' and not tests.get('fn_name'):
            return 'missing_function_entrypoint'
    elif not isinstance(tests.get('code'),str) or not tests['code'].strip():
        return 'missing_executable_tests'
    return ''


def prepare(acquisition, output, *, seed=42, allow_partial=False):
    acquisition, output = Path(acquisition).resolve(), Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    raw, inputs = [], {}
    for source in SOURCES:
        path = acquisition / source / 'candidates.jsonl'
        if not path.exists():
            if allow_partial:
                continue
            raise ValueError('Source download not ready: ' + source)
        data = list(read_jsonl(path))
        if len(data) > 10000:
            raise ValueError('Source exceeds authorized 10K cap: ' + source)
        if any(row.get('source') != source for row in data):
            raise ValueError('Source provenance mismatch: ' + source)
        inputs[source] = dict(path=str(path),sha256=file_hash(path),rows=len(data),
            manifest_sha256=file_hash(path.with_name('manifest.json')))
        raw.extend(data)
    if not raw:
        raise ValueError('No input candidates')
    blacklist = acquisition / 'benchmark_exclusions' / 'exclusions.jsonl'
    if not blacklist.exists() and not allow_partial:
        raise ValueError('Benchmark exclusions are required for full generation')
    benchmark_rows = list(read_jsonl(blacklist)) if blacklist.exists() else []
    if not allow_partial:
        exclusion_manifest=json.loads(blacklist.with_name('manifest.json').read_text())
        if exclusion_manifest.get('status')!='complete' or exclusion_manifest.get('exclusions_sha256')!=file_hash(blacklist):
            raise ValueError('Benchmark exclusion corpus is not committed or changed')
        coverage=collections.Counter(row['benchmark'] for row in benchmark_rows)
        if coverage.get('humaneval',0)!=164 or coverage.get('mbpp',0)!=500 or not coverage.get('livecodebench',0):
            raise ValueError('Required benchmark exclusion coverage is incomplete')
    benchmark_index, benchmark_keys, benchmark_exact = NearDuplicateIndex(), set(), {}
    for row in benchmark_rows:
        benchmark_index.add(row['question'],row.get('benchmark','benchmark'))
        benchmark_keys.update(platform_keys(row))
        benchmark_exact[normalized_question(row['question'])] = row.get('benchmark','benchmark')
    storage = FrameStorage()
    structure_reasons=[]
    for row in raw:
        row['tests']=dict(row.get('tests',{})) if isinstance(row.get('tests'),dict) else row.get('tests')
        structure_reasons.append(validate_structure(row))
    frame = pd.DataFrame(raw)
    frame['dedup_key'] = frame['question'].map(lambda q:normalized_question(q) if isinstance(q,str) else '')
    frame['row_index'] = list(range(len(frame)))
    frame['structure_reason']=structure_reasons
    frame['test_strength']=[len(row['tests'].get('inputs',[])) if isinstance(row.get('tests'),dict) else 0 for row in raw]
    frame['native_test_priority']=[int(row['source']!='kodcode') for row in raw]
    # Filter before deduplication: an unusable duplicate must not discard a copy
    # with complete tests. Prefer native tests, then the stronger case set.
    frame=frame.sort_values(['native_test_priority','test_strength','row_index'],ascending=[False,False,True])
    storage.write(frame)
    rejected, stages = [], []

    def apply(name, operator, **kwargs):
        before = storage.read('dataframe').to_dict('records')
        operator.run(storage=storage, **kwargs)
        after = storage.read('dataframe').to_dict('records')
        indices = {row['row_index'] for row in after}
        rejected.extend(dict(id=row['id'],source=row['source'],reason=row.get('structure_reason') or name)
            for row in before if row['row_index'] not in indices)
        stages.append(dict(stage=name,rows=len(after)))

    apply('ContentNullFilter',ContentNullFilter(),input_key='question')
    apply('GeneralFilter',GeneralFilter([lambda df:df['question'].map(lambda q:isinstance(q,str) and len(q.strip())>=12)]))
    apply('GeneralFilter:usable_structure',GeneralFilter([lambda df:df['structure_reason']=='']))
    apply('HashDeduplicateFilter',HashDeduplicateFilter(hash_func='sha256'),input_key='dedup_key')
    seen_keys, seen_index, pool = set(), NearDuplicateIndex(), []
    for i,row in enumerate(storage.read('dataframe').to_dict('records')):
        # Restore JSON-native values; pandas missing values must not enter the provenance.
        row = raw[row['row_index']].copy()
        row['tests'] = dict(row.get('tests',{}))
        reason = validate_structure(row)
        key = normalized_question(row['question'])
        keys = platform_keys(row)
        if not reason and (keys & benchmark_keys or key in benchmark_exact):
            reason = 'benchmark_id_or_exact_question'
        if not reason and benchmark_index.match(row['question'],0.86,containment=True) is not None:
            reason = 'benchmark_near_duplicate'
        if not reason and (keys & seen_keys or seen_index.match(row['question']) is not None):
            reason = 'cross_source_near_duplicate_or_problem_id'
        if not reason:
            row['prompt'] = prompt_for(row)
            tokens = prompt_tokens([dict(role='system',content=SYSTEM),dict(role='user',content=row['prompt'])])
            if tokens+4096+32 > CONTEXT:
                reason = 'insufficient_reasoning_context'
            else:
                row['prompt_tokens'] = tokens
        if reason:
            rejected.append(dict(id=row['id'],source=row['source'],reason=reason))
        else:
            row['candidate_sha256'] = digest(row)
            pool.append(row)
            seen_keys.update(keys)
            seen_index.add(row['question'],row['id'])
        if (i+1)%1000 == 0:
            print('PREPARE',i+1,'kept',len(pool),'rejected',len(rejected),flush=True)
    groups = collections.defaultdict(list)
    for row in pool:
        groups[row['source']].append(row)
    rng = random.Random(seed)
    for source in sorted(groups):
        rng.shuffle(groups[source])
    queue = [groups[source][i] for i in range(max(map(len,groups.values()),default=0))
        for source in sorted(groups) if i < len(groups[source])]
    write_jsonl(output/'candidates.jsonl',queue)
    write_jsonl(output/'rejected.jsonl',rejected)
    report = dict(status='complete',inputs=inputs,raw_rows=len(raw),candidate_rows=len(queue),
        by_source={source:len(rows) for source,rows in groups.items()},seed=seed,stages=stages,
        exclusions_rows=len(benchmark_rows),exclusions_sha256=file_hash(blacklist) if blacklist.exists() else None,
        benchmark_coverage=dict(collections.Counter(r['benchmark'] for r in benchmark_rows)),
        benchmark_policy='All fetched evaluation tasks excluded by platform IDs, normalized exact text, and 4-word shingle containment >=0.86; near variants below this threshold remain possible.',
        rejection_reasons=dict(collections.Counter(row['reason'] for row in rejected)),
        candidates_sha256=file_hash(output/'candidates.jsonl'),partial=allow_partial)
    write_json(output/'manifest.json',report)
    return report
