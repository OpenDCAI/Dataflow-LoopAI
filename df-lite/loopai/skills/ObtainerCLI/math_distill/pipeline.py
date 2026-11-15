"""Native DataFlow math screening -> CoT rollout -> strict rejection sampling."""
from __future__ import annotations

import argparse
import collections
import fcntl
import json
import os
import time
from pathlib import Path

from dataflow.operators.reasoning import ReasoningAnswerGenerator

from .common import read_jsonl, sha256_file, write_json, write_jsonl
from .operators import (ExactStringFileStorage, MathAnswerRejectionFilter,
                        OriginalQuestionPrompt, StrictReasoningQuestionFilter)
from .prepare import prepare
from .serving import ANSWER_CONTEXT, QUALITY_CONTEXT, MathServing, QUALITY_SYSTEM


def counts(rows):
    return dict(collections.Counter(row['source'] for row in rows))


class MathDistillationPipeline:
    """The same pipeline handles trial, full-run chunks and environment inputs."""
    def __init__(self, input_path, directory, teacher, quality, student_filter=None):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.input_path = Path(input_path)
        self.storage = ExactStringFileStorage(first_entry_file_name=str(input_path),
            cache_path=os.environ.get('DATAFLOW_CACHE_DIR', str(self.directory / 'cache')),
            file_name_prefix=os.environ.get('DATAFLOW_PREFIX', 'math'), cache_type='jsonl')
        self.teacher, self.quality = teacher, quality
        self.question_filter = StrictReasoningQuestionFilter(llm_serving=quality,
            system_prompt=QUALITY_SYSTEM, prompt_template=OriginalQuestionPrompt())
        self.answer_generator = ReasoningAnswerGenerator(llm_serving=teacher,
            prompt_template=OriginalQuestionPrompt())
        self.answer_filter = MathAnswerRejectionFilter()
        self.student_filter = student_filter

    def written_rows(self):
        return list(read_jsonl(self.storage._get_cache_file_path(self.storage.operator_step + 1)))

    def forward(self):
        rows = list(read_jsonl(self.input_path))
        write_json(self.directory / 'phase.json', dict(phase='question_quality', input_rows=len(rows), time=time.time()))
        self.question_filter.run(storage=self.storage.step(), input_key='quality_payload')
        quality_verdicts = [dict(id=row['id'], source=row['source'], **verdict,
            request_sha256=self.quality.evidence(row['quality_payload']).get('request_sha256'))
            for row, verdict in zip(rows, self.question_filter.verdicts)]
        if len(quality_verdicts) != len(rows):
            raise ValueError('Missing semantic question verdicts')
        write_jsonl(self.directory / 'question_quality.jsonl', quality_verdicts)
        eligible = self.written_rows()
        generated, accepted, student_rejected = [], [], []
        if eligible:
            write_json(self.directory / 'phase.json', dict(phase='native_cot_rollout', eligible_rows=len(eligible), time=time.time()))
            self.answer_generator.run(storage=self.storage.step(), input_key='question', output_key='answer')
            generated = self.written_rows()
            # Persist the exact generation responses and full provenance before
            # mathematical validation; restart reuses individual API responses.
            write_jsonl(self.directory / 'generated.jsonl', generated)
            write_json(self.directory / 'phase.json', dict(phase='rejection_sampling', generated_rows=len(generated), time=time.time()))
            self.answer_filter.run(storage=self.storage.step())
            accepted = self.written_rows()
            if accepted and self.student_filter is not None:
                write_json(self.directory / 'phase.json', dict(phase='student_rollout8', teacher_accepted=len(accepted), time=time.time()))
                self.student_filter.run(storage=self.storage.step())
                accepted = self.written_rows()
                write_jsonl(self.directory / 'student_validation.jsonl', self.student_filter.verdicts)
                student_rejected = [dict(row, accepted=False, reason='student_all8_correct')
                    for row in self.student_filter.verdicts if not row['keep']]
        verdicts = []
        for row, verdict in zip(generated, self.answer_filter.verdicts):
            evidence = self.teacher.evidence(row['question'])
            verdicts.append(dict(verdict, request_sha256=evidence.get('request_sha256'),
                finish_reason=evidence.get('finish_reason'), usage=evidence.get('usage', {}),
                prompt_tokens=evidence.get('prompt_tokens'), max_tokens=evidence.get('max_tokens'),
                transport_error=evidence.get('error', '')))
        if len(verdicts) != len(generated):
            raise ValueError('Missing answer validation verdicts')
        write_jsonl(self.directory / 'answer_validation.jsonl', verdicts)
        write_jsonl(self.directory / 'accepted.audit.jsonl', accepted)
        write_jsonl(self.directory / 'final.jsonl',
            ({key: row[key] for key in ('question', 'gold answer', 'answer')} for row in accepted))
        rejected = [dict(row, reason='question_quality:' + row['reason']) for row in quality_verdicts if not row['accepted']]
        rejected.extend(verdict for verdict in verdicts if not verdict['accepted'])
        rejected.extend(student_rejected)
        write_jsonl(self.directory / 'rejected.jsonl', rejected)
        report = dict(input_rows=len(rows), semantic_eligible=len(eligible), generated=len(generated),
            accepted=len(accepted), rejected=len(rejected), accepted_by_source=counts(accepted),
            rejection_reasons=dict(collections.Counter(row['reason'] for row in rejected)),
            input_sha256=sha256_file(self.input_path),
            final_sha256=sha256_file(self.directory / 'final.jsonl'),
            audit_sha256=sha256_file(self.directory / 'accepted.audit.jsonl'), status='complete')
        if len(accepted) + len(rejected) != len(rows):
            raise ValueError('Unaccounted rows in chunk')
        # The commit marker is written last. Intermediates alone never count as
        # a completed chunk after interruption.
        write_json(self.directory / 'complete.json', report)
        write_json(self.directory / 'phase.json', dict(phase='complete', time=time.time()))
        return report


def export(output, committed, target, total_candidates, status, current_chunk=None):
    accepted = []
    for chunk in committed:
        path = output / 'chunks' / f'{chunk:05d}'
        report = json.loads((path / 'complete.json').read_text())
        if sha256_file(path / 'final.jsonl') != report['final_sha256'] or sha256_file(path / 'accepted.audit.jsonl') != report['audit_sha256']:
            raise ValueError('Committed chunk output changed')
        accepted.extend(read_jsonl(path / 'accepted.audit.jsonl'))
    chosen, overflow = accepted[:target], accepted[target:]
    write_jsonl(output / 'final.jsonl', ({key: row[key] for key in ('question', 'gold answer', 'answer')} for row in chosen))
    write_jsonl(output / 'final.provenance.jsonl', (dict(row_index=i, id=row['id'], source=row['source'],
        source_row_index=row['source_row_index'], unified_row_index=row['unified_row_index'],
        generated_final_answer=row['generated_final_answer']) for i,row in enumerate(chosen)))
    write_jsonl(output / 'accepted_over_target.audit.jsonl', overflow)
    reports = [json.loads((output / 'chunks' / f'{chunk:05d}' / 'complete.json').read_text()) for chunk in committed]
    progress = dict(status=status, target=target, accepted=len(chosen), accepted_before_cap=len(accepted),
        candidates_processed=sum(report['input_rows'] for report in reports), candidate_pool=total_candidates,
        semantic_eligible=sum(report['semantic_eligible'] for report in reports),
        generated=sum(report['generated'] for report in reports), rejected=sum(report['rejected'] for report in reports),
        completed_chunks=len(committed), current_chunk=current_chunk,
        accepted_by_source=counts(chosen), answer_context_tokens=ANSWER_CONTEXT, quality_context_tokens=QUALITY_CONTEXT,
        concurrency=64, thinking=True, chunk_reports=reports, pid=os.getpid(), updated_at=time.time())
    if status == 'complete':
        progress['final_sha256'] = sha256_file(output / 'final.jsonl')
    write_json(output / 'progress.json', progress)
    return progress


def run(prepared, output, *, target=6000, batch_size=300, max_candidates=None, student_services=None):
    prepared, output = Path(prepared).resolve(), Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    with (output / '.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        rows = list(read_jsonl(os.environ.get('DATAFLOW_INPUT', str(prepared / 'candidates.jsonl'))))
        if max_candidates is not None:
            rows = rows[:max_candidates]
        if target <= 0 or batch_size <= 0 or not rows:
            raise ValueError('Nonpositive target/batch size or empty candidates')
        teacher = MathServing(output / 'requests', mode='answer', max_workers=64)
        quality = MathServing(output / 'requests', mode='quality', max_workers=64)
        student_filter = None
        if student_services:
            from .student_filter import StudentRolloutClient, MathStudentDifficultyFilter
            student_filter = MathStudentDifficultyFilter(StudentRolloutClient(student_services, output / 'student_rollouts'))
        identity = dict(prepared_manifest_sha256=sha256_file(prepared / 'manifest.json'),
            candidates_sha256=sha256_file(prepared / 'candidates.jsonl'), target=target,
            batch_size=batch_size, max_candidates=max_candidates, model=teacher.model_name, api_url=teacher.api_url,
            code_sha256={path.name:sha256_file(path) for path in Path(__file__).parent.glob('*.py')})
        if student_filter is not None:
            identity['student_filter'] = student_filter.client.identity
        identity_path = output / 'run_identity.json'
        if identity_path.exists() and json.loads(identity_path.read_text()) != identity:
            raise ValueError('Run code/config/input changed; use a new output directory')
        write_json(identity_path, identity)
        committed = []
        for start in range(0, len(rows), batch_size):
            chunk = start // batch_size
            directory = output / 'chunks' / f'{chunk:05d}'
            directory.mkdir(parents=True, exist_ok=True)
            batch = rows[start:start+batch_size]
            input_path = directory / 'input.jsonl'
            if (directory / 'complete.json').exists():
                report = json.loads((directory / 'complete.json').read_text())
                if sha256_file(input_path) != report['input_sha256'] or list(read_jsonl(input_path)) != batch:
                    raise ValueError('Committed chunk input mismatch')
            else:
                write_jsonl(input_path, batch)
                export(output, committed, target, len(rows), 'running', current_chunk=chunk)
                report = MathDistillationPipeline(input_path, directory, teacher, quality, student_filter=student_filter).forward()
            committed.append(chunk)
            progress = export(output, committed, target, len(rows), 'running')
            print('CHUNK_COMPLETE', chunk, json.dumps({key:progress[key] for key in
                ('accepted','target','candidates_processed','generated','rejected','accepted_by_source')}), flush=True)
            if progress['accepted'] >= target:
                result = export(output, committed, target, len(rows), 'complete')
                print('MATH_DISTILL_COMPLETE', json.dumps(result, ensure_ascii=False), flush=True)
                return result
        return export(output, committed, target, len(rows), 'exhausted')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    prep = commands.add_parser('prepare')
    prep.add_argument('--root', required=True)
    prep.add_argument('--output', required=True)
    execute = commands.add_parser('run')
    execute.add_argument('--prepared', required=True)
    execute.add_argument('--output', required=True)
    execute.add_argument('--target', type=int, default=6000)
    execute.add_argument('--batch-size', type=int, default=300)
    execute.add_argument('--max-candidates', type=int)
    execute.add_argument('--student-services', help='Optional four-replica service manifest: remove questions solved8/8 after teacher verification')
    args = vars(parser.parse_args())
    command = args.pop('command')
    if command == 'prepare':
        prepare(**args)
    else:
        result = run(**args)
        if result['status'] != 'complete':
            raise SystemExit(2)
        from .audit import audit
        manifest = json.loads((Path(args['prepared'])/'manifest.json').read_text())
        try:
            audit(Path(manifest['input']).parent, args['output'], target=args['target'],
                  require_all_sources=args['max_candidates'] is None)
        except Exception as exc:
            write_json(Path(args['output'])/'audit_failure.json',dict(error=str(exc),time=time.time()))
            raise


if __name__ == '__main__':
    main()
