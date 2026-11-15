"""The five current Codex CLI agents on one stdio or HTTP MCP connection."""
from __future__ import annotations
import argparse
from pathlib import Path
from mcp.server.fastmcp import FastMCP

def create_server(jobs_dir=None, workspace=None, *, host="127.0.0.1", port=8765):
    from .acquisition import create_server as acquisition
    from .dataflow import create_server as dataflow
    from .analyzer import create_server as analyzer
    from .judger import create_server as judger
    from .trainer import create_server as trainer
    from loopai.skills.ObtainerCLI.acquisition_subagent import AcquisitionJobs
    from loopai.skills.ObtainerCLI.dataflow_subagent import DataFlowJobs
    from loopai.skills.Analyzer.mcp_subagent import AnalyzerJobs
    from loopai.skills.Judger.mcp_subagent import JudgerJobs
    from loopai.skills.Trainer.mcp_subagent import TrainerJobs
    server = FastMCP("df-lite", host=host, port=port)
    for name, factory, jobs in [("acquisition", acquisition, AcquisitionJobs), ("dataflow", dataflow, DataFlowJobs), ("analyzer", analyzer, AnalyzerJobs), ("judger", judger, JudgerJobs), ("trainer", trainer, TrainerJobs)]:
        root = Path(jobs_dir).expanduser().resolve() / name if jobs_dir else None
        factory(jobs(root, workspace), server=server)
    return server

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs-dir", type=Path)
    parser.add_argument("--workspace", type=Path)
    parser.add_argument("--transport", choices=["stdio", "streamable-http"], default="stdio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    create_server(args.jobs_dir, args.workspace, host=args.host, port=args.port).run(transport=args.transport)

if __name__ == "__main__":
    main()
