"""Benchmark decontamination with model-backed cosine or explicit legacy n-grams.

The CLI defaults to cosine >= 0.95 using a configured real embedding service.
Task-only views prevent schema/context or generated answers from diluting a
copied benchmark question. Registered reference vectors and credential-free
model metadata live under ``<root>/contam`` and protect later ingestion too.
Explicit legacy n-gram sets retain their existing lexical-overlap behavior.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from array import array
from dataclasses import dataclass
from pathlib import Path

_WORD = re.compile(r"[a-z0-9]+", re.UNICODE)
DEFAULT_NGRAM = 13


def _tokens(text: str) -> list[str]:
    return _WORD.findall(text.lower())


def _hash(s: str) -> int:
    return int.from_bytes(hashlib.blake2b(s.encode("utf-8"), digest_size=8).digest(),
                          "big")


def ngram_hashes(text: str, ngram: int) -> set[int]:
    toks = _tokens(text)
    if not toks:
        return set()
    if len(toks) < ngram:
        return {_hash(" ".join(toks))}
    return {_hash(" ".join(toks[i:i + ngram]))
            for i in range(len(toks) - ngram + 1)}


@dataclass
class ContamSet:
    name: str
    ngram: int
    hashes: set[int]
    threshold: float = 0.8

    def overlap(self, text: str) -> float:
        cand = ngram_hashes(text, self.ngram)
        if not cand:
            return 0.0
        hit = sum(1 for h in cand if h in self.hashes)
        return hit / len(cand)

    def matches(self, text: str, threshold: float) -> bool:
        if threshold <= 0:
            return True
        toks = _tokens(text)
        if not toks:
            return False
        if len(toks) < self.ngram:
            return _hash(" ".join(toks)) in self.hashes
        seen: set[int] = set()
        hit = 0
        # Once candidate unique n-grams exceed this bound, even hitting every
        # benchmark n-gram cannot reach the requested overlap threshold.
        max_unique_for_match = int(len(self.hashes) / threshold)
        for i in range(len(toks) - self.ngram + 1):
            h = _hash(" ".join(toks[i:i + self.ngram]))
            if h in seen:
                continue
            seen.add(h)
            if h in self.hashes:
                hit += 1
            if len(seen) > max_unique_for_match:
                return False
        return bool(seen) and (hit / len(seen)) >= threshold


def _dir(root) -> Path:
    d = Path(root) / "contam"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _default_workers() -> int:
    return max(1, min(8, os.cpu_count() or 1))


def _ngram_hash_batch(batch: list[str], ngram: int) -> tuple[int, set[int]]:
    hashes: set[int] = set()
    n_texts = 0
    for text in batch:
        if not text:
            continue
        n_texts += 1
        hashes |= ngram_hashes(text, ngram)
    return n_texts, hashes


def _iter_text_batches(texts, batch_size: int):
    batch = []
    for text in texts:
        if not text:
            continue
        batch.append(str(text))
        if len(batch) >= batch_size:
            yield batch
            batch = []
    if batch:
        yield batch


def register(root, name: str, texts, ngram: int = DEFAULT_NGRAM,
             workers: int | None = None, batch_size: int = 2048,
             benchmark_dataset: dict | None = None, method: str = "ngram",
             threshold: float | None = None, base_url: str = "", model: str = "",
             api_key: str = "") -> dict:
    from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait

    if method not in {"ngram", "semantic"}:
        raise ValueError("contamination method must be semantic or ngram")
    if not name or Path(name).name != name or name in {".", ".."}:
        raise ValueError("contamination set name must be a filename")
    threshold = validate_threshold(threshold if threshold is not None else (0.95 if method == "semantic" else 0.8))
    texts = ([view for text in texts for view in semantic_views(text)] if method == "semantic"
             else [semantic_text(text) for text in texts])
    texts = list(dict.fromkeys(text for text in texts if text.strip()))
    if not texts:
        raise ValueError("contamination reference set has no usable task text")
    d = _dir(root)
    dataset_ref = None
    if benchmark_dataset:
        dataset_id = str(benchmark_dataset.get("id") or "").strip()
        dataset_name = str(benchmark_dataset.get("name") or "").strip()
        if not dataset_id or not dataset_name:
            raise ValueError("benchmark_dataset requires non-empty id and name")
        dataset_ref = {"id": dataset_id, "name": dataset_name}
    if method == "semantic":
        from loopai.skills.ObtainerCLI.index import validate_embedding_service
        config = resolve_embedding_config(root, base_url=base_url, model=model, api_key=api_key)
        validate_embedding_service(**config)
        vectors = embed_batches(texts, embedding_client(config), batch_size=min(batch_size, 64))
        normalized_vectors(vectors)
        meta = {"name": name, "method": method, "threshold": threshold,
                "num_texts": len(texts), "dimension": len(vectors[0]),
                "base_url": config["base_url"], "model": config["model"],
                "build_batch_size": min(batch_size, 64)}
        if dataset_ref:
            meta["benchmark_dataset"] = dataset_ref
        (d / f"{name}.vectors.json").write_text(json.dumps(vectors), encoding="utf-8")
        (d / f"{name}.texts.jsonl").write_text("".join(json.dumps(t, ensure_ascii=False) + "\n" for t in texts), encoding="utf-8")
        (d / f"{name}.json").write_text(json.dumps(meta), encoding="utf-8")
        return meta
    hashes: set[int] = set()
    n_texts = 0
    workers = max(1, int(workers or 1))
    batch_size = max(1, int(batch_size or 2048))
    if workers == 1:
        for batch in _iter_text_batches(texts, batch_size):
            count, batch_hashes = _ngram_hash_batch(batch, ngram)
            n_texts += count
            hashes |= batch_hashes
    else:
        pending = set()

        def drain(done) -> None:
            nonlocal n_texts, hashes
            for fut in done:
                count, batch_hashes = fut.result()
                n_texts += count
                hashes |= batch_hashes

        with ProcessPoolExecutor(max_workers=workers) as pool:
            for batch in _iter_text_batches(texts, batch_size):
                pending.add(pool.submit(_ngram_hash_batch, batch, ngram))
                if len(pending) >= workers * 2:
                    done, pending = wait(pending, return_when=FIRST_COMPLETED)
                    drain(done)
            while pending:
                done, pending = wait(pending, return_when=FIRST_COMPLETED)
                drain(done)
    buf = array("Q", sorted(hashes))
    (d / f"{name}.ngrams").write_bytes(buf.tobytes())
    meta = {"name": name, "method": "ngram", "threshold": threshold, "ngram": ngram, "num_texts": n_texts,
            "num_ngrams": len(hashes), "build_workers": workers,
            "build_batch_size": batch_size}
    if dataset_ref:
        meta["benchmark_dataset"] = dataset_ref
    (d / f"{name}.texts.jsonl").write_text("".join(json.dumps(t, ensure_ascii=False) + "\n" for t in texts), encoding="utf-8")
    (d / f"{name}.json").write_text(json.dumps(meta))
    return meta


def list_sets(root) -> list[dict]:
    d = Path(root) / "contam"
    if not d.is_dir():
        return []
    out = []
    for j in sorted(d.glob("*.json")):
        if j.name.endswith(".vectors.json"):
            continue
        try:
            out.append(json.loads(j.read_text()))
        except (json.JSONDecodeError, OSError):
            continue
    return out


def load_set(root, name: str) -> ContamSet | SemanticContamSet:
    d = Path(root) / "contam"
    meta = json.loads((d / f"{name}.json").read_text())
    if meta.get("method") == "semantic":
        config = resolve_embedding_config(root, fallback=meta)
        if config["model"] != meta["model"]:
            raise ValueError(f"contamination set {name!r} uses a different embedding model; re-register its reference questions with contam add")
        return SemanticContamSet(name, json.loads((d / f"{name}.vectors.json").read_text()),
                                 config, float(meta.get("threshold", 0.95)))
    raw = array("Q")
    raw.frombytes((d / f"{name}.ngrams").read_bytes())
    return ContamSet(name, int(meta["ngram"]), set(raw), float(meta.get("threshold", 0.8)))


def load_sets(root, against=None) -> list[ContamSet | SemanticContamSet]:
    names = against if against else [m["name"] for m in list_sets(root)]
    return [load_set(root, n) for n in names]


def match(text, sets, threshold: float | None = None) -> tuple[bool, str]:
    """Return the first registered reference set meeting its threshold."""
    return match_batch([text], sets, threshold)[0]


def match_batch(contents, sets, threshold: float | None = None) -> list[tuple[bool, str]]:
    if threshold is not None:
        validate_threshold(threshold)
    results = [(False, "") for _ in contents]
    for cs in sets:
        remaining = [i for i, result in enumerate(results) if not result[0]]
        if not remaining:
            break
        if isinstance(cs, SemanticContamSet):
            views = [semantic_views(contents[i]) for i in remaining]
            flat_hits = iter(cs.match_many([text for group in views for text in group], threshold))
            hits = [any([next(flat_hits) for _ in group]) for group in views]
        else:
            from .utils import extract_text
            hits = [cs.matches(extract_text(contents[i]) if not isinstance(contents[i], str) else contents[i],
                               cs.threshold if threshold is None else threshold) for i in remaining]
        for i, hit in zip(remaining, hits):
            if hit:
                results[i] = (True, cs.name)
    return results


def validate_threshold(value: float) -> float:
    import math
    value = float(value)
    if not math.isfinite(value) or not 0 < value <= 1:
        raise ValueError("contamination threshold must be finite and in (0, 1]")
    return value


def semantic_text(content) -> str:
    """The task being solved; answer text must never dilute leakage detection."""
    views = semantic_views(content)
    return views[0] if views else ""


def semantic_views(content) -> list[str]:
    """Task-only views; match a question even when schema/context is verbose."""
    if isinstance(content, str):
        # Text2SQL prompts often embed the task after a long DDL block.
        # Embed that task separately so tokenizer truncation cannot hide it.
        question = re.search(
            r"(?ims)^\s*Question:\s*(.*?)(?=^\s*Evidence:|\Z)", content
        )
        views = [question.group(1).strip()] if question and question.group(1).strip() else []
        if content.strip():
            views.append(content.strip())
        return list(dict.fromkeys(views))
    if not isinstance(content, dict):
        return []
    if isinstance(content.get("content"), dict):
        nested = semantic_views(content["content"])
        if nested:
            return nested
    views = []
    for key in ("canonical_problem", "question", "problem", "instruction", "prompt"):
        if isinstance(content.get(key), str) and content[key].strip():
            views.extend(semantic_views(content[key]))
    if isinstance(content.get("instruction"), str) and isinstance(content.get("input"), str) and content["input"].strip():
        views.append(content["instruction"].strip() + "\n" + content["input"].strip())
    messages = content.get("messages") or content.get("conversations")
    if isinstance(messages, list):
        views.extend(str(m.get("content") or m.get("value") or "").strip() for m in messages
                     if isinstance(m, dict) and (m.get("role") or m.get("from")) in {"user", "human"})
    if not views:
        views.extend(content[key].strip() for key in ("text", "raw_content")
                     if isinstance(content.get(key), str) and content[key].strip())
    return list(dict.fromkeys(view for view in views if view))


def resolve_embedding_config(root, *, base_url: str = "", model: str = "", api_key: str = "",
                             fallback: dict | None = None) -> dict:
    """Explicit overrides, then live Starter defaults, then legacy lake metadata.

    Persisted endpoint/model describe existing vectors; they must not pin a
    Starter-managed service to an address or credential after it is changed.
    ``fallback`` supplies provenance for a registered contamination set.
    """
    from loopai.schema.model_pool import load_starter_system_config_sync, normalize_v1_base_url, resolve_secret
    from loopai.skills.ObtainerCLI.worker_runtime import _workspace
    root = Path(root).resolve()
    config_path = root / "index" / "vector_config.json"
    index_config = fallback if fallback is not None else (json.loads(config_path.read_text()) if config_path.is_file() else {})
    system = load_starter_system_config_sync(workspace=_workspace(), prefer_db=True)
    model_config = system.get("model")
    starter = model_config.get("embedding") if isinstance(model_config, dict) else None
    if starter is not None and not isinstance(starter, dict):
        raise ValueError("Starter system.model.embedding must be a mapping")
    defaults = starter if starter is not None else {
        "base_url": index_config.get("base_url") or "",
        "model": index_config.get("model") or "",
    }
    result = {
        "base_url": base_url or os.getenv("OBTAINERCLI_EMBED_BASE_URL", "") or defaults.get("base_url") or "",
        "model": model or os.getenv("OBTAINERCLI_EMBED_MODEL_NAME", "") or defaults.get("model") or "",
        "api_key": resolve_secret(api_key or os.getenv("OBTAINERCLI_EMBED_API_KEY", "") or defaults.get("api_key") or ""),
    }
    if not result["base_url"] or not result["model"]:
        raise ValueError("real embedding needs endpoint/model; configure Starter system.model.embedding or --embed-base-url/--embed-model")
    result["base_url"] = normalize_v1_base_url(result["base_url"])
    return result


def embedding_client(config):
    from loopai.skills.ObtainerCLI.index import _openai_compatible_embeddings
    return lambda texts: _openai_compatible_embeddings(**config, inputs=texts)


def embed_batches(texts, embedder, batch_size=64):
    result = []
    for offset in range(0, len(texts), max(1, batch_size)):
        batch = texts[offset:offset + max(1, batch_size)]
        vectors = embedder(batch)
        if len(vectors) != len(batch):
            raise ValueError("embedding count differs from task text count")
        result.extend(vectors)
    return result


def normalized_vectors(vectors):
    import numpy as np
    matrix = np.asarray(vectors, dtype=np.float64)
    if matrix.ndim != 2 or not matrix.shape[1] or not np.isfinite(matrix).all():
        raise ValueError("semantic embedding vectors must be finite and have a consistent nonempty dimension")
    norms = np.linalg.norm(matrix, axis=1)
    if np.any(norms <= 0):
        raise ValueError("semantic embedding vectors must have nonzero norm")
    return matrix / norms[:, None]


def _semantic_vector_matches(candidate_vectors, reference_vectors, threshold):
    import numpy as np
    threshold = validate_threshold(threshold)
    candidates = normalized_vectors(candidate_vectors)
    references = normalized_vectors(reference_vectors)
    if candidates.shape[1] != references.shape[1]:
        raise ValueError("candidate/reference embedding dimensions differ")
    results = []
    # Bound the temporary similarity matrix for large reference collections.
    for start in range(0, len(candidates), 128):
        block = candidates[start:start + 128]
        best = np.full(len(block), -np.inf)
        indices = np.zeros(len(block), dtype=np.int64)
        for offset in range(0, len(references), 4096):
            scores = block @ references[offset:offset + 4096].T
            local = np.argmax(scores, axis=1)
            values = scores[np.arange(len(block)), local]
            better = values > best
            indices[better] = local[better] + offset
            best[better] = values[better]
        results.extend({"similarity": float(score), "reference_index": int(index)}
                       if score >= threshold else None for score, index in zip(best, indices))
    return results


def semantic_matches(candidate_texts, reference_texts, embedder, threshold=0.95):
    validate_threshold(threshold)
    if not candidate_texts or not reference_texts:
        return [None for _ in candidate_texts]
    vectors = embed_batches(list(reference_texts) + list(candidate_texts), embedder)
    return _semantic_vector_matches(vectors[len(reference_texts):], vectors[:len(reference_texts)], threshold)


def semantic_references(root, names=None) -> list[str]:
    texts = []
    for meta in list_sets(root):
        if names and meta["name"] not in names:
            continue
        path = Path(root) / "contam" / (meta["name"] + ".texts.jsonl")
        if not path.is_file():
            raise ValueError(f"contamination set {meta['name']!r} lacks semantic reference text; re-register its original benchmark file")
        texts.extend(json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip())
    return list(dict.fromkeys(texts))


@dataclass
class SemanticContamSet:
    name: str
    vectors: list
    config: dict
    threshold: float = 0.95

    def match_many(self, texts, threshold=None):
        threshold = self.threshold if threshold is None else validate_threshold(threshold)
        nonempty = list(dict.fromkeys(text for text in texts if text))
        vectors = embed_batches(nonempty, embedding_client(self.config))
        by_text = dict(zip(nonempty, vectors))
        positions = [i for i, text in enumerate(texts) if text]
        hits = [False] * len(texts)
        if positions:
            matched = _semantic_vector_matches([by_text[texts[i]] for i in positions], self.vectors, threshold)
            for i, result in zip(positions, matched):
                hits[i] = result is not None
        return hits

    def matches(self, text, threshold=None):
        return self.match_many([semantic_text(text)], threshold)[0]
