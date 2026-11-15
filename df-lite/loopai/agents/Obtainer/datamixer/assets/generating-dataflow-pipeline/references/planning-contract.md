# Pipeline planning

[Return to skill](../SKILL.md)

Inspect actual records and the user target before choosing operators. Fields
consumed by a step must exist in the input or have been produced upstream.
Use native operator APIs from the selected references and choose the simplest
chain or branches that address observed defects. Explain the plan briefly in
the report; no separate planning schema or fixed response sections are required.

## Generated training answers

When generating an answer or reasoning that will become a training target,
send the teacher the canonical task and necessary context. Keep reference/gold
answers and review instructions out of that request. Do not coach a reasoning
trace or add training-data metacomment. Question synthesis and evaluation are
separate operations; their prompts may contain the instructions they need.

For judging, provide the task and candidate plus trustworthy reference answers
when available. Without gold, use task-appropriate evidence such as execution,
tests or independent grounded review, and describe what was established. Do not
claim gold-based correctness without a trustworthy reference.

Use deterministic checks for reliably detectable defects and LLM operators for
semantic quality. If repairing rejected content, rerun relevant quality checks
before including it. Reasoning generation, recovery branches and target-model
rollout difficulty screening are choices driven by the task, not mandatory
stages for every pipeline. When using rollouts, distinguish easy, mixed and
all-wrong outcomes; diagnose ambiguous or broken cases before retaining them.
Rollout artifacts do not automatically become training targets.

## Implementation

Prefer standard `__init__` / `forward` / main pipeline code. Respect the task's
DATAFLOW_INPUT / DATAFLOW_CACHE_DIR / DATAFLOW_PREFIX environment so the same
pipeline works for trial and chunked full execution. Do not create a custom
runtime executor or load the entire full candidate set during the trial.

Use PromptedFilter with its supported input_key. For multi-field quality
judgments, assemble a payload from the required existing fields or use a native
multi-field evaluator. Row-generating operators and nested QA outputs may need
explicit flattening; report actual counts. New rows and rewritten fields are
valid outputs and do not have to reuse input sample IDs.

## Text2SQL

SQLite databases and capability seeds are prepared before native generation.
Select native DatabaseManager, SQLGenerator, execution filters, question
construction and correspondence filters according to their actual API. Source
SQL may support validation but is not the generated target. Execute read-only
SQL against the database used for generation and validate question/SQL
correspondence. Keep database and validation evidence in reports; final training
content uses the generated question, necessary schema/evidence and SQL answer.
Do not copy Analyzer benchmark wording, gold SQL or predictions into targets.
