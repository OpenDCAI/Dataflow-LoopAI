# Math distillation

Six heterogeneous math sources enter through one UTF-8 JSONL interface:

```json
{"question":"original question", "gold answer":"publisher reference final answer"}
```

The reference final answer is separate from the generated training target.
The source acquisition manifest and row-level lineage live alongside this file.
OpenThoughts uses `open-r1/OpenThoughts-114k-math`: sample 10,000 unique train
questions with `correct=true`, extracting the last complete answer box from
the **original NuminaMath `solution`**, never from the R1 generated response.
The sample is a fixed-seed reservoir across all five original train shards.

The pipeline preserves original questions and references:

1. Native DataFlow `ContentNullFilter`, `GeneralFilter`, and
   `HashDeduplicateFilter` remove missing/truncated text, conflicting references,
   and duplicate questions. Only complete, mathematically parseable gold labels
   with sufficient context budget enter the queue. Sources are interleaved after
   deterministic shuffling. Conic's `pm`, `pi`, `oo`, and exponent syntax are
   converted for verification; the exported source reference remains unchanged.
2. `StrictReasoningQuestionFilter` extends native `ReasoningQuestionFilter` with
   strict JSON parsing. The teacher checks that a question is unambiguous and
   self-contained and that its reference covers the requested answer. Malformed
   or truncated judgments fail closed.
3. Native `ReasoningAnswerGenerator` sends the original question only, with a
   fixed ordinary math-solving system prompt. Gold, publisher solutions, source
   CoT and quality judgments are hidden. The rollout role comes from
   `starter.yaml` (currently Qwen3-32B, concurrency 64). Its actual native
   reasoning and final text are retained verbatim inside `<think>...</think>`.
4. `MathAnswerRejectionFilter`, a task-specific DataFlow operator, rejects
   non-stop API responses, empty/malformed thinking, incomplete or conflicting
   final boxes, repetitive reasoning loops, and final answers that do not match
   the publisher reference under strict Math-Verify equivalence. Container
   structure is checked first: intervals cannot become endpoint sets, ordered
   tuples cannot become unordered sets, and multiple labeled assignments cannot
   become an unlabeled bag of numbers. An equation cannot be replaced by only
   its right-hand side. These checks conservatively reject some otherwise valid
   answer-format variants rather than accept a loss of mathematical information.
   Only the final
   response after `</think>` supplies the answer to the verifier.
5. Process fresh candidate questions until **6,000 accepted rows** are collected.
   Incorrect/truncated candidates are discarded, not repaired or repeatedly
   regenerated. Only transient transport failures retry. The final partial batch
   may yield a few extra accepted rows, retained separately for inspection.

Answer generation uses 16,384 total prompt + native thinking + final tokens,
with a 32-token margin. Quality judgments use 4,096 total tokens. The current
local gateway forces thinking for both kinds of requests; only generation gets
the 16K budget. No shared serving configuration is modified.

Run from the `df-lite` root:

```bash
scripts/runtime-python -m loopai.skills.ObtainerCLI.math_distill.acquire \
  --root outputs/math_candidate_acquisition_20261025
scripts/runtime-python scripts/merge-math-candidates.py \
  --root outputs/math_candidate_acquisition_20261025
scripts/runtime-python -m loopai.skills.ObtainerCLI.math_distill.pipeline prepare \
  --root outputs/math_candidate_acquisition_20261025 \
  --output outputs/math_distill_20261026/prepared_final
scripts/runtime-python -m loopai.skills.ObtainerCLI.math_distill.pipeline run \
  --prepared outputs/math_distill_20261026/prepared_final \
  --output outputs/math_distill_20261026/full \
  --target 6000 --batch-size 300
```

The same `run` command resumes an interrupted run. It holds an exclusive lock
and refuses to resume with changed code, prepared input, serving identity or
run parameters. Each response is flushed/fsynced immediately. A partially
written trailing response-log line is isolated on restart. A chunk is committed
only after its final data and full audit are written and hashed; uncommitted
chunks replay using the per-response caches. Final files are replaced atomically
after every committed chunk. `DATAFLOW_INPUT`, `DATAFLOW_CACHE_DIR`,
`DATAFLOW_PREFIX` override the native pipeline's entry/cache conventions;
the normal prepared interface is recommended for full orchestration.

Outputs:

- `final.jsonl`: exactly `question`, `gold answer`, `answer` (full new native CoT).
- `final.provenance.jsonl`: row index, source, original-source selection index,
  unified row index and extracted generated answer.
- `progress.json`: committed counts, source coverage and active chunk.
- `chunks/*`: input, question judgments, raw generated rows, rejection verdicts,
  accepted records and final commit markers.
- `requests/*_requests.jsonl`: exact model prompts, untouched API responses,
  finish reasons, token usage, retry history and request hashes. No API keys.
- `validation_report.json`: independent validation of **every final row**,
  original-source questions/references, semantic gate, mathematical equivalence,
  native response preservation, hidden-gold prompts and actual token budgets.
  The CLI automatically runs this audit after reaching the target.

Math-Verify establishes final-result agreement with the source reference. It
does not prove every intermediate reasoning step, nor eliminate all errors in
publisher labels. A verification failure is rejected rather than accepted by
an LLM fallback. No benchmark test-set decontamination or training is performed
by this acquisition/distillation pipeline.

Optional student difficulty stage (added2026-11-05): pass `--student-services`
with a ready four-replica service manifest to `pipeline run`. After the teacher
format and mathematical-equivalence gate, `MathStudentDifficultyFilter` obtains
eight independent Qwen3-8B-Base completions per question. Only8/8-correct questions
are removed;0-7/8 remain. Original teacher targets remain the training answers.
Use a new output directory because this changes the pipeline identity. The
integrated pipeline continues with fresh candidates until its accepted target
is reached. The separate existing6000-row post-filter does not replenish rows:
`outputs/math_student8_qwen3_8b_base_20261105/run_filter.py`.

The student uses its native Base chat template, the fixed math-solving system
prompt and original question, without gold or teacher output. Sampling is
temperature0.6/top_p0.95/top_k20 with eight distinct deterministic seeds. Total
context is16384; completion allowance is16384 minus actual prompt length and32.
Student correctness uses the last complete final answer box and the same strict
source-aware math equivalence, without requiring teacher-style thinking tags.
Truncations count as incorrect; HTTP/service failures retry or abort rather than
become difficulty labels. Raw requests/responses, per-trial scores, correct-count
histograms and retention decisions are persisted and resumable.
