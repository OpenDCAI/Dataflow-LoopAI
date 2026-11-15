"""Standalone LLaMA-Factory entry with Qwen3 checks in every torchrun rank.

Executed by path in the training environment, without importing LoopAI's agent
dependencies. LLaMA-Factory retains ownership of distributed launch settings.
"""
from __future__ import annotations

import sys

from qwen_sft import install_qwen3_sft_checks


def main() -> None:
    install_qwen3_sft_checks()
    if len(sys.argv) > 1 and sys.argv[1] == "train":
        from llamafactory import launcher

        # LF uses its own __file__ as the torchrun entry. Re-enter this file so
        # runtime checks are installed in child ranks as well as single GPU runs.
        launcher.__file__ = __file__
        launcher.launch()
    else:
        from llamafactory.train.tuner import run_exp

        run_exp()


if __name__ == "__main__":
    main()
