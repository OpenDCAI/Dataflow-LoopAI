from pathlib import Path
from setuptools import find_packages, setup

root = Path(__file__).parent
# Install source skills as package resources, retaining the same workspace layout.
setup(
    name="df-lite", version="0.1.0", python_requires=">=3.11",
    packages=find_packages(), include_package_data=True,
    package_data={"loopai": [str(p.relative_to(root / "loopai")) for p in (root / "loopai").rglob("*") if p.is_file() and p.suffix not in {".py", ".pyc"}],
                  "docs": ["*.md"],
                  "skills": [str(p.relative_to(root / "skills")) for p in (root / "skills").rglob("*") if p.is_file() and p.suffix != ".pyc"]},
    install_requires=["mcp>=1.12,<2", "PyYAML>=6", "numpy>=1.26", "colorlog>=6"],
    extras_require={"acquisition": ["huggingface-hub>=0.25", "datasets>=3"],
                    "dataflow": ["open-dataflow==1.0.10"],
                    "text2sql": ["open-dataflow==1.0.10", "sqlglot==30.17.0",
                                 "pandas==2.3.3", "transformers==4.57.1"],
                    "grpo-data": ["pyarrow>=15"],
                    "livecodebench": ["vllm==0.10.2", "transformers==4.57.1", "datasets>=3",
                                      "pandas==2.3.3", "pyarrow>=15", "pebble==5.1.3", "anthropic==0.40.0"],
                    "test": ["pytest>=8"]},
    entry_points={"console_scripts": [
        "df-lite-mcp=loopai.mcp.server:main",
        "loopai-obtainercli=loopai.skills.ObtainerCLI.cli:main",
        *[f"loopai-{name}-mcp=loopai.mcp.{name}:main" for name in ("acquisition", "dataflow", "analyzer", "judger", "trainer")],
    ]},
)
