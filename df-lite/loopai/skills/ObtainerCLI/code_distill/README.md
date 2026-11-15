# Executable-test code distillation

The acquisition interface is a pinned-revision UTF-8 JSONL per source, capped at
10,000 selected train questions. The configured sources are TACO, CodeContests,
APPS, KodCode, MBPP full/train, and Open-R1 Codeforces verifiable/train joined to
accepted Python 3 submissions. Sources with fewer eligible questions stay smaller.

The pipeline preserves the original question, starter interface, source references,
and executable tests. APPS/TACO standard-input line lists may be joined exactly as
their official harness specifies; acquisition retains the original representation.
KodCode questions, implementations, and tests are synthetic and remain labeled in
source metadata. They are not independent human gold labels.

1. Native DataFlow ContentNullFilter, GeneralFilter, and HashDeduplicateFilter
   remove missing and duplicate question text. Task-specific rules require usable
   tests and references, at least three distinct input-output cases, and enough
   context for reasoning. Exact source-platform aliases and normalized question
   text are deduplicated across sources; the additional training-pool near-text
   index is approximate. Evaluation exclusion matching uses all indexed shingles.
2. Official HumanEval, MBPP test, and all fetched LiveCodeBench releases form an
   exclusion corpus. Platform IDs, exact normalized questions, and 4-word shingle
   containment of at least 0.86 are excluded. This does not establish absence of
   every possible semantic paraphrase. Source revisions and coverage are recorded.
3. Before spending teacher tokens, execute up to five syntax-compatible publisher
   Python references until one passes every supplied test; otherwise reject the
   question. Special checker and interactive problems are currently excluded.
4. Native DataFlow ReasoningAnswerGenerator sends only the original question and
   interface/format contract to the rollout role in starter.yaml. Publisher code,
   hidden tests, expected outputs, source answers, and quality judgments are not
   added to its prompt. Examples already present in the original question remain.
5. Qwen3-32B generates new native thinking and a final Python implementation.
   The total prompt + thinking + final budget is 16,384 tokens, with a 32-token
   margin. Concurrency is at most 64, temperature 0.6, top_p 0.95, top_k 20.
6. Extract the final Python implementation and execute every supplied test in a
   disposable constrained worker. Incorrect, incomplete, malformed, and timed-out
   samples are rejected directly; no repairs or repeated rollouts for that question.
   Transient transport failures retry and leave the chunk uncommitted if exhausted.
7. Continue with fresh questions until exactly 6,000 accepted rows. At completion,
   independently rerun both the generated implementation and its source reference
   for every delivered row, and check raw API/native-CoT, source, SFT, and shard
   integrity. Execution verifies code against available tests, not every sentence
   of its reasoning or every possible unseen input.

Execution supports standard input/output, direct functions and Solution methods,
pytest, and MBPP assertion code. Expected integers/strings/booleans and sequence
order are preserved. Standard-output whitespace separates tokens; only explicitly
floating-point expected tokens use numeric tolerance. Pytest skips, empty test
collections, and partial execution fail closed. This host uses a read-only chroot,
per-job UID and private directory, seccomp, and CPU/memory/output/time limits;
unsupported confinement fails closed. No training or serving process is changed.

```bash
scripts/runtime-python -m loopai.skills.ObtainerCLI.code_distill.pipeline prepare \
  --acquisition outputs/code_distill_20261027/acquisition \
  --output outputs/code_distill_20261027/prepared
scripts/runtime-python -m loopai.skills.ObtainerCLI.code_distill.pipeline run \
  --prepared outputs/code_distill_20261027/prepared \
  --output outputs/code_distill_20261027/full --target 6000 --batch-size 300
```

The same run command resumes without regenerating completed API responses. An
exclusive lock, immutable input/code/config identity, per-response fsync, cached
reference checksums, and hash-committed candidate chunks protect recovery. A changed
code/config/input requires a new run directory. An unfinished physical log line is
quarantined. Every committed chunk atomically refreshes the final export.

Outputs:

- `final.jsonl`: question, starter_code, full native-CoT answer, extracted code,
  source reference (`gold answer`), tests, test_type, source, and stable ID.
- `sft.jsonl`: instruction/input/output; excludes source gold and hidden tests.
- `accepted_chunks/*.jsonl`: at most 300 accepted rows per shard; 20 full shards
  when the 6K target is achieved.
- `final.provenance.jsonl`: source revision/ID, candidate/request fingerprints,
  reference execution key, and generated execution verdict.
- `chunks/*`: reference, generation, extraction, execution, rejected and accepted
  audits; `complete.json` is the final commit marker.
- `requests/teacher_requests.jsonl`: exact prompts, raw API response messages,
  finish reasons, budgets, usage, and transport history, without credentials.
- `progress.json`, `validation_report.json`, and independent execution JSONLs:
  committed progress and final full-dataset validation evidence.
