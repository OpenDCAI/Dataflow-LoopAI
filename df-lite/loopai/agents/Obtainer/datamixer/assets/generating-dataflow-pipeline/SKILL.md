---
name: generating-dataflow-pipeline
description: Plan and trial-run native DataFlow pipelines; discover operators progressively by function, domain, and operator API.
metadata:
  version: 2.0.0
---
# Native DataFlow Pipeline Generator

Read representative input JSONL records, derive the target content contract,
select native operators, generate a standard FileStorage pipeline, and validate
the actual trial output. Use the input file supplied by the task.

## Three-level operator disclosure

Follow **function → domain → operator**. Read only the branches needed for this
task; do not preload the catalog, every domain, or every operator document.

**Level 1 — choose the function here.** If the pipeline needs several functions,
visit each relevant branch separately.

| Function | When to use | Continue to level 2 |
| --- | --- | --- |
| Generate / construct | Create text, QA, SQL, code, embeddings, or document representations | [Generation domains](references/operators/generate/index.md) |
| Filter / select | Remove invalid, duplicate, low-quality records or select diverse samples | [Filtering domains](references/operators/filter/index.md) |
| Evaluate / classify | Score quality, assess correctness, or assign task categories | [Evaluation domains](references/operators/eval/index.md) |
| Clean / refine | Normalize, clean, or rewrite existing fields and DataFrames | [Refinement domains](references/operators/refine/index.md) |

**Level 2 — choose the domain.** Each function page lists only its available
domains and counts. Open the relevant domain page.

**Level 3 — choose the operator.** The domain page lists native operators and
short descriptions. Open only selected operator documents for the exact import,
constructor/run signatures, field parameters, return expressions, dependencies,
and usage notes. Check signatures before emitting code.

For example, code quality scoring follows Evaluate → code →
CodeQualitySampleEvaluator; database SQL generation follows Generate → text2sql →
SQLGenerator. A multi-stage pipeline may use several such paths.

## Native operator surface

The catalog covers registered classes in `dataflow.operators.*`. Generated
pipelines instantiate these classes directly and call `run(storage=..., ...)`.
DataMixer's registered `op` names and its `dataflow` bridge are outside this
skill's operator surface. Lake export/import and provenance remain host concerns.
Keep database preparation and other host setup separate from native operator
selection; never label a host helper as a native DataFlow operator.

The catalog records a source snapshot, not a guarantee that dependencies are
installed. Verify selected imports in the actual execution environment. If a
selected operator is unavailable, report the missing dependency or choose a
compatible native alternative after checking its contract.

## Planning and trial workflow

1. Read representative records and identify semantic defects and the desired
   training content. Before planning, read [planning constraints](references/planning-contract.md).
2. Follow the three-level route above for each required function/domain. Prefer
   task-specific native operators when their behavior fits the contract. QA does
   not always mean multi-hop: choose the QA operator appropriate to the evidence.
3. Record the selected native classes, field dependencies, DAG branches/joins,
   and why each node is needed. Every consumed field must already exist.
4. For code generation, read [runtime conventions](references/runtime.md) and
   [the pipeline template](templates/pipeline_template.py). Domain pages link
   related examples; the [example index](references/pipelines.md) is optional.
5. Trial-run the pipeline and inspect actual output content, row counts, sample
   content, and rejection/branch evidence. Deliver only a nonempty
   trial that satisfies the target contract; report blockers otherwise.

Final training targets use a prompt-transparent teacher on the canonical task;
keep gold/reference answers hidden from that generation. Correctness judges see
question, candidate, and available trustworthy references or validation evidence.
Revalidate recovered content before joining; new rows and field changes are allowed. See planning
constraints for task-specific generation and validation guidance.

The parent agent's trial/full-run boundary and requested output schema govern
delivery. This skill does not itself authorize full-volume execution.
