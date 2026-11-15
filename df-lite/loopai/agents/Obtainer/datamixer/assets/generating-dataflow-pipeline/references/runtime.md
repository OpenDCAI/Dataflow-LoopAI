# Native pipeline runtime

[Return to skill](../SKILL.md)

Use the Python interpreter and serving configuration supplied in the task's
runtime manifest. The catalog is generated from the bundled DataFlow source
snapshot; the running package may differ. Verify only the selected imports and
signatures before execution. Heavy operators may need optional dependencies,
model files, GPU resources, database connections, or an initialized retriever.

## Storage and serving

```python
import os
from dataflow.serving import APILLMServing_request
from dataflow.utils.storage import FileStorage

storage = FileStorage(
    first_entry_file_name=os.environ["DATAFLOW_INPUT"],
    cache_path=os.environ["DATAFLOW_CACHE_DIR"],
    file_name_prefix=os.environ["DATAFLOW_PREFIX"],
    cache_type="jsonl",
)
llm = APILLMServing_request(
    api_url=os.environ["DATAFLOW_OPERATOR_API_URL"],
    key_name_of_api_key="DF_API_KEY",
    model_name=os.environ["DATAFLOW_OPERATOR_MODEL"],
    max_workers=10,
    read_timeout=float(os.environ.get("DATAFLOW_OPERATOR_READ_TIMEOUT", "300")),
)
```

The parent agent sets these variables for trial/chunked runs. In a standalone
script, use the supplied sample path and explicitly configured cache/prefix.
Planning and operator models resolve separately; explicit configuration may select the same model.

Follow `__init__` (storage, serving, operators) → `forward` (dependency-ordered
`run` calls) → main entry point. Use `await` for asynchronous operators.
`FileStorage.step()` supplies the next storage checkpoint; a return value from
`operator.run()` is often a column name or metadata, not the output DataFrame.
Read the actual written JSONL to establish counts and field/content fidelity.

Implement DAG splits and joins explicitly using branch storage. Record branch
counts and revalidate recovered records. Operators may rewrite fields or generate
new rows; merge actual outputs in their deterministic pipeline order. No fixed
child-ID or lineage-column schema is required.

## Maintaining the catalog

Run the packaged generator against a DataFlow package source directory:

```bash
python scripts/build_operator_catalog.py --source /path/to/dataflow
python scripts/build_operator_catalog.py --source /path/to/dataflow --check
```

The generator parses AST without importing DataFlow or executing its modules.
It discovers registered classes, resolves same-module inherited methods,
extracts literal source descriptions and signatures, and writes the three-level
references. `references/operators/catalog.json` records coverage and source
hashes for offline checking; it is maintenance metadata and should not be loaded
wholesale during operator selection. Rebuild after a DataFlow source update.
Descriptions copied from `get_desc` can contain outdated defaults; the extracted
signatures take precedence. Runtime side effects and row counts still require
a real trial of selected operators.
