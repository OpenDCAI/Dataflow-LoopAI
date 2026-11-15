"""Independently revalidate final content, original labels, API evidence and checkpoints."""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import re
from pathlib import Path

import pyarrow.parquet as pq

from .common import boxed_answers, final_answer, math_equal, quality_payload, question_key, read_jsonl, sha256_file, write_json
from .serving import ANSWER_CONTEXT, ANSWER_SYSTEM, QUALITY_CONTEXT, QUALITY_SYSTEM, serialize_native


def require(condition, message):
    if not condition:
        raise ValueError(message)


def audit_sources(root, provenance, final):
    sources = collections.defaultdict(list)
    for meta, row in zip(provenance, final):
        sources[meta['source']].append((meta, row))
    source_report = {}
    for name, items in sources.items():
        folder = root / name
        manifest = json.loads((folder / 'manifest.json').read_text())
        normalized = list(read_jsonl(folder / 'normalized.jsonl'))
        require(sha256_file(folder / 'normalized.jsonl') == manifest['sha256'], f'{name}: changed normalized source')
        audit_file = 'extraction_audit.jsonl' if name in ('math_train','gsm8k') else 'selection_audit.jsonl'
        index = list(read_jsonl(folder / audit_file))
        grouped = collections.defaultdict(list)
        for meta, row in items:
            position = meta['source_row_index']
            require(normalized[position] == {key:row[key] for key in ('question','gold answer')}, 'Changed normalized question/reference')
            source_meta = index[position]
            grouped[source_meta.get('source_file','')].append((source_meta, row))
        if name == 'conic10k':
            original = json.loads((folder / 'train.original.json').read_text())
            if isinstance(original, dict):
                original = original['data']
            for meta,row in grouped['']:
                raw = original[meta['source_row_index']]
                require(raw['process'].strip() and row['question']==raw['text'] and row['gold answer']==raw['answer_expressions'], 'Conic source mismatch')
        elif name == 'gsm8k':
            original = list(read_jsonl(folder / 'train.original.jsonl'))
            for meta,row in grouped['']:
                raw = original[meta['source_row_index']]
                require(row['question']==raw['question'] and row['gold answer']==raw['answer'].rsplit('####',1)[1].strip(), 'GSM source mismatch')
        else:
            repairs = {}
            if name == 'math_train':
                repairs = {(r['source_file'],r['source_row_index']):r['repaired_answer'] for r in read_jsonl(folder/'source_label_repairs.jsonl')}
            for file, chosen in grouped.items():
                if name == 'math_train':
                    columns = ['problem','solution']
                elif name == 'openthoughts_114k_math':
                    columns = ['problem','solution','correct']
                elif name == 'numinamath_1_5':
                    columns = ['problem','answer','problem_is_valid','solution_is_valid']
                else:
                    columns = ['question','final_answer']
                parquet = pq.ParquetFile(folder/'raw'/file)
                wanted = {meta['source_row_index']:row for meta,row in chosen}
                offset = 0
                for batch in parquet.iter_batches(batch_size=512, columns=columns):
                    for raw in batch.to_pylist():
                        position = offset
                        offset += 1
                        if position not in wanted:
                            continue
                        row = wanted[position]
                        require(row['question']==raw['question' if name=='deepmath_103k' else 'problem'], 'Original question was changed')
                        if name == 'math_train':
                            boxes = boxed_answers(raw['solution'])
                            if boxes and boxes[-1]:
                                answer = boxes[-1]
                            elif (file,position) in repairs:
                                answer = repairs[(file,position)]
                            else:
                                answer = re.findall(r'\\(?:boxed|fbox)\s+([^\s$]+)', raw['solution'])[-1]
                        elif name == 'openthoughts_114k_math':
                            require(raw['correct'] is True, 'OpenThoughts publisher correctness not true')
                            answer = boxed_answers(raw['solution'])[-1]
                        elif name == 'numinamath_1_5':
                            require(raw['problem_is_valid']=='Yes' and raw['solution_is_valid']=='Yes', 'Numina validity flags failed')
                            answer = raw['answer']
                        else:
                            answer = raw['final_answer']
                        require(row['gold answer']==answer, 'Reference does not match original publisher answer')
                require(offset==parquet.metadata.num_rows, 'Incomplete original shard read')
        source_report[name] = dict(final_rows_checked=len(items), normalized_rows=len(normalized),
            normalized_sha256=manifest['sha256'], original_question_and_reference_verified=True)
    return source_report


def audit(root, output, *, target=6000, require_all_sources=True):
    root, output = Path(root).resolve(), Path(output).resolve()
    progress = json.loads((output/'progress.json').read_text())
    identity = json.loads((output/'run_identity.json').read_text())
    final = list(read_jsonl(output/'final.jsonl'))
    provenance = list(read_jsonl(output/'final.provenance.jsonl'))
    require(progress['status']=='complete' and progress['target']==target, 'Run not complete at requested target')
    require(len(final)==len(provenance)==target, 'Final quota or provenance count mismatch')
    require(sha256_file(output/'final.jsonl')==progress['final_sha256'], 'Final hash changed')
    for name,digest in identity['code_sha256'].items():
        require(sha256_file(Path(__file__).parent/name)==digest, 'Run code changed: '+name)
    unified = list(read_jsonl(root/'math_candidates.jsonl'))
    source_manifest = json.loads((root/'manifest.json').read_text())
    require(sha256_file(root/'math_candidates.jsonl')==source_manifest['sha256'], 'Unified source changed')
    expected = {'conic10k':5334,'math_train':7500,'numinamath_1_5':10000,'deepmath_103k':10000,
                'gsm8k':7473,'openthoughts_114k_math':10000}
    require({r['source']:r['rows'] for r in source_manifest['sources']}==expected, 'Acquisition source quota mismatch')
    requests = {}
    for mode in ['answer','quality']:
        for record in read_jsonl(output/'requests'/f'{mode}_requests.jsonl'):
            if record.get('terminal'):
                requests[record['request_sha256']] = record
    validation, quality = {}, {}
    student_scores = None
    if 'student_filter' in identity:
        student_scores = {}
        for record in read_jsonl(output/'student_rollouts/scored_results.jsonl'):
            key = (record['id'], record['sample'])
            require(key not in student_scores, 'Duplicate student trial score')
            student_scores[key] = record
    for directory in sorted((output/'chunks').iterdir()):
        if not (directory/'complete.json').exists():
            continue
        report = json.loads((directory/'complete.json').read_text())
        require(sha256_file(directory/'final.jsonl')==report['final_sha256'], 'Changed chunk final')
        require(sha256_file(directory/'accepted.audit.jsonl')==report['audit_sha256'], 'Changed chunk accepted audit')
        validation.update({row['id']:row for row in read_jsonl(directory/'answer_validation.jsonl')})
        quality.update({row['id']:row for row in read_jsonl(directory/'question_quality.jsonl')})
    seen = set()
    for i,(row,meta) in enumerate(zip(final,provenance)):
        require(set(row)=={'question','gold answer','answer'}, 'Wrong final fields')
        require(all(isinstance(value,str) and value.strip() for value in row.values()), 'Empty/nontext final content')
        require(meta['row_index']==i, 'Provenance row ordering mismatch')
        key = question_key(row['question'])
        require(key not in seen, 'Duplicate final question')
        seen.add(key)
        if student_scores is not None:
            from .student_filter import aggregate_trials
            trials = [student_scores[(meta['id'], sample)] for sample in range(8)]
            require(aggregate_trials(trials)['keep'], 'Student solved retained question8/8')
        original = unified[meta['unified_row_index']]
        require(original=={key:row[key] for key in ('question','gold answer')}, 'Original question/reference changed')
        candidate = final_answer(row['answer'])
        require(candidate==meta['generated_final_answer'] and math_equal(row['gold answer'],candidate,meta['source']), 'Final mathematical answer failed independent revalidation')
        verdict = validation[meta['id']]
        require(verdict['accepted'] and verdict['finish_reason']=='stop', 'Answer verdict failed')
        response = requests[verdict['request_sha256']]
        require(response['ok'] and response['finish_reason']=='stop' and response['thinking'], 'Missing complete native response')
        require(serialize_native(response['message'],'stop')==row['answer'], 'Native reasoning or final response was edited')
        require(response['messages']==[dict(role='system',content=ANSWER_SYSTEM),dict(role='user',content=row['question'])], 'Gold/review text leaked into answer generation')
        require(response['prompt_tokens']+response['max_tokens']+32==ANSWER_CONTEXT, 'Answer request not bounded at 16K')
        require(0<response['usage']['total_tokens']<=ANSWER_CONTEXT, 'Missing/excess actual answer token usage')
        q = quality[meta['id']]
        require(q['accepted'], 'Question semantic gate failed')
        qr = requests[q['request_sha256']]
        require(qr['ok'] and qr['finish_reason']=='stop' and 0<qr['usage']['total_tokens']<=QUALITY_CONTEXT, 'Question judgment incomplete or over budget')
        require(qr['messages'][0]==dict(role='system',content=QUALITY_SYSTEM), 'Quality instruction mismatch')
        require(json.loads(qr['messages'][1]['content'])==json.loads(quality_payload(dict(row,source=meta['source']))), 'Quality question/reference mismatch')
        if (i+1)%500==0:
            print('audit validated',i+1,'/',target,flush=True)
    if require_all_sources:
        require(set(expected)=={row['source'] for row in provenance}, 'A requested source is absent from final training data')
    originals = audit_sources(root,provenance,final)
    report = dict(status='passed', target=target, rows_validated=len(final),
        final_sha256=sha256_file(output/'final.jsonl'), by_source=dict(collections.Counter(row['source'] for row in provenance)),
        original_sources=originals, native_reasoning_preserved=True, original_question_preserved=True,
        gold_hidden_from_rollout=True, all_actual_finish_reasons_stop=True, actual_token_budgets_checked=True,
        independent_math_verify_all_passed=True, semantic_quality_gate_checked=True,
        limitation='Math equivalence validates the final result against publisher references, not every reasoning step or absolute correctness of source labels.')
    write_json(output/'validation_report.json',report)
    if student_scores is not None:
        report['student_8rollout_gate_checked'] = True
        write_json(output/'validation_report.json',report)
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',required=True)
    parser.add_argument('--output',required=True)
    parser.add_argument('--target',type=int,default=6000)
    parser.add_argument('--allow-missing-sources',action='store_true')
    args=parser.parse_args()
    audit(args.root,args.output,target=args.target,require_all_sources=not args.allow_missing_sources)
