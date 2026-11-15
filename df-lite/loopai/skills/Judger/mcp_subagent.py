"""Durable Judger jobs executed by an isolated Codex CLI worker."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from loopai.mcp.workflow import WorkflowJobs
from loopai.skills.ObtainerCLI.worker_runtime import _install_skill
from loopai.skills.Judger.catalog import get_evaluator


class JudgerJobs(WorkflowJobs):
    label = "Judger"
    tool_prefix = "judger"
    skill_name = "judger"
    worker_module = __name__

    def start(self, **kwargs: Any) -> dict[str, Any]:
        evaluator = kwargs.get("evaluator")
        if evaluator:
            entry = get_evaluator(evaluator)
            config = kwargs.get("eval_config") or {}
            if not isinstance(config, dict):
                raise ValueError("eval_config must be an object")
            if entry.get("scenario") and config.get("scenario", entry["scenario"]) != entry["scenario"]:
                raise ValueError("Evaluator and configured scenario do not match")
            if entry.get("scenario"):
                kwargs["eval_config"] = {**config, "scenario": entry["scenario"]}
        return super().start(**kwargs)

    def _start_prompt(self, directory: Path, record: dict[str, Any]) -> str:
        contract = record["contract"]
        prompt = super()._start_prompt(directory, record) + (
            "\nFollow the installed Judger role skill and preserve complete evidence.\n"
            f"Workflow inputs:\n{json.dumps(contract, ensure_ascii=False, default=str)}\n"
        )
        if contract.get("evaluator"):
            entry = get_evaluator(contract["evaluator"])
            config = {**(contract.get("eval_config") or {}), "output_dir": contract["output_dir"]}
            prompt += (
                f"\nUse the registered evaluator {entry['entrypoint']} with the supplied eval_config.\n"
                "eval_config.model is the checkpoint being evaluated; the top-level model selects your Codex provider.\n"
                "Use the pinned implementation and its output_dir final_report.json; do not rebuild a substitute evaluator.\n"
                "For LiveCodeBench use official run_batch with prefix caching disabled and preserve full raw output for extraction.\n"
                "Only generate on explicitly assigned free GPUs. Supplied predictions may be scored without a GPU.\n"
                "Unknown generation provenance or diagnostic subsets must remain labelled in the report.\n"
                f"Resolved evaluator arguments: {json.dumps(config, ensure_ascii=False, default=str)}\n"
            )
        return prompt

    def _prepare(self, directory: Path, state: dict[str, Any], provider: dict[str, Any]) -> str:
        home = directory / "codex_home"
        work = directory / "workspace"
        home.mkdir(exist_ok=True)
        work.mkdir(exist_ok=True)
        config = (
            f'model_provider = "judger"\nmodel = {json.dumps(provider["model"])}\n'
            'approval_policy = "never"\nsandbox_mode = "danger-full-access"\n'
            '[features]\nmulti_agent = true\n[model_providers.judger]\n'
            'name = "LoopAI judger"\n'
            f'base_url = {json.dumps(provider["base_url"])}\n'
            'env_key = "CODEX_API_KEY"\n'
            f'wire_api = {json.dumps(provider.get("wire_api") or "responses")}\n'
            'supports_websockets = false\n'
        )
        (home / "config.toml").write_text(config, encoding="utf-8")
        target = _install_skill(self.workspace, home, "Judger")

        (home / "AGENTS.md").write_text(
            f"You are the delegated Judger agent. Read {target}.\n"
            "Use the installed Judger skill and the evaluator for the supplied benchmark.\n"
            "The outer MCP coordinator owns interaction; never wait on stdin.\n"
            "Write complete reports and return the required result JSON.\n",
            encoding="utf-8",
        )
        return self._start_prompt(directory, state)

    def _accept(self, directory: Path, state: dict[str, Any]) -> None:
        output = Path(state["contract"]["output_dir"])
        reports = list(directory.glob("final_report.json")) + list(directory.glob("*.report.json"))
        if output.is_dir():
            reports.extend(output.glob("final_report.json"))
        if not reports:
            raise ValueError("Judger acceptance failed: final_report.json artifact is missing")
        evaluator = state["contract"].get("evaluator")
        if evaluator and evaluator.startswith(("livecodebench-", "reasoning-")):
            report = output / "final_report.json"
            value = json.loads(report.read_text()) if report.is_file() else {}
            if value.get("evaluator_id") != evaluator or value.get("status") != "complete":
                raise ValueError(f"{evaluator} did not produce its complete canonical report")


def main() -> None:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs-dir", type=Path)
    parser.add_argument("--workspace", type=Path)
    parser.add_argument("--worker", required=True)
    args = parser.parse_args()
    JudgerJobs(args.jobs_dir, args.workspace).worker(args.worker)


if __name__ == "__main__":
    main()
