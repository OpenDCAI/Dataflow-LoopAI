"""Integration checks for the isolated skill distribution."""
import asyncio
import hashlib
import json
import math
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import yaml


def test_model_pool_file_secret_preserves_reference(tmp_path):
    from loopai.schema.model_pool import (
        ModelPoolEntry, StarterModelPool, _normalize_loaded_system_config, resolve_secret,
    )
    secret_file = tmp_path / "api.key"
    secret_file.write_text("  test-secret\n")
    reference = f"file:{secret_file}"
    raw = {"name": "teacher", "model_name": "qwen3-32b", "api_key": reference}
    entry = ModelPoolEntry.from_raw(raw)
    assert entry.resolved_api_key() == "test-secret"
    assert entry.public_dict()["api_key"] == reference
    assert entry.config_dict()["api_key"] == reference
    system = _normalize_loaded_system_config({"model": {"pool": [raw]}})
    restored = StarterModelPool(system).get_entry_by_name("teacher")
    assert restored.api_key == reference
    secret_file.write_text("rotated-secret\n")
    assert restored.resolved_api_key() == "rotated-secret"
    secret_file.unlink()
    with pytest.raises(FileNotFoundError):
        resolve_secret(reference)


def test_only_five_worker_families_registered(tmp_path):
    from loopai.mcp.server import create_server
    server = create_server(tmp_path / "jobs")

    async def check():
        names = {tool.name for tool in await server.list_tools()}
        expected = {
            f"{role}_{action}"
            for role in ("acquisition", "dataflow", "analyzer", "judger", "trainer")
            for action in ("start", "status", "respond", "cancel", "retry")
        }
        expected.update({"analyzer_events", "judger_events", "trainer_events", "trainer_analyze", "trainer_presets", "judger_evaluators"})
        assert names == expected
        result = await server.call_tool("trainer_status", {"job_id": "absent"})
        assert result.isError
        assert result.structuredContent["error"]["reason"]
        assert Path(result.structuredContent["details_path"]).is_file()

    asyncio.run(check())


def test_unified_stdio_protocol(tmp_path):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def check():
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "loopai.mcp.server", "--jobs-dir", str(tmp_path / "jobs")],
            env=dict(os.environ),
        )
        async with stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                listed = await session.list_tools()
                assert len(listed.tools) == 31
                result = await session.call_tool("analyzer_status", {"job_id": "absent"})
                assert result.isError
                assert result.structuredContent["status"] == "failed"
                assert Path(result.structuredContent["details_path"]).is_file()

    asyncio.run(check())


def test_semantic_index_does_not_fall_back_to_hashing(tmp_path):
    from loopai.agents.Obtainer.datamixer import DataStore
    store = DataStore.init(tmp_path / "warehouse")
    try:
        with pytest.raises(ValueError, match="Real embedding"):
            store.index.semantic_recall("a question")
        with pytest.raises(ValueError, match="Real embedding"):
            store.index.rebuild(store)
    finally:
        store.close()


def test_optional_pipeline_serving_still_rejects_partial_configuration():
    from loopai.agents.Obtainer.datamixer.dataflow_agent import dataflow_serving_environment
    with pytest.raises(RuntimeError, match="must be set together"):
        dataflow_serving_environment(base={"DATAFLOW_OPERATOR_API_URL": "http://example/v1"},
                                     required=False)


def test_prepare_preserves_template_without_starting_training(tmp_path, monkeypatch):
    from loopai.skills import Trainer
    from loopai.skills.Trainer import nodes

    config = tmp_path / "starter.yaml"
    config.write_text('{"system": {"model": {}}}')
    monkeypatch.setenv("STARTER_CONFIG", str(config))
    monkeypatch.delenv("TASK_ID", raising=False)
    monkeypatch.delenv("DB_PATH", raising=False)
    data = tmp_path / "train.jsonl"
    data.write_text(json.dumps(dict(instruction="Question", input="", output="Answer")) + "\n")
    template = tmp_path / "chosen.yaml"
    template.write_text("finetuning_type: lora\nlearning_rate: 0.000023\nnum_train_epochs: 2.5\ntemplate: qwen\ncutoff_len: 4096\n")

    def forbidden(*args, **kwargs):
        pytest.fail("prepare or invalid digest started training")

    monkeypatch.setattr(nodes, "training_execution_node", forbidden)
    state = {"trainer": {
        "train_framework": "llamafactory", "train_stage": "sft",
        "train_input_dataset_path": str(data), "train_input_model_name": "/models/example",
        "train_input_task_description": "SFT", "train_input_config_template_path": str(template),
        "llamafactory_dir": str(tmp_path),
    }}
    prepared = Trainer.prepare(state=state, thread_id="round1", output_dir=str(tmp_path))
    metadata = prepared["trainer"]["trainer_result"]["data"]
    actual = yaml.safe_load(metadata["config_yaml"])
    assert actual["finetuning_type"] == "lora"
    assert actual["learning_rate"] == 0.000023
    assert actual["num_train_epochs"] == 2.5
    assert actual["cutoff_len"] == 4096
    assert metadata["config_sha256"] == hashlib.sha256(metadata["config_yaml"].encode()).hexdigest()
    Path(metadata["config_path"]).write_text("changed: true\n")
    with pytest.raises(ValueError, match="changed after approval"):
        Trainer.run_prepared(metadata["config_path"], metadata["config_sha256"],
                             state=state, thread_id="round1", output_dir=str(tmp_path),
                             version_id=metadata["trainer_version_id"])


def test_approved_yaml_is_snapshotted(tmp_path):
    from loopai.skills.Trainer.nodes.training_execution_node import _materialize_training_config
    source = tmp_path / "approved.yaml"
    approved = "model_name_or_path: /models/approved\nlearning_rate: 0.00001\n"
    state = {"_trainer_approved_config_yaml": approved,
             "_trainer_approved_config_sha256": hashlib.sha256(approved.encode()).hexdigest()}
    source.write_text("model_name_or_path: /models/changed\n")
    target = tmp_path / "worker" / "config.yaml"
    _materialize_training_config(str(source), str(target), state)
    assert target.read_text() == approved


def test_cli_real_http_path_filters_near_duplicates_and_exports_l4(tmp_path):
    """HTTP fixture tests transport/math, not the quality of a real BGE model."""
    seen = []

    class Embeddings(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, payload):
            body = json.dumps(payload).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            assert self.path == "/v1/models"
            self.send({"data": [{"id": "test-bge"}]})

        def do_POST(self):
            assert self.path == "/v1/embeddings"
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append(request)

            def vector(text):
                if "benchmark question" in text:
                    return [1, 0]
                if "near duplicate" in text:
                    return [0.96, math.sqrt(1 - 0.96**2)]
                return [0, 1]

            self.send({"data": [{"index": i, "embedding": vector(text)}
                                for i, text in enumerate(request["input"])]})

    server = ThreadingHTTPServer(("127.0.0.1", 0), Embeddings)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    starter = tmp_path / "starter.yaml"
    starter.write_text(yaml.safe_dump({"system": {"model": {"embedding": {
        "base_url": f"http://127.0.0.1:{server.server_port}/v1", "model": "test-bge"}}}}))
    env = {key: value for key, value in os.environ.items()
           if key not in {"DB_PATH", "OBTAINERCLI_EMBED_BASE_URL", "OBTAINERCLI_EMBED_MODEL_NAME", "OBTAINERCLI_EMBED_API_KEY"}}
    env["STARTER_CONFIG"] = str(starter)
    root = tmp_path / "warehouse"

    def dm(*args):
        proc = subprocess.run([sys.executable, "-m", "loopai.skills.ObtainerCLI.cli", "dm",
                               "--root", str(root), *map(str, args), "--json"],
                              env=env, text=True, capture_output=True, timeout=30)
        assert proc.returncode == 0, proc.stdout + proc.stderr
        return json.loads(proc.stdout)

    try:
        dm("init", root)
        source = tmp_path / "source.jsonl"
        source.write_text("".join(json.dumps(dict(instruction=q, input="", output="answer")) + "\n"
                                  for q in ("benchmark question", "near duplicate", "distinct question")))
        dm("ingest", "source", "--file", source, "--quality-level", "L3", "--stage", "sft")
        dm("index", "build")
        badcases = tmp_path / "badcases.jsonl"
        badcases.write_text('{"question": "benchmark question"}\n')
        candidates = tmp_path / "candidates.jsonl"
        dm("recall-badcases", "--from", badcases, "--out", candidates, "--limit", "10")
        content = candidates.read_text()
        assert "distinct question" in content
        assert "near duplicate" not in content
        assert "benchmark question" not in content
        assert seen and all(request["model"] == "test-bge" for request in seen)

        final = tmp_path / "final.jsonl"
        final.write_text('{"instruction":"distinct question","input":"","output":"improved"}\n')
        dm("ingest", "result", "--file", final, "--quality-level", "L4", "--stage", "sft")
        recipe = tmp_path / "recipe.yaml"
        recipe.write_text(yaml.safe_dump({"recipe": {"name": "demo", "stage": "sft", "total_samples": 1,
            "buckets": [{"name": "processed", "weight": 1, "filter": "quality_level='L4'"}]}}))
        dm("recipe", "validate", recipe)
        dm("recipe", "plan", recipe)
        dm("recipe", "preview", recipe)
        exported = dm("recipe", "export", recipe, "--out", tmp_path / "export", "--snapshot")
        assert exported["selected_samples"] == 1
        assert exported["snapshot_id"]
        output = json.loads(next((tmp_path / "export").glob("part-*.jsonl")).read_text())
        assert output == dict(instruction="distinct question", input="", output="improved")
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
