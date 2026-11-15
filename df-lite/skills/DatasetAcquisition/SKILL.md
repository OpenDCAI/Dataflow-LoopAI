---
name: dataset-acquisition
description: Acquire Hugging Face datasets, normalize training records or preserve database assets, ingest L3 sources, and build their index inside the Acquisition MCP worker.
---

# Hugging Face dataset acquisition

Find several relevant datasets on the Hugging Face Hub, favoring datasets
created or updated during 2025-2026. Use the Hub dataset catalog and metadata:
`huggingface_hub.HfApi().list_datasets(search=..., sort="lastModified", direction=-1)`
and inspect each candidate with `dataset_info`. Record the dataset id, config,
split, revision, `created_at`/`last_modified`, license, and why it matches the
objective. Prefer recent candidates; use an older one only when its metadata
shows it is the best available match.

As the acquisition coordinator, use native `spawn_agent` in this acquisition
Codex CLI process to delegate each selected dataset to a separate sub-agent.
Schedule in batches within this process's available slots. Dataset children
process only their assigned dataset and do not delegate further. Each
sub-agent owns that dataset's download, format inspection, field selection,
and normalization, and returns a report plus one normalized JSONL. Do not make
one sub-agent handle several datasets. The coordinator serializes DataMixer
ingests of the completed artifacts, merges the per-dataset reports, and runs
`index build` only after all accepted datasets are ingested.
These coordination duties apply only to the acquisition coordinator. A child
assigned one dataset must return that dataset's JSONL and mapping report to
its parent; it must not dispatch agents, ingest, build the shared index, or
claim the coordinator's multi-dataset acceptance is complete.

For ordinary SFT, the normalized JSONL is the training contract: each row maps to
Alpaca's `instruction`, `input`, and `output` fields. Keep every field that
contains training signal. Concatenate fields that form one prompt, context,
conversation, schema, options, trace, or answer; preserve their order and
meaning, including reasoning plus final answer and question plus options. Drop
only fields whose contents have no training use; an identifier needed to
understand a task is training information, regardless of its field name. Do
not use first-nonempty fallbacks that discard other training fields. For
multiple turns, preserve roles, system constraints and all target responses,
splitting into examples with preceding context when appropriate. An empty
`input` is valid. Do not truncate content to fit the schema. Keep the exact
three-field Alpaca row in the JSONL; do not add source metadata columns to it.
If the objective instead requests database assets or other non-SFT material,
preserve the task's intermediate format for database assets: schema, DDL, rows,
database paths and asset references as applicable. Do not fabricate Alpaca
answers for assets.
Record the format and available local assets in the per-dataset report.

Use the DataMixer CLI for lake mutations. Register each normalized JSONL as a
separate dataset with the supplied quality level and run `index build` after
all selected datasets are ingested. Dataset provenance and field decisions
belong in the per-dataset report, not in every training row.

Ingest every accepted dataset with an explicit quality_level, normally L3 for
normalized source records: `ingest <dataset_name> --file <normalized.jsonl>
--content-key content --quality-level L3`. With no `content` wrapper, DataMixer
stores the complete JSON object as content. Do not select only `output` or
`instruction` as content: doing so would separate the other training fields
from the stored training object. On a high-latency filesystem,
`--io-workers 16` permits bounded concurrent immutable blob writes while keeping
catalog transactions and sample ordering on one thread. No per-row provenance,
domain labels, dataset card, or derived-field receipt is required for admission.

Write `manifest/candidates.json`, `manifest/filtered_manifest.json`, and
`manifest/rejections.json` before downloading. Keep per-dataset sub-agent
reports, normalized JSONL paths, ingest results, and index results plus
`final_report.json` under the run directory. The final report should identify
each delegated dataset and its artifact paths.

Use the Python interpreter and warehouse from the task runtime:
`<python> -m loopai.skills.ObtainerCLI.cli dm --root <warehouse> ... --json`.
Honor the per-dataset row and byte limits supplied by the caller.

This skill belongs to the Acquisition MCP worker. The outer agent owns recall,
DataFlow, full-volume processing, L4 ingestion, export, training and evaluation.
