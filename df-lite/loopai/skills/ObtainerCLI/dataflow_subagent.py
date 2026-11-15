"""Durable asynchronous DataFlow trial-delivery jobs backed by Codex CLI."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shlex
import shutil
import sys
import time
import uuid
from pathlib import Path

from .acquisition_subagent import AcquisitionJobs, _cli, _lock, _provider_contract, _read
from .worker_runtime import _install_skill, _json_write, _resolve_provider, _workspace


class DataFlowJobs(AcquisitionJobs):
    """Share dispatch/mailbox/process ownership with acquisition; specialize delivery."""

    label = "DataFlow"
    tool_prefix = "dataflow"
    worker_module = __name__

    def __init__(self, root=None, workspace=None):
        workspace = Path(workspace).resolve() if workspace else _workspace()
        super().__init__(root or os.environ.get("LOOPAI_DATAFLOW_JOBS_DIR")
                         or workspace / "outputs/obtainer/dataflow_mcp_jobs", workspace)

    def _launch(self, directory, state, message):
        if state.get("attempt"):
            # Preserve rejected reviews before the same thread repairs their files.
            checkpoint = directory / "review_checkpoints" / f"attempt_{state['attempt']:03d}"
            for name in ("pipeline_review.json", "pipeline_review.md"):
                for source in directory.rglob(name):
                    relative = source.relative_to(directory)
                    if relative.parts[0] in {"codex_home", "review_checkpoints"}:
                        continue
                    target = checkpoint / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, target)
            _json_write(checkpoint / "checkpoint.json", dict(
                thread_id=state.get("thread_id"), error=state.get("error"),
                task_state=state["task_state"], attempt=state["attempt"]))
        super()._launch(directory, state, message)

    def start(self, *, warehouse: str, target: str, full_input_file: str,
              field: str = "raw_content", trial_rows: int = 20,
              expected_outputs: str = "", skeleton_path: str = "",
              model: str = "", timeout_seconds: int = 3600,
              message: str = "", request_id: str = "") -> dict:
        if not target.strip() or not field.strip():
            raise ValueError("target and field must be nonempty")
        if type(trial_rows) is not int or trial_rows < 1:
            raise ValueError("trial_rows must be a positive integer")
        if not 1 <= timeout_seconds <= 86400:
            raise ValueError("timeout_seconds must be 1..86400 (per attempt, excluding full processing)")
        lake = Path(warehouse).expanduser().resolve()
        if not (lake / "datamixer.toml").is_file():
            raise ValueError(f"LAKE_NOT_LOADED: initialize or load warehouse first: {lake}")
        source = Path(full_input_file).expanduser().resolve()
        if not source.is_file():
            raise ValueError(f"Full candidate input not found: {source}")
        skeleton = str(Path(skeleton_path).expanduser().resolve()) if skeleton_path else ""
        if skeleton and not Path(skeleton).is_file():
            raise ValueError(f"Skeleton not found: {skeleton}")
        contract = dict(warehouse=str(lake), target=target, full_input_file=str(source),
                        field=field, trial_rows=trial_rows, expected_outputs=expected_outputs,
                        skeleton_path=skeleton, model=model, timeout_seconds=timeout_seconds,
                        message=message)
        digest = hashlib.sha256(json.dumps(contract, sort_keys=True).encode()).hexdigest()
        with _lock(self.root / ".dispatch.lock"):
            key_path = self.root / ("request_" + hashlib.sha256(request_id.encode()).hexdigest() + ".json")
            if request_id and key_path.is_file():
                saved = _read(key_path)
                if saved["contract"] != digest:
                    raise ValueError("request_id already exists with different DataFlow inputs")
                return self.status(saved["job_id"])
            provider, _ = _resolve_provider(lake, model or None)
            binary = _cli(self.workspace)
            directory = self.root / uuid.uuid4().hex
            directory.mkdir(mode=0o700)
            state = dict(job_id=directory.name, created_at=time.time(), task_state="queued",
                         contract=contract, provider_contract=_provider_contract(provider),
                         cli=binary, workspace=str(self.workspace), thread_id=None,
                         history=[], attempt=0)
            with _lock(directory / ".lock"):
                self._save(directory, state)
                if request_id:
                    _json_write(key_path, dict(job_id=directory.name, contract=digest))
                self._launch(directory, state, message or "Generate and deliver the reviewed trial pipeline.")
            return self._reply(directory, state)

    def _prepare(self, directory, state, provider):
        from loopai.agents.Obtainer.datamixer import dataflow_agent as df

        contract = state["contract"]
        full = directory / "full_input.jsonl"
        trial = directory / "trial_input.jsonl"
        snapshot = directory / "input_manifest.json"
        # Snapshot only once: retries/answers never silently change the candidate set.
        if not snapshot.exists():
            source = Path(contract["full_input_file"])
            count = 0
            trial_count = 0
            digest = hashlib.sha256()
            with source.open("rb") as src, full.open("wb") as out, trial.open("wb") as sample:
                for raw in src:
                    if not raw.strip():
                        continue
                    row = json.loads(raw)
                    if not isinstance(row, dict):
                        raise ValueError(f"Candidate row {count + 1} must be a JSON object")
                    raw = raw.rstrip(b"\r\n") + b"\n"
                    out.write(raw)
                    digest.update(raw)
                    count += 1
                    if trial_count < contract["trial_rows"]:
                        sample.write(raw)
                        trial_count += 1
            if not count:
                raise ValueError("Full candidate input is empty")
            _json_write(snapshot, dict(source=str(source), full_rows=count, trial_rows=trial_count,
                                       full_sha256=digest.hexdigest(),
                                       trial_sha256=hashlib.sha256(trial.read_bytes()).hexdigest()))
        home = df.ensure_dataflow_codex_home(directory / "codex_home")
        (directory / "workspace").mkdir(exist_ok=True)
        skill_target = _install_skill(self.workspace, home, "DataFlow")

        config = (f'model_provider = "dataflow"\nmodel = {json.dumps(provider["model"])}\n'
                  'approval_policy = "never"\nsandbox_mode = "danger-full-access"\n'
                  '[features]\nmulti_agent = true\n'
                  '[model_providers.dataflow]\nname = "LoopAI DataFlow"\n'
                  f'base_url = {json.dumps(provider["base_url"])}\nenv_key = "CODEX_API_KEY"\n'
                  f'wire_api = {json.dumps(provider.get("wire_api") or "responses")}\n'
                  'supports_websockets = false\n')
        (home / "config.toml").write_text(config, encoding="utf-8")

        delivery = directory / f"attempt_{state['attempt']:03d}.delivery.json"
        instructions = f"Read {skill_target} before acting.\n\n" + df.dataflow_agents_template() + """

## MCP task contract
The outer agent controls this job through MCP. Use native spawn_agent for the
independent review dimensions; schedule within available slots and release them.
Do not create nested Codex CLI processes or MCP servers. Only generate, repair,
trial-run and review the pipeline. Do not run full-volume processing, apply to
the lake, export, train or evaluate. Production exports require verified L4;
trial delivery alone does not satisfy the full L4 gate.
If a required decision cannot be inferred, return status=needs_input with unique
question ids, question text and options, and end the turn. The outer agent will
answer and resume the same conversation. Never block on interactive stdin.
If a required benchmark or database asset is missing, use needs_input to ask
the outer agent to prepare it. Do not acquire, register or ingest it yourself.
On success, write the DataFlow delivery JSON to the exact path in the task.
The final response uses the MCP result schema (status, summary, details_path,
questions, error), not the DataFlow delivery schema. Use questions=[] except
for needs_input. Failed results must include a concrete error reason.
Keep reports and all deliverables within this run directory.
"""
        op = df.operator_llm_config_from_starter()
        operator_config = directory / "operator_config.json"
        if operator_config.is_file():
            op.update(_read(operator_config))
        else:
            _json_write(operator_config, {key: op[key] for key in ("api_url", "model_name")})
        runtime = (f"- Python: {sys.executable}\n- Warehouse: {contract['warehouse']}\n"
                   f"- CODEX_HOME: {home}\n- DataFlow operator endpoint: {op['api_url']}\n"
                   f"- DataFlow operator model: {op['model_name']} (key from DF_API_KEY)\n"
                   f"- Lake commands: {shlex.quote(sys.executable)} -m loopai.skills.ObtainerCLI.cli "
                   f"dm --root {shlex.quote(contract['warehouse'])} <command> --json\n")
        instructions = instructions.replace("<!-- runtime_environment_manifest -->", runtime)
        (home / "AGENTS.md").write_text(instructions)
        prompt = df.build_dataflow_agent_prompt(
            target=contract["target"], trial_jsonl=trial, work_dir=directory,
            field=contract["field"], expected_outputs=contract["expected_outputs"],
            operator_llm=op, full_jsonl=full, skeleton_path=contract["skeleton_path"] or None)
        prompt = prompt.replace("Return one final JSON object with:",
                                f"Write the DataFlow delivery JSON to {delivery} with:")
        return (prompt + f"\nWrite that delivery JSON only on success; return the MCP final response schema.\n"
                f"Delivery file: {delivery}. Evidence and reports must remain in {directory}.\n"
                "Return success only for mode=trial_run after the release review passes; planned_only is failed.\n"
                "Use needs_input for missing decisions; use retryable failure for failed trial/review.\n")

    def _environment(self, directory, state):
        from loopai.agents.Obtainer.datamixer.dataflow_agent import (
            dataflow_serving_environment, operator_llm_config_from_starter)
        op = _read(directory / "operator_config.json")
        base = dict(os.environ)
        base["DF_API_KEY"] = operator_llm_config_from_starter().get("api_key", "")
        for key in ("DF_API_URL", "DF_MODEL_NAME"):
            base.pop(key, None)
        base.update(DATAFLOW_OPERATOR_API_URL=op["api_url"],
                    DATAFLOW_OPERATOR_MODEL=op["model_name"])
        resolved = dataflow_serving_environment(base=base)
        return {key: resolved.get(key, "") for key in (
            "DF_API_KEY", "DATAFLOW_OPERATOR_API_URL", "DATAFLOW_OPERATOR_MODEL",
            "DF_API_URL", "DF_MODEL_NAME")}

    def _accept(self, directory, state):
        from loopai.agents.Obtainer.datamixer import dataflow_agent as df
        manifest = _read(directory / "input_manifest.json")
        for name, key in (("full_input.jsonl", "full_sha256"), ("trial_input.jsonl", "trial_sha256")):
            digest = hashlib.sha256()
            with (directory / name).open("rb") as handle:
                for block in iter(lambda: handle.read(1024 * 1024), b""):
                    digest.update(block)
            if digest.hexdigest() != manifest[key]:
                raise ValueError(f"Input snapshot changed during DataFlow execution: {name}")
        delivery = _read(directory / f"attempt_{state['attempt']:03d}.delivery.json")
        if delivery.get("mode") != "trial_run" or not delivery.get("ok"):
            raise ValueError("DataFlow success requires a released trial_run delivery")
        if any(delivery.get(key) is not None for key in ("full_processed_jsonl", "full_rows_in", "full_rows_out")):
            raise ValueError("DataFlow child must not execute the full run")
        for key in ("pipeline_path", "processed_jsonl"):
            path = Path(delivery.get(key) or "")
            path = path if path.is_absolute() else directory / path
            if not path.resolve().is_relative_to(directory):
                raise ValueError(f"{key} must remain inside the job directory")
        validated = df.validate_dataflow_agent_result(
            delivery, run_dir=directory, trial_jsonl=directory / "trial_input.jsonl",
            trial_rows=manifest["trial_rows"], full_jsonl=directory / "full_input.jsonl",
            target=state["contract"]["target"])
        pipeline = Path(validated["pipeline_path"])
        python = shlex.quote(sys.executable)
        def q(path):
            return shlex.quote(str(path))
        # The MCP delivers a reviewed pipeline only.  The outer agent owns the
        # full run and publishes its three-field result as a new L4 dataset;
        # do not route production output through apply-jsonl/tag updates.
        l4_dataset = f"dataflow_l4_{state['job_id']}"
        op = _read(directory / "operator_config.json")
        serving = (f"env -u DF_API_URL -u DF_MODEL_NAME "
                   f"DATAFLOW_OPERATOR_API_URL={q(op['api_url'])} "
                   f"DATAFLOW_OPERATOR_MODEL={q(op['model_name'])} ")
        validated["upstream"] = {
            "delivered_pipeline": True, "l4_complete": False,
            "full_input_jsonl": str(directory / "full_input.jsonl"),
            "pipeline_sha256": hashlib.sha256(pipeline.read_bytes()).hexdigest(),
            "operator_config": op,
            "chunked_run_command": (f"{serving}{python} -m loopai.agents.Obtainer.datamixer.dataflow_chunked_runner "
                f"--input {q(directory / 'full_input.jsonl')} --pipeline {q(pipeline)} "
                f"--output {q(directory / 'full_processed.jsonl')} --chunk-size 10000 --alpaca"),
            "l4_ingest_dataset": l4_dataset,
            "l4_ingest_command": (f"{python} -m loopai.skills.ObtainerCLI.cli dm "
                f"--root {q(state['contract']['warehouse'])} ingest {q(l4_dataset)} "
                f"--file {q(directory / 'full_processed.jsonl')} --quality-level L4 --stage sft "
                "--json"),
        }
        _json_write(directory / "final_report.json", validated)
        _json_write(directory / "acceptance_report.json", dict(ok=True,
                    review_gate=validated["review_gate"], output_audit=validated["output_audit"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs-dir", required=True)
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--worker", required=True)
    args = parser.parse_args()
    DataFlowJobs(args.jobs_dir, args.workspace).worker(args.worker)


if __name__ == "__main__":
    main()
