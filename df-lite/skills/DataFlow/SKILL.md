---
name: dataflow-agent
description: Generate, trial-run, repair, and review a native DataFlow pipeline inside the DataFlow MCP worker; full execution and L4 ingestion belong to the outer goal agent.
---

# DataFlow Agent

This skill belongs to the DataFlow MCP worker. Its deliverable is a reviewed
trial pipeline; the outer goal agent owns full processing and L4 ingestion/export.

Use the supplied warehouse without changing shared lake pointers. Read the
installed `generating-dataflow-pipeline` skill and the references for selected
native `dataflow.operators.*` classes. DataMixer helpers are host operations,
not native pipeline operators. Use the provided interpreter and serving config;
explicit configuration wins and planning/operator models may be the same.

## Work and delivery

Inspect representative content and choose operators for the requested training
task. Benchmark material, when relevant, informs capabilities and contamination
checks; training content follows the user target and training template. A task
without a benchmark does not require acquiring one.

Run the bounded trial and inspect actual content and counts. Use the installed
`reviewing-dataflow-pipeline` skill for six independent native subagent reviews,
in batches within available slots. Release requires nonempty valid output,
correct score arithmetic, at least 85 points and no redlines. Repair failed
trials/reviews where feasible; report a concrete blocker otherwise.

Deliver pipeline.py, trial output, summary and review reports. The parent supplies
the delivery schema. In MCP jobs write delivery JSON to the requested file and
return the MCP response; missing outside input uses needs_input. Full processing,
L4 ingest and export belong to the outer agent. Do not launch them here.

The same pipeline runs per chunk through DATAFLOW_INPUT, DATAFLOW_CACHE_DIR,
DATAFLOW_PREFIX and optionally DATAFLOW_OUTPUT. Do not hardcode trial paths.
Use actual written JSONL for reported counts. Filtering, field changes and new
rows are allowed; do not impose an input-ID-subset or unchanged-field rule.

## Quality and Text2SQL

Use task-appropriate correctness checks and LLM quality evaluation. Rule-only
processing is suitable when the task has no LLM-scoring need or serving is
unavailable; report that limitation. Follow the generating skill for target
answer generation and judging; do not feed gold answers into final-target
regeneration.

For Text2SQL, use prepared SQLite assets and native generation/execution/
correspondence operators. Source SQL is validation/provenance, not a target.
Analyzer badcases provide capability seeds; never copy benchmark questions,
gold SQL or predictions into targets. If a required external asset is missing,
ask the outer agent through needs_input. Do not acquire or ingest it here.
