"""Durable Analyzer jobs executed by an isolated Codex CLI worker."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from loopai.mcp.workflow import WorkflowJobs
from loopai.skills.ObtainerCLI.worker_runtime import _install_skill


class AnalyzerJobs(WorkflowJobs):
    label = "Analyzer"
    tool_prefix = "analyzer"
    skill_name = "analyzer"
    worker_module = __name__

    def _start_prompt(self, directory: Path, record: dict[str, Any]) -> str:
        contract = record["contract"]
        return super()._start_prompt(directory, record) + (
            "\nFollow the installed Analyzer role skill and preserve complete evidence.\n"
            f"Workflow inputs:\n{json.dumps(contract, ensure_ascii=False, default=str)}\n"
        )

    def _prepare(self, directory: Path, state: dict[str, Any], provider: dict[str, Any]) -> str:
        home = directory / "codex_home"
        work = directory / "workspace"
        home.mkdir(exist_ok=True)
        work.mkdir(exist_ok=True)
        config = (
            f'model_provider = "analyzer"\nmodel = {json.dumps(provider["model"])}\n'
            'approval_policy = "never"\nsandbox_mode = "danger-full-access"\n'
            '[features]\nmulti_agent = true\n[model_providers.analyzer]\n'
            'name = "LoopAI analyzer"\n'
            f'base_url = {json.dumps(provider["base_url"])}\n'
            'env_key = "CODEX_API_KEY"\n'
            f'wire_api = {json.dumps(provider.get("wire_api") or "responses")}\n'
            'supports_websockets = false\n'
        )
        (home / "config.toml").write_text(config, encoding="utf-8")
        target = _install_skill(self.workspace, home, "Analyzer")

        (home / "AGENTS.md").write_text(
            f"You are the delegated Analyzer agent. Read {target}.\n"
            "Use the installed Analyzer skill to analyze the supplied artifacts.\n"
            "The outer MCP coordinator owns interaction; never wait on stdin.\n"
            "Write a complete report and return the required result JSON.\n",
            encoding="utf-8",
        )
        return self._start_prompt(directory, state)

    def _accept(self, directory: Path, state: dict[str, Any]) -> None:
        output = Path(state["contract"]["output_dir"])
        reports = list(directory.glob("final_report*.json")) + list(directory.glob("*.report.json"))
        if output.is_dir():
            reports.extend(output.glob("final_report*.json"))
            reports.extend(output.glob("**/final_report*.json"))
        if not reports:
            raise ValueError("Analyzer acceptance failed: final_report.json artifact is missing")

def main() -> None:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs-dir", type=Path)
    parser.add_argument("--workspace", type=Path)
    parser.add_argument("--worker", required=True)
    args = parser.parse_args()
    AnalyzerJobs(args.jobs_dir, args.workspace).worker(args.worker)


if __name__ == "__main__":
    main()
