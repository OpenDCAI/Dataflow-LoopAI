from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path


def _openai_compatible_embeddings(
    *,
    base_url: str,
    api_key: str,
    model: str,
    inputs: list[str],
) -> list[list[float]]:
    endpoint = base_url.rstrip("/") + "/embeddings"
    payload = json.dumps({"model": model, "input": inputs}).encode("utf-8")
    headers = {"content-type": "application/json"}
    if api_key:
        headers["authorization"] = f"Bearer {api_key}"
    request = urllib.request.Request(endpoint, data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Embedding API HTTP {exc.code}: {detail}") from exc
    data = body.get("data", [])
    vectors = [item.get("embedding", []) for item in sorted(data, key=lambda item: item.get("index", 0))]
    if len(vectors) != len(inputs):
        raise RuntimeError(f"Embedding API returned {len(vectors)} vectors for {len(inputs)} inputs")
    return vectors


def validate_embedding_service(*, base_url: str, model: str, api_key: str = "") -> dict:
    """Verify that an OpenAI-compatible endpoint advertises the requested model.

    This is intentionally a capability check. It prevents a chat model endpoint
    from being silently used as an embedding service and leaves recovery to the
    caller when the configured service is unavailable.
    """
    if not base_url or not model:
        raise ValueError("real embedding requires both --embed-base-url and --embed-model")
    request = urllib.request.Request(base_url.rstrip("/") + "/models", method="GET")
    if api_key:
        request.add_header("authorization", f"Bearer {api_key}")
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        raise RuntimeError(f"embedding service capability check failed: {exc}") from exc
    advertised = [str(item.get("id") or "") for item in payload.get("data", []) if isinstance(item, dict)]
    if model not in advertised:
        raise ValueError(f"embedding model {model!r} is not advertised by {base_url}: {advertised}")
    return {"base_url": base_url.rstrip("/"), "model": model, "advertised_models": advertised}
