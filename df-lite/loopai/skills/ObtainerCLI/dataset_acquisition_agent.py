from __future__ import annotations
from pathlib import Path
from .errors import ObtainerCliError
from .worker_runtime import _json_read, _json_write
DEFAULT_MAX_BYTES_PER_DATASET = 2 * 1024**3
STATE_FILE = "thread.json"

def _analysis_block(paths: list[str]) -> str:
    if not paths:
        return "- No analysis report paths were provided.\n"
    return "\n".join(f"- {p}" for p in paths) + "\n"


def build_start_prompt(
    *,
    warehouse: Path,
    run_dir: Path,
    analysis_reports: list[str],
    objective: str,
    keywords: str,
    target_datasets: int,
    max_rows_per_dataset: int,
    max_bytes_per_dataset: int,
    extra_message: str,
    python_executable: str = "",
    include_policy: bool = True,
) -> str:
    policy = ""
    return f"""{policy}

# Acquisition task

Find {target_datasets} datasets for the objective below. Use the supplied
analysis reports and keywords as context. Follow the DatasetAcquisition skill
for discovery, delegation, normalization, ingestion and indexing.

Analyzer report paths:
{_analysis_block(analysis_reports)}
Objective: {objective or 'Infer from Analyzer report.'}
Keywords: {keywords or 'Infer from Analyzer report.'}
Target datasets: {target_datasets}
Extra caller instruction: {extra_message or '- none'}

Honor the per-dataset limits: {max_rows_per_dataset} rows and
{max_bytes_per_dataset} bytes. Store this job's artifacts under its run directory.
"""


def _validate_successful_run_artifacts(run_dir: Path) -> dict:
    # The CLI worker must leave a report, a resolved runtime model, and the
    # multi-dataset/index artifacts promised by the acquisition contract.
    state = _json_read(run_dir / STATE_FILE)
    _json_write(run_dir / STATE_FILE, state)
    final_report = _json_read(run_dir / "final_report.json")
    issues: list[dict] = []
    if not final_report:
        issues.append({"code": "final_report_missing", "artifact": "final_report.json"})
    elif final_report.get("ok") is not True:
        issues.append({"code": "final_report_not_ok"})
    if not state.get("resolved_model"):
        issues.append({"code": "resolved_model_missing", "artifact": STATE_FILE})
    datasets = final_report.get("datasets_ingested")
    if datasets is None:
        datasets = final_report.get("datasets")
    if isinstance(datasets, list):
        dataset_count = len(datasets)
    else:
        try:
            dataset_count = int(datasets or 0)
        except (TypeError, ValueError):
            dataset_count = 0
    if dataset_count < 2:
        issues.append({"code": "multiple_datasets_missing", "minimum": 2})
    index_result = (
        final_report.get("index")
        or final_report.get("index_result")
        or final_report.get("index_build")
        or final_report.get("index_stats")
    )
    if not index_result and final_report.get("index_built") is not True:
        issues.append({"code": "index_build_missing"})
    evidence = {
        "ok": not issues,
        "resolved_model": state.get("resolved_model") or "",
        "model_source": state.get("model_source") or "",
        "issues": issues,
        "warnings": [],
    }
    _json_write(run_dir / "acceptance_report.json", evidence)
    if final_report.get("ok") is True:
        final_report.update({
            "resolved_model": evidence["resolved_model"],
            "model_source": evidence["model_source"],
            "acquisition_acceptance": evidence,
        })
        _json_write(run_dir / "final_report.json", final_report)
    return evidence
