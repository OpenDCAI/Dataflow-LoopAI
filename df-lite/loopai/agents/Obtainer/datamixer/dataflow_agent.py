"""DataFlow MCP trial prompts, native pipeline review and result validation."""
from __future__ import annotations

import ast
import json
import math
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any

from loopai.schema.model_pool import StarterModelPool, chat_completions_url
from .codex import CodexError
from .store import read_jsonl

PIPELINE_REVIEW_WEIGHTS = {"D1": 15, "D2": 25, "D3": 20, "D4": 12, "D5": 16, "D6": 12}






def parse_llm_scalar_score(value: Any, *, minimum: int = 1, maximum: int = 5) -> int:
    """Parse one final integer score without reading chain-of-thought numbers."""
    if value is None:
        raise ValueError("LLM score response is missing")
    text = str(value).strip()
    # Reasoning may mention literal <answer> tags. Remove it before looking for
    # answer boundaries, and never extract a score from unfinished reasoning.
    text = re.sub(r"<think\b[^>]*>.*?</think\s*>", "", text,
                  flags=re.DOTALL | re.IGNORECASE).strip()
    if re.search(r"</?think\b", text, flags=re.IGNORECASE):
        raise ValueError("LLM score response must end in one integer; incomplete reasoning")
    tags = list(re.finditer(r"</?answer\s*>", text, flags=re.IGNORECASE))
    if tags:
        # DataFlow may wrap an already tagged answer when reasoning_content is
        # present. Accept nested shells, but reject siblings/multiple answers.
        depth = len(tags) // 2
        closing = [tag.group().startswith("</") for tag in tags]
        if not depth or closing != [False] * depth + [True] * depth:
            raise ValueError("LLM score response has multiple or malformed answer blocks")
        text = text[tags[0].start():tags[-1].end()]
        for _ in range(depth):
            wrapped = re.fullmatch(r"<answer\s*>(.*?)</answer\s*>", text,
                                   flags=re.DOTALL | re.IGNORECASE)
            if wrapped is None:
                raise ValueError("LLM score response must end in one integer")
            text = wrapped.group(1).strip()
    match = re.fullmatch(r"([+-]?\d+)", text)
    if not match:
        raise ValueError("LLM score response must end in one integer")
    score = int(match.group(1))
    if not minimum <= score <= maximum:
        raise ValueError(
            f"LLM score {score} is outside the allowed range {minimum}-{maximum}"
        )
    return score


def parse_llm_audit_score(value: Any, *, minimum: int = 1, maximum: int = 5) -> tuple[dict[str, Any], int]:
    """Read one complete audit JSON and one score, preserving answer shells.

    Some judges emit an <audit> prefix without a closing tag. The JSON decoder
    determines the exact object boundary; omitted answer/think tags are never
    repaired. DataFlow's additional outer <answer> shell is supported.
    """
    if value is None:
        raise ValueError("LLM audit response is missing")
    text = re.sub(r"<think\b[^>]*>.*?</think\s*>", "", str(value),
                  flags=re.DOTALL | re.IGNORECASE).strip()
    if re.search(r"</?think\b", text, flags=re.IGNORECASE):
        raise ValueError("LLM audit response has incomplete reasoning")
    markers = list(re.finditer(r"<audit\s*>", text, flags=re.IGNORECASE))
    if len(markers) != 1:
        raise ValueError("LLM audit response must contain exactly one audit object")
    marker = markers[0]
    prefix = text[:marker.start()]
    if not re.fullmatch(r"(?:\s*<answer\s*>\s*)*", prefix, flags=re.IGNORECASE):
        raise ValueError("LLM audit response has unexpected content before audit")
    body = text[marker.end():].lstrip()
    try:
        audit, end = json.JSONDecoder().raw_decode(body)
    except ValueError as exc:
        raise ValueError("LLM audit response has incomplete or invalid JSON") from exc
    if not isinstance(audit, dict):
        raise ValueError("LLM audit must be a JSON object")
    suffix = re.sub(r"^\s*</audit\s*>", "", body[end:], count=1,
                    flags=re.IGNORECASE).strip()
    scalar = prefix + suffix
    if not re.fullmatch(r"(?:\s*</?answer\s*>\s*)*[+-]?\d+(?:\s*</?answer\s*>\s*)*",
                        scalar, flags=re.IGNORECASE):
        raise ValueError("LLM audit response must end in exactly one integer score")
    return audit, parse_llm_scalar_score(scalar, minimum=minimum, maximum=maximum)


def dataflow_pipeline_skill_asset() -> Path:
    """Return the repository-owned DataFlow pipeline skill asset."""
    return Path(__file__).resolve().parent / "assets" / "generating-dataflow-pipeline"


def dataflow_pipeline_review_skill_asset() -> Path:
    """Return the repository-owned DataFlow pipeline review skill asset."""
    return Path(__file__).resolve().parent / "assets" / "reviewing-dataflow-pipeline"






def dataflow_agents_template() -> str:
    """Read the reviewed, repository-owned DataFlow agent instructions."""
    path = Path(__file__).resolve().parent / "assets" / "dataflow-agent-AGENTS.md"
    return path.read_text(encoding="utf-8")


def _project_root() -> Path | None:
    return Path(__file__).resolve().parents[4]


def dataflow_codex_home() -> Path:
    """Dedicated Codex home for the DataFlow agent (its own AGENTS.md)."""
    root = _project_root() or Path.cwd()
    # Canonical location under outputs/obtainer/.codex/dataflow (obtainer-only).
    return Path(root) / "outputs" / "obtainer" / ".codex" / "dataflow"


def ensure_dataflow_codex_home(home: Path | None = None) -> Path:
    """Create the DataFlow agent Codex home with its dedicated AGENTS.md."""
    home = home if home is not None else dataflow_codex_home()
    home.mkdir(parents=True, exist_ok=True)
    agents_path = home / "AGENTS.md"
    # A reviewed AGENTS.md is authoritative. Preserve it verbatim when present;
    # only bootstrap the file from the built-in template on a fresh workspace.
    if not agents_path.exists():
        agents_path.write_text(dataflow_agents_template(), encoding="utf-8")
    skills_dir = home / "skills"
    skills_dir.mkdir(parents=True, exist_ok=True)
    for source in (
        Path(__file__).resolve().parents[4] / "skills" / "DataFlow",
        dataflow_pipeline_skill_asset(),
        dataflow_pipeline_review_skill_asset(),
    ):
        target = skills_dir / source.name
        if target.is_symlink():
            target.unlink()
        shutil.copytree(source, target, dirs_exist_ok=True)
    return home


def _chat_completions_url(base_url: str) -> str:
    base = (base_url or "").rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    if base.endswith("/v1"):
        return f"{base}/chat/completions"
    return f"{base}/v1/chat/completions" if base else ""


def operator_llm_config_from_starter(*, explicit: bool = True, required: bool = True) -> dict[str, str]:
    """Return non-secret DataFlow LLM serving config plus the resolved key.

    The key is returned so the Codex runner can receive it via ``DF_API_KEY``;
    callers must not include it in prompts or JSON output.

    The serving endpoint/model follow the Starter model-pool rollout/medium
    role (read from the persisted system config, DB preferred), so DataFlow
    LLM operators run through the same response proxy as every other agent.
    """
    if explicit and any(os.environ.get(key, "").strip() for key in (
        "DATAFLOW_OPERATOR_API_URL", "DATAFLOW_OPERATOR_MODEL", "DF_API_URL", "DF_MODEL_NAME"
    )):
        env = dataflow_serving_environment()
        return {"api_url": env["DATAFLOW_OPERATOR_API_URL"],
                "model_name": env["DATAFLOW_OPERATOR_MODEL"],
                "api_key_env": "DF_API_KEY", "api_key": env.get("DF_API_KEY", "")}
    from loopai.schema.model_pool import load_starter_system_config_sync

    root = _project_root()
    db_path = (root / "api" / "db" / "db.sqlite3") if root else None
    system = load_starter_system_config_sync(
        workspace=root, prefer_db=bool(db_path and db_path.exists()),
    ) or {}
    model_value = system.get("model")
    has_explicit_pool = (
        isinstance(model_value, list)
        or (isinstance(model_value, dict) and isinstance(
            model_value.get("pool") or model_value.get("models") or model_value.get("entries"), list
        ))
    )
    if has_explicit_pool:
        pool = StarterModelPool(system)
        # DataFlow operators are driven by the medium role.  A live Judger
        # vLLM registration is preferred for rollout difficulty screening;
        # otherwise resolve_role_provider falls back to the configured medium
        # entry (and then the default entry when medium is unavailable).
        requested_rollout = os.environ.get("DATAFLOW_ROLLOUT_MODEL", "").strip() or None
        provider = pool.resolve_role_provider("rollout", requested=requested_rollout)
        if provider is not None and provider.base_url:
            return {
                "api_url": chat_completions_url(provider.base_url),
                "model_name": provider.model,
                "api_key_env": "DF_API_KEY",
                "api_key": provider.api_key,
            }
        raise CodexError(
            "DataFlow operator could not resolve a usable rollout provider from the Starter model pool"
        )
    if not required:
        return {}
    raise CodexError(
        "DataFlow operator requires a Starter model pool medium/rollout provider"
    )


def dataflow_serving_environment(*, base: dict[str, str] | None = None,
                                 required: bool = True) -> dict[str, str]:
    """Return the canonical environment used by trial and full DataFlow runs.

    Explicit ``DATAFLOW_OPERATOR_*`` settings win over the Starter fallback. The
    old ``DF_API_URL``/``DF_MODEL_NAME`` pair is accepted only as a complete
    boundary-compatibility tuple; mixed or conflicting tuples fail early.
    """
    env = dict(os.environ if base is None else base)
    canonical_url = env.get("DATAFLOW_OPERATOR_API_URL", "").strip()
    canonical_model = env.get("DATAFLOW_OPERATOR_MODEL", "").strip()
    legacy_url = env.get("DF_API_URL", "").strip()
    legacy_model = env.get("DF_MODEL_NAME", "").strip()
    if bool(canonical_url) != bool(canonical_model):
        raise CodexError("DATAFLOW_OPERATOR_API_URL and DATAFLOW_OPERATOR_MODEL must be set together")
    if bool(legacy_url) != bool(legacy_model):
        raise CodexError("DF_API_URL and DF_MODEL_NAME must be set together")
    if canonical_url and legacy_url and (
        _chat_completions_url(canonical_url) != _chat_completions_url(legacy_url)
        or canonical_model != legacy_model
    ):
        raise CodexError("canonical and legacy DataFlow serving settings conflict")
    if canonical_url:
        env["DATAFLOW_OPERATOR_API_URL"] = _chat_completions_url(canonical_url)
        env["DATAFLOW_OPERATOR_MODEL"] = canonical_model
        env["DF_API_URL"] = env["DATAFLOW_OPERATOR_API_URL"]
        env["DF_MODEL_NAME"] = canonical_model
        if not env.get("DF_API_KEY"):
            env["DF_API_KEY"] = env.get("DATAFLOW_OPERATOR_API_KEY", "")
        if not env.get("DF_API_KEY"):
            try:
                cfg = operator_llm_config_from_starter(explicit=False)
            except CodexError:
                cfg = {}
            if (cfg.get("api_url") == env["DATAFLOW_OPERATOR_API_URL"]
                    and cfg.get("model_name") == canonical_model):
                env["DF_API_KEY"] = cfg.get("api_key", "")
        return env
    if legacy_url:
        env["DATAFLOW_OPERATOR_API_URL"] = _chat_completions_url(legacy_url)
        env["DATAFLOW_OPERATOR_MODEL"] = legacy_model
        return dataflow_serving_environment(base=env)
    cfg = operator_llm_config_from_starter(explicit=False, required=required)
    if cfg.get("api_url"):
        env["DATAFLOW_OPERATOR_API_URL"] = cfg["api_url"]
        env["DATAFLOW_OPERATOR_MODEL"] = cfg.get("model_name", "")
        env["DF_API_URL"] = cfg["api_url"]
        env["DF_MODEL_NAME"] = cfg.get("model_name", "")
    if cfg.get("api_key") and not env.get("DF_API_KEY"):
        env["DF_API_KEY"] = cfg["api_key"]
    return env








_DATASET_ID_EQ_RE = re.compile(r"dataset_id\s*=\s*(['\"])([^'\"]+)\1", re.I)
_DATASET_ID_IN_RE = re.compile(r"dataset_id\s+IN\s*\(([^)]*)\)", re.I)
_DOMAIN_EQ_RE = re.compile(r"domain\s*=\s*(['\"])([^'\"]+)\1", re.I)














def build_dataflow_agent_prompt(
    *,
    target: str,
    trial_jsonl: Path,
    work_dir: Path,
    field: str,
    expected_outputs: str | None = None,
    operator_llm: dict[str, str] | None = None,
    full_jsonl: Path | None = None,
    bucket_plan: list[dict[str, Any]] | None = None,
    skeleton_path: Path | str | None = None,
) -> str:
    op_llm = operator_llm or {}
    op_llm_block = (
        "For DataFlow LLM-based operators, instantiate APILLMServing_request with:\n"
        f'- api_url="{op_llm.get("api_url", "")}"\n'
        f'- model_name="{op_llm.get("model_name", "")}"\n'
        f'- key_name_of_api_key="{op_llm.get("api_key_env", "DF_API_KEY")}"\n'
        '- read_timeout=float(os.environ.get("DATAFLOW_OPERATOR_READ_TIMEOUT", "300"))\n'
        "The lite loop may intentionally use this same explicit Codex provider "
        "for planning and DataFlow operators; do not silently substitute a "
        "Starter, localhost, or other model. When this endpoint/model is explicit, "
        "read DATAFLOW_OPERATOR_API_URL and "
        "DATAFLOW_OPERATOR_MODEL at runtime, use DF_API_KEY, and fail closed on "
        "transport or score errors. Never probe localhost or assign synthetic scores.\n"
    )
    skeleton_block = ""
    if skeleton_path:
        skeleton_block = (
            "\nFIXED SKELETON CONTRACT (mandatory):\n"
            f"- You MUST base the pipeline on the skeleton at: {skeleton_path}\n"
            "- The skeleton has TWO LOCKED regions and TWO AGENT-EDITABLE regions.\n"
            "- LOCKED (do NOT modify, reorder, or drop): the pre-steps "
            "RuleValidate -> RuleFilter, and the post-steps "
            "TestModelRolloutDifficulty -> StrongModelGradedRetry.\n"
            "- You may ONLY edit code inside the two blocks marked "
            "`# === AGENT-EDITABLE (FRONT) ===` (multi-source field "
            "normalization) and `# === AGENT-EDITABLE (MIDDLE) ===` "
            "(data reshaping / LLM reshaping / native CoT augmentation / "
            "low-quality answer regeneration).\n"
            "- Reasoning/CoT must be NATIVE: never coach the model to 'write a "
            "detailed CoT'; let it solve the problem directly. Reuse rollout "
            "artifacts as CoT instead of regenerating. Preserve gold_answer.\n"
            "- Deliver the filled-in skeleton as pipeline_path; keep the locked "
            "regions byte-for-byte unless a lock explicitly exposes a knob.\n"
        )
    external_scope_block = ""
    target_text = str(target or "").lower()
    if "text2sql" in target_text:
        external_scope_block = """

DATABASE-FIRST SYNTHETIC TEXT2SQL SCOPE (mandatory for this run):
- Prepare isolated SQLite replicas or source database paths before native
  generation. Configure DatabaseManager for the exact databases being used.
- Select native classes through function -> domain -> operator references.
  Instantiate dataflow.operators.* directly; DataMixer op names and bridge
  are outside the pipeline operator surface.
- Use SQLGenerator, SQLExecutabilityFilter (or SQLExecutionFilter as appropriate),
  Text2SQLQuestionGenerator, and Text2SQLCorrespondenceFilter. Verify their
  signatures in the selected native operator references.
- Analyzer badcases supply only capability/task-shape seeds. Never copy their
  wording, gold SQL, prediction, or answer into training data.
- Generate new SQL/questions/evidence against the replica; verify read-only SQL
  before executing on that exact database, then validate question correspondence.
  Keep useful database and execution diagnostics in the report. Source SQL is
  provenance or verification only; emit SQL-only target from the generated candidate field.
- Keep the ordinary LLM quality, deduplication, and export gates after the
  database-first stages. Reject missing replicas, mutating SQL, failed SQLite
  execution, or missing provenance instead of weakening the contract.
"""
    return f"""You are the DataMixer DataFlow planning agent.
Select native dataflow.operators.* classes through the installed generating skill's
function -> domain -> operator references. Read only relevant branches.
DataMixer op registry/bridge names are outside this pipeline operator surface.
{skeleton_block}
{external_scope_block}

Use the installed `generating-dataflow-pipeline` skill from the Codex skills
directory. Read it on demand and use it as a reference for this task.
After the candidate pipeline completes its trial, use the installed
`reviewing-dataflow-pipeline` skill as a mandatory release gate. Delegate its
six rubric dimensions to independent subagents, write both review artifacts,
and do not return `mode=trial_run` unless the review decision is `release`.

Task:
- Downstream target: {target}
- Sample JSONL file: {trial_jsonl}
- Text/input field: {field}
- Work directory: {work_dir}
- Full input JSONL reserved for the upper layer: {full_jsonl}

Do not launch the full processing; deliver only a reviewed, passing trial.
Write summary.md for the candidate's trial and review evidence. The supervisor owns lifecycle files. Assess candidate completeness from the
pipeline, trial, summary and review artifacts; do not modify supervisor state.

{op_llm_block}

Return one final JSON object with:
   - ok: boolean
   - mode: "trial_run" | "planned_only"   (trial_run = pipeline delivered)
   - operator_decision: object
   - pipeline_path: string
   - processed_jsonl: string or null (trial output)
   - trial_rows_in: integer
   - trial_rows_out: integer or null
   - full_processed_jsonl: null
   - full_rows_in: null
   - full_rows_out: null
   - stdout_tail: string
   - errors: list[string]
   - summary: string

The summary must include the pipeline review decision and paths to
`pipeline_review.json` and `pipeline_review.md`.
Write both reports beside the delivered pipeline. The JSON report must contain
`dimensions` keyed by D1-D6, each with integer `raw_score` (0-4), numeric
`weighted_score`, boolean `blocked`, list `redlines`, and nonempty `evidence`.
Include numeric `total` and `decision` computed using the review skill's weights.
A failed review is a repair checkpoint: revise the pipeline, rerun the affected
trial stages, and repeat all six independent reviews. Do not change only the
reported decision or scores. A successful trial must contain at least one row.

"""


def _resolve_agent_artifact(run_dir: Path, value: Any, *, name: str) -> Path:
    raw = str(value or "").strip()
    if not raw:
        raise CodexError(f"dataflow agent result missing {name}")
    path = Path(raw)
    if not path.is_absolute():
        path = run_dir / path
    path = path.resolve()
    if not path.is_file():
        raise CodexError(f"dataflow agent {name} not found: {path}")
    return path


def _audit_processed(
    processed_path: Path,
    input_path: Path,
    reported_out: int | None,
    *,
    label: str,
) -> dict[str, Any]:
    """Validate actual JSONL records without constraining the transformation."""
    input_count = 0
    input_fields: set[str] = set()
    for row_number, row in enumerate(read_jsonl(input_path), 1):
        if not isinstance(row, dict):
            raise CodexError(f"{label} input row {row_number} must be a JSON object")
        input_count += 1
        input_fields.update(row)
    output_count = 0
    output_ids: set[str] = set()
    output_fields: set[str] = set()
    for row_number, row in enumerate(read_jsonl(processed_path), 1):
        if not isinstance(row, dict):
            raise CodexError(f"{label} row {row_number} must be a JSON object")
        output_count += 1
        output_fields.update(row)
        sample_id = str(row.get("sample_id") or "").strip()
        if sample_id:
            if sample_id in output_ids:
                raise CodexError(f"{label} contains duplicate sample_id values")
            output_ids.add(sample_id)
    if reported_out is not None and output_count != reported_out:
        raise CodexError(f"{label} row count mismatch: found {output_count}, reported {reported_out}")
    if output_count == 0:
        raise CodexError(f"{label} contains no output rows")
    return {"input_rows": input_count, "output_rows": output_count,
            "unique_output_sample_ids": len(output_ids),
            "added_fields": sorted(output_fields - input_fields)}


def audit_pipeline_review(pipeline_path: Path) -> dict[str, Any]:
    """Verify release arithmetic and redlines from the on-disk six-way review."""
    review_path = pipeline_path.parent / "pipeline_review.json"
    markdown_path = pipeline_path.parent / "pipeline_review.md"
    try:
        report = json.loads(review_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise CodexError(f"pipeline review is missing or invalid: {review_path}") from exc
    if not markdown_path.is_file() or not markdown_path.read_text(encoding="utf-8").strip():
        raise CodexError(f"pipeline review markdown is missing or empty: {markdown_path}")
    dimensions = report.get("dimensions") if isinstance(report, dict) else None
    if not isinstance(dimensions, dict) or set(dimensions) != set(PIPELINE_REVIEW_WEIGHTS):
        raise CodexError("pipeline review must include all six dimensions D1-D6")
    total = 0.0
    blocked = bool(report.get("blocked") or report.get("redlines"))
    for name, weight in PIPELINE_REVIEW_WEIGHTS.items():
        dimension = dimensions[name]
        if not isinstance(dimension, dict):
            raise CodexError(f"pipeline review {name} must be an object")
        raw = dimension.get("raw_score")
        if type(raw) is not int or not 0 <= raw <= 4:
            raise CodexError(f"pipeline review {name} raw_score must be an integer from 0 to 4")
        weighted = dimension.get("weighted_score")
        expected = raw / 4 * weight
        if type(weighted) not in (int, float) or not math.isclose(weighted, expected, abs_tol=1e-6):
            raise CodexError(f"pipeline review {name} weighted_score does not match raw_score")
        if not isinstance(dimension.get("blocked"), bool) or not isinstance(dimension.get("redlines"), list):
            raise CodexError(f"pipeline review {name} must declare blocked and redlines")
        if not isinstance(dimension.get("evidence"), list) or not dimension["evidence"]:
            raise CodexError(f"pipeline review {name} must cite evidence")
        blocked = blocked or dimension["blocked"] or bool(dimension["redlines"])
        total += expected
    claimed_total = report.get("total")
    if type(claimed_total) not in (int, float) or not math.isclose(claimed_total, total, abs_tol=1e-6):
        raise CodexError("pipeline review total does not match dimension scores")
    decision = ("Blocked" if blocked else "release" if total >= 85 else
                "fix_then_release" if total >= 70 else "rework" if total >= 50 else "reject")
    if report.get("decision") != decision:
        raise CodexError(f"pipeline review decision must be {decision} for total={total}, blocked={blocked}")
    return {"decision": decision, "total": total, "blocked": blocked,
            "json_path": str(review_path), "markdown_path": str(markdown_path)}


def audit_native_external_pipeline(pipeline_path: Path) -> dict[str, Any]:
    """Fail closed unless a Text2SQL pipeline is database-first and synthetic."""
    text = pipeline_path.read_text(encoding="utf-8", errors="replace")
    lowered = text.lower()
    forbidden = (
        "incorrect_sql", "make_incorrect", "negative_generation",
        "repair_pair", "failure-repair", "repair the incorrect",
        "candidate_sql=x.reference_sql", "candidate_sql = x.reference_sql",
        "target=x.reference_sql", "target = x.reference_sql",
    )
    found = [marker for marker in forbidden if marker in lowered]
    if found:
        raise CodexError(
            "Text2SQL pipeline violates the database-first synthetic "
            f"contract; forbidden repair/source-copy markers: {found}"
        )
    # A native pipeline must expose an actual model generation operator and a
    # target derived from that generated field.  These checks are deliberately
    # structural; semantic correctness remains the LLM/SQLite review gate.
    try:
        tree = ast.parse(text, filename=str(pipeline_path))
    except SyntaxError as exc:
        raise CodexError(f"Text2SQL pipeline is not valid Python: {exc}") from exc
    # Resolve native constructors and aliases; comments are not operator use.
    imports: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            for alias in node.names:
                imports[alias.asname or alias.name] = f"{node.module}.{alias.name}"
        elif isinstance(node, ast.Import):
            for alias in node.names:
                imports[alias.asname or alias.name.split(".")[0]] = (
                    alias.name if alias.asname else alias.name.split(".")[0]
                )

    def resolve(node: ast.AST) -> str:
        if isinstance(node, ast.Name):
            return imports.get(node.id, node.id)
        if isinstance(node, ast.Attribute):
            return resolve(node.value) + "." + node.attr
        return ""

    constructors = {resolve(node.func) for node in ast.walk(tree)
                    if isinstance(node, ast.Call)}
    required = {
        "SQLGenerator": "native SQL generation",
        "Text2SQLQuestionGenerator": "native question/evidence generation",
        "Text2SQLCorrespondenceFilter": "native correspondence validation",
    }
    native = {name.rsplit(".", 1)[-1] for name in constructors
              if name.startswith("dataflow.operators.text2sql.")}
    missing = [name for name in required if name not in native]
    execution = native & {"SQLExecutabilityFilter", "SQLExecutionFilter"}
    if not execution:
        missing.append("SQLExecutabilityFilter or SQLExecutionFilter")
    if missing:
        raise CodexError(
            "Text2SQL pipeline is not database-first synthetic; missing operators: "
            + ", ".join(missing)
        )
    target_assignments = re.findall(
        r"(?:\[['\"](?:target|output)['\"]\]|['\"](?:target|output)['\"]|\.(?:target|output)|\b(?:target|output)\b)\s*[:=]\s*([^\n]+)",
        text, flags=re.I,
    )
    if not target_assignments:
        raise CodexError("Text2SQL pipeline does not emit a target/output field")
    if all(re.search(r"(?:reference|source|gold)[_A-Za-z]*\s*", value, flags=re.I)
           for value in target_assignments):
        raise CodexError("Text2SQL target is derived only from source/reference SQL")
    # Native Text2SQL pipelines commonly expose pre/post semantic judge
    # scores.  A parser failure or a low score must fail closed; accepting
    # ``>= 0`` silently turns rejected generations into training targets and
    # causes the model to learn malformed SQL.  Keep this check narrow so
    # pipelines that use different, explicit quality gates remain valid.
    if "pre_score" in lowered and re.search(r"pre_filter[^\n]*ge\(\s*0\s*\)", lowered):
        raise CodexError("Text2SQL pre-quality gate accepts score 0")
    if "post_score" in lowered and re.search(r"post_filter[^\n]*ge\(\s*0\s*\)", lowered):
        raise CodexError("Text2SQL post-quality gate accepts score 0")
    return {
        "native_contract": "synthetic_database_to_question_schema_sql",
        "required_operators": [*required, *sorted(execution)],
        "forbidden_markers": [],
        "generation_operator": True,
        "sqlite_execution_validation": True,
    }


def validate_dataflow_agent_result(
    result: Any,
    *,
    run_dir: Path,
    trial_jsonl: Path,
    trial_rows: int,
    full_jsonl: Path | None = None,
    target: str = "",
) -> dict[str, Any]:
    """Fail closed unless the agent returned verifiable pipeline artifacts."""
    if not isinstance(result, dict):
        raise CodexError("dataflow agent did not return a JSON object")

    required = {
        "ok", "mode", "pipeline_path",
        "processed_jsonl", "trial_rows_in", "trial_rows_out",
        "full_processed_jsonl", "full_rows_in", "full_rows_out",
        "stdout_tail", "errors", "summary",
    }
    missing = sorted(required - result.keys())
    if missing:
        raise CodexError(
            "dataflow agent returned an incomplete final result; missing: "
            + ", ".join(missing)
        )
    if not isinstance(result["ok"], bool):
        raise CodexError("dataflow agent result ok must be boolean")
    if result["mode"] not in {"trial_run", "planned_only"}:
        raise CodexError(
            "dataflow agent result mode must be trial_run or planned_only"
        )
    if not isinstance(result["errors"], list) or not all(
        isinstance(item, str) for item in result["errors"]
    ):
        raise CodexError("dataflow agent result errors must be a list of strings")
    if not isinstance(result["summary"], str) or not result["summary"].strip():
        raise CodexError("dataflow agent result summary must be non-empty")

    if result["trial_rows_in"] != trial_rows:
        raise CodexError(
            "dataflow agent trial_rows_in mismatch: "
            f"reported {result['trial_rows_in']!r}, exported {trial_rows}"
        )
    pipeline_path = _resolve_agent_artifact(
        run_dir, result["pipeline_path"], name="pipeline_path"
    )
    result["pipeline_path"] = str(pipeline_path)
    # Native external Text2SQL runs must never publish a repair-form pipeline
    # or one that copies source SQL into the target.  This is checked before
    # the generic review gate so a bad candidate becomes a repair checkpoint,
    # rather than reaching the upper chunked runner.
    target_text = str(target or result.get("target") or "").lower()
    if "text2sql" in target_text:
        result["native_contract"] = audit_native_external_pipeline(pipeline_path)

    if result["mode"] == "planned_only":
        if result["ok"] or not result["errors"]:
            raise CodexError(
                "planned_only result must set ok=false and report exact blockers"
            )
        # A repair checkpoint may still contain trial artifacts produced before
        # the review gate failed.  They are useful evidence for the next Codex
        # turn, but they are not a released deliverable.  Older validation
        # rejected such a result outright, forcing needless retries and
        # obscuring the actual review blocker.  Preserve the paths under an
        # explicit diagnostic namespace and clear delivery fields so callers
        # cannot accidentally promote them.
        diagnostics: dict[str, Any] = {}
        for key in (
            "processed_jsonl", "trial_rows_out",
            "full_processed_jsonl", "full_rows_in", "full_rows_out",
        ):
            if result.get(key) is not None:
                diagnostics[key] = result[key]
                result[key] = None
        if diagnostics:
            result["diagnostic_artifacts"] = diagnostics
        return result

    if not result["ok"] or result["errors"]:
        raise CodexError("dataflow agent result must set ok=true with no errors")
    if type(result["trial_rows_out"]) is not int or result["trial_rows_out"] < 1:
        raise CodexError("dataflow agent trial_rows_out must be a positive integer")

    processed_path = _resolve_agent_artifact(
        run_dir, result["processed_jsonl"], name="processed_jsonl"
    )
    trial_audit = _audit_processed(
        processed_path,
        trial_jsonl,
        result["trial_rows_out"],
        label="trial processed_jsonl",
    )
    result["processed_jsonl"] = str(processed_path)
    result["output_audit"] = trial_audit

    if result["mode"] == "trial_run":
        review = audit_pipeline_review(pipeline_path)
        if review["decision"] != "release":
            raise CodexError(
                f"pipeline review has not passed: {review['decision']} ({review['total']}/100); "
                "repair the pipeline, rerun the trial and repeat all six independent reviews"
            )
        result["review_gate"] = review
        # The DataFlow agent only delivers the trial-verified pipeline; the
        # upper-layer starter runs the full input through the chunked runner.
        result["deliverable"] = {
            "mode": "trial_run",
            "pipeline_path": result["pipeline_path"],
            "processed_jsonl": result["processed_jsonl"],
            "trial_rows_in": result["trial_rows_in"],
            "trial_rows_out": result["trial_rows_out"],
            "full_jsonl": str(full_jsonl) if full_jsonl else None,
        }
        return result
