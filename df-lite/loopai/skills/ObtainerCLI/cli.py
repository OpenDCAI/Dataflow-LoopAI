"""Deterministic DataMixer commands; agents are dispatched through MCP."""
from __future__ import annotations
import sys
from loopai.agents.Obtainer.datamixer.cli import main as datamixer_main

def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] != "dm":
        raise SystemExit("usage: loopai-obtainercli dm --root <warehouse> <command> [--json]")
    return datamixer_main(args[1:])

if __name__ == "__main__":
    raise SystemExit(main())
