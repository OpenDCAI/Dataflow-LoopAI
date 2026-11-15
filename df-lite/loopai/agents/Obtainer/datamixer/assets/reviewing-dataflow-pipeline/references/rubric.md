# Pipeline review rubric

Score D1–D6 from 0 to 4 using concrete trial evidence, then apply the weights
below. No evidence is not a pass. Explain actual sample coverage and uncertainty;
there is no fixed count per source or required benchmark example count. Record
positions can identify examples when sample IDs are absent. Any applicable
redline blocks release; otherwise the release threshold is 85 points.

## D1: Data fit and dataset use — 15

Assess relevance to the user goal, actual source coverage, stage counts and
rejection reasons. Explain low yield or source concentration using available
evidence. A zero-output source is not inherently a defect.

Redline: no usable evidence of what the pipeline processed or produced.

## D2: Quality and correctness — 25

Inspect actual output and task-appropriate validators. Check empty/malformed
answers, unsupported claims, repetition, truncation and invalid repairs. Use
references when trustworthy; execution/tests or other grounded checks can
validate tasks without gold. Repaired outputs need revalidation.

Redline: substantial demonstrated correctness failure or no meaningful
validation for a task that can be verified.

## D3: Target capability and training content — 20

Compare outputs with the user target and training template. When a benchmark
is relevant, assess its capabilities and contamination risk; do not demand the
benchmark's evaluator-facing packaging unless the task requests it. If claiming
decontamination, inspect actual matching evidence and covered splits.

Redline: fundamentally wrong task/capability, incompatible requested training
format, or demonstrated benchmark leakage.

## D4: LLM input assembly — 12

Check actual assembled prompts, available upstream fields and task context.
Final answer regeneration must not receive gold/reference answers or review
hints. Judges need the question and candidate plus available trustworthy
reference or validation evidence. Database schema is legitimate task context.

Redline: unresolved placeholders, missing critical context or answer leakage
into final-target regeneration.

## D5: Reasoning and difficulty — 16

Judge reasoning only as required by the task: whether it supports the answer,
contains errors, or was unnecessarily injected into SQL-only/other constrained
answers. Regeneration, recovery and rollout branches are optional unless the
task requires them. If used, assess their routing and validation.

Redline: required reasoning is absent/invalid, or added reasoning breaks the
requested target format.

## D6: Usable SFT output — 12

Check that the final content can be exported as instruction/input/output strings,
with a clear task, valid answer and any necessary context. Input may be empty.
Pipeline intermediates can carry diagnostics; they need not keep original fields
or input sample IDs. Filtering, rewriting and generation of new rows are valid.

Redline: empty trial, missing/invalid final training content, or output cannot
be assembled into the requested training format.
