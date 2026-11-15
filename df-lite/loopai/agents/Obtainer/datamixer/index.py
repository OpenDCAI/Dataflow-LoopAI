"""L3 index facade; backends are selected per warehouse.

Real-model builds use ``index build --embed-base-url ... --embed-model ...``
and persist the encoder configuration. Derived flat-vector and optional FTS
indexes live below ``<root>/index/``.
"""
from __future__ import annotations

import json
import math
import sqlite3
from array import array
from concurrent.futures import ThreadPoolExecutor
from itertools import islice
from pathlib import Path

DEFAULT_EMPTY_INDEX_DIM = 256


class VectorIndex:
    """Flat float32 vector store with brute-force cosine search."""

    def __init__(self, root: Path, dim: int = DEFAULT_EMPTY_INDEX_DIM):
        self.dir = Path(root)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.vec_path = self.dir / "vectors.f32"
        self.ids_path = self.dir / "vectors.ids"
        self.dim = dim
        self._ids: list[str] = []
        self._vecs: list[array] = []
        self._pos: dict[str, int] = {}
        # NumPy is an optional acceleration layer for the legacy flat index.
        # Keep the array lazy so small/offline warehouses retain the original
        # dependency-free behavior.
        self._np_matrix = None
        self._load()

    def _load(self) -> None:
        if not self.vec_path.exists() or not self.ids_path.exists():
            return
        ids = self.ids_path.read_text().splitlines()
        raw = array("f")
        raw.frombytes(self.vec_path.read_bytes())
        # Infer the persisted dimensionality from the data so a real encoder's
        # width (e.g. bge-small = 512d) is honored instead of a stale default.
        if ids and len(raw) % len(ids) == 0:
            self.dim = len(raw) // len(ids)
        d = self.dim
        for i, sid in enumerate(ids):
            self._ids.append(sid)
            self._vecs.append(raw[i * d:(i + 1) * d])
            self._pos[sid] = i
        self._np_matrix = None

    def add(self, sample_id: str, vec: array) -> None:
        if not vec or any(not math.isfinite(v) for v in vec):
            raise ValueError("embedding must contain finite, non-empty numeric values")
        norm = math.sqrt(sum(float(v) * v for v in vec))
        if norm == 0:
            raise ValueError("embedding must have a non-zero norm")
        if self._ids and len(vec) != self.dim:
            raise ValueError(f"embedding dimension {len(vec)} differs from index dimension {self.dim}")
        vec = array("f", (v / norm for v in vec))
        # Adopt the dimensionality of the configured embedding model on first
        # write so a real encoder (e.g. bge-small = 512d) is not silently
        # dropped by a stale default dim. The flat store is single-model, so a
        # consistent non-empty dim is all that matters for cosine search.
        if not self._ids and len(vec) and len(vec) != self.dim:
            self.dim = len(vec)
        if sample_id in self._pos:
            self._vecs[self._pos[sample_id]] = vec
            self._np_matrix = None
            return
        self._pos[sample_id] = len(self._ids)
        self._ids.append(sample_id)
        self._vecs.append(vec)
        self._np_matrix = None

    def remove(self, sample_ids) -> int:
        drop = set(sample_ids)
        if not drop:
            return 0
        kept_ids, kept_vecs = [], []
        for sid, vec in zip(self._ids, self._vecs):
            if sid not in drop:
                kept_ids.append(sid)
                kept_vecs.append(vec)
        removed = len(self._ids) - len(kept_ids)
        self._ids, self._vecs = kept_ids, kept_vecs
        self._pos = {sid: i for i, sid in enumerate(self._ids)}
        self._np_matrix = None
        return removed

    def flush(self) -> None:
        buf = array("f")
        for v in self._vecs:
            buf.extend(v)
        self.vec_path.write_bytes(buf.tobytes())
        self.ids_path.write_text("\n".join(self._ids))

    def search(
        self, query_vec: array, top_k: int = 10,
        restrict: set[str] | None = None, min_sim: float = -1.0,
    ) -> list[tuple[str, float]]:
        # Semantic recall is called once per badcase.  A Python dot-product
        # over every 1024d vector makes a real 1k-query round unusable, so use
        # a contiguous NumPy matrix when available and preserve the scalar
        # implementation as a portable fallback.
        try:
            import numpy as np
            if self._np_matrix is None:
                self._np_matrix = np.asarray(self._vecs, dtype=np.float32)
                if len(self._ids):
                    norms = np.linalg.norm(self._np_matrix, axis=1, keepdims=True)
                    if not np.all(np.isfinite(self._np_matrix)) or np.any(norms == 0):
                        raise ValueError("index contains invalid embedding vectors; rebuild it")
                    self._np_matrix = self._np_matrix / norms
            if not len(self._ids):
                return []
            query = np.asarray(query_vec, dtype=np.float32)
            if query.ndim != 1 or len(query) != self.dim:
                raise ValueError(f"query embedding dimension must be {self.dim}")
            query_norm = np.linalg.norm(query)
            if not np.all(np.isfinite(query)) or query_norm == 0:
                raise ValueError("query embedding must be finite and non-zero")
            query = query / query_norm
            if restrict is None:
                positions = None
                matrix = self._np_matrix
                ids = self._ids
            else:
                positions = np.fromiter(
                    (self._pos[sid] for sid in restrict if sid in self._pos),
                    dtype=np.int64,
                )
                if not len(positions):
                    return []
                matrix = self._np_matrix[positions]
                ids = [self._ids[int(i)] for i in positions]
            scores = np.clip(matrix @ query, -1.0, 1.0)
            if min_sim > -1.0:
                keep = scores >= float(min_sim)
                if not np.any(keep):
                    return []
                scores = scores[keep]
                ids = [sid for sid, ok in zip(ids, keep.tolist()) if ok]
            k = min(int(top_k), len(scores)) if top_k else len(scores)
            if k <= 0:
                return []
            if k < len(scores):
                chosen = np.argpartition(scores, -k)[-k:]
            else:
                chosen = np.arange(len(scores))
            chosen = chosen[np.argsort(scores[chosen])[::-1]]
            return [(ids[int(i)], float(scores[int(i)])) for i in chosen]
        except ImportError:
            pass
        if len(query_vec) != self.dim:
            raise ValueError(f"query embedding dimension must be {self.dim}")
        query_norm = math.sqrt(sum(float(v) * v for v in query_vec))
        if not math.isfinite(query_norm) or query_norm == 0:
            raise ValueError("query embedding must be finite and non-zero")
        scored = []
        for sid, vec in zip(self._ids, self._vecs):
            if restrict is not None and sid not in restrict:
                continue
            norm = math.sqrt(sum(float(v) * v for v in vec))
            if len(vec) != self.dim or not math.isfinite(norm) or norm == 0:
                raise ValueError("index contains invalid embedding vectors; rebuild it")
            s = max(-1.0, min(1.0, sum(float(a) * b for a, b in zip(query_vec, vec)) / query_norm / norm))
            if s >= min_sim:
                scored.append((sid, s))
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:top_k] if top_k else scored

    def get(self, sample_id: str) -> array | None:
        i = self._pos.get(sample_id)
        return self._vecs[i] if i is not None else None

    def __len__(self) -> int:
        return len(self._ids)


class FullTextIndex:
    """SQLite FTS5 keyword index."""

    def __init__(self, root: Path):
        self.path = Path(root) / "fulltext.db"
        self.conn = sqlite3.connect(self.path)
        self.conn.execute(
            "CREATE VIRTUAL TABLE IF NOT EXISTS docs "
            "USING fts5(sample_id UNINDEXED, body)"
        )

    def add(self, sample_id: str, text: str) -> None:
        self.conn.execute("DELETE FROM docs WHERE sample_id=?", (sample_id,))
        self.conn.execute(
            "INSERT INTO docs(sample_id, body) VALUES (?,?)", (sample_id, text)
        )

    def clear(self) -> None:
        self.conn.execute("DELETE FROM docs")

    def remove(self, sample_ids) -> None:
        self.conn.executemany("DELETE FROM docs WHERE sample_id=?",
                             [(s,) for s in sample_ids])
        self.conn.commit()

    def commit(self) -> None:
        self.conn.commit()

    def search(self, query: str, top_k: int = 10,
               restrict: set[str] | None = None) -> list[tuple[str, float]]:
        # FTS5 'rank' is ascending (more negative = better); flip for a score.
        rows = self.conn.execute(
            "SELECT sample_id, rank FROM docs WHERE docs MATCH ? "
            "ORDER BY rank LIMIT ?",
            (query, top_k * 5 if restrict else top_k),
        ).fetchall()
        out = []
        for sid, rank in rows:
            if restrict is not None and sid not in restrict:
                continue
            out.append((sid, -float(rank)))
            if len(out) >= top_k:
                break
        return out

    def count(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM docs").fetchone()[0]

    def close(self) -> None:
        self.conn.commit()
        self.conn.close()


class IndexLayer:
    """Facade over the vector + full-text indexes for a warehouse."""

    def __init__(self, root: Path, query_embedder=None):
        self.dir = Path(root) / "index"
        self.dir.mkdir(parents=True, exist_ok=True)
        config_path = self.dir / "vector_config.json"
        self.vector_config = json.loads(config_path.read_text()) if config_path.exists() else {}
        if self.vector_config.get("backend") == "lancedb":
            raise ValueError("This distribution supports the flat real-embedding index; rebuild into a new warehouse.")
        else:
            self.vectors = VectorIndex(self.dir)
        # Vector-only workflows must never open or create a SQLite FTS index.
        self._fulltext = None
        # Optional callable(text) -> sequence[float] used to embed *queries* with
        # the same model that built the index (e.g. a remote bge server). When
        # None is valid for inspection/full-text-only work; semantic calls require a service.
        self.query_embedder = query_embedder
        if self.query_embedder is None and self.vector_config.get("base_url") and self.vector_config.get("model"):
            def persisted_embedder(text: str):
                from loopai.skills.ObtainerCLI.index import _openai_compatible_embeddings
                from .contam import resolve_embedding_config
                config = resolve_embedding_config(root)
                if config["model"] != self.vector_config["model"]:
                    raise ValueError("query embedding model differs from the persisted vector index; run index build to rebuild it")
                return _openai_compatible_embeddings(**config, inputs=[text])[0]
            self.query_embedder = persisted_embedder

    @property
    def fulltext(self):
        if (self.dir / "fulltext_disabled.json").exists() or self.vector_config.get("backend") == "lancedb":
            raise ValueError("full-text indexing/keyword recall is disabled in this warehouse")
        if self._fulltext is None:
            self._fulltext = FullTextIndex(self.dir)
        return self._fulltext

    def _embed_query(self, query: str) -> array:
        if self.vector_config.get("backend") == "lancedb":
            # Persisted model + query preprocessing are authoritative. Never
            # silently fall back to hashing or an incompatible caller embedder.
            return self.vectors.embed_query(query)
        if self.query_embedder is not None:
            vec = self.query_embedder(str(self.vector_config.get("query_prefix") or "") + query)
            return vec if isinstance(vec, array) else array("f", [float(v) for v in vec])
        raise ValueError("Real embedding is required for semantic recall; configure Starter and run index build")

    def rebuild(self, store, vector: bool = True, fulltext: bool = True,
                io_workers: int = 1, embedder=None, *, text_field: str = "full_content",
                batch_size: int = 64, where: str | None = None) -> dict:
        """(Re)build indexes from every sample in the catalog."""
        if self.vector_config.get("backend") == "lancedb":
            raise ValueError("use index build --backend lancedb --vector-only for this warehouse")
        if fulltext and (self.dir / "fulltext_disabled.json").exists():
            raise ValueError("full-text indexing is disabled in this warehouse")
        if io_workers < 1:
            raise ValueError("io_workers must be positive")
        if batch_size < 1:
            raise ValueError("batch_size must be positive")
        if vector and embedder is None:
            raise ValueError("Real embedding callable is required to build vector indexes")
        if vector:
            self.vectors = VectorIndex(self.dir)
            self.vectors._ids, self.vectors._vecs, self.vectors._pos = [], [], {}
        if fulltext:
            self.fulltext.clear()
        n = 0
        def load_text(row):
            try:
                content = store.get_content(row["cid"])
            except KeyError:
                return row["sample_id"], None
            if text_field == "full_content":
                text = store_text(content)
            elif text_field == "auto":
                from .contam import semantic_text
                text = semantic_text(content)
            else:
                text = content.get(text_field) if isinstance(content, dict) else None
            if not isinstance(text, str) or not text.strip():
                raise ValueError(f"sample {row['sample_id']} has no nonempty embedding text in {text_field!r}")
            return row["sample_id"], text

        rows = (row for batch in store.catalog.iter_query(where=where, batch_size=batch_size)
                for row in batch)
        # Read immutable blobs concurrently, but preserve index insertion order
        # and keep all SQLite/index writes on the coordinator thread.
        with ThreadPoolExecutor(max_workers=io_workers) as pool:
            while batch := list(islice(rows, batch_size)):
                loaded = list(pool.map(load_text, batch))
                batch_embed = None
                if vector and embedder is not None and hasattr(embedder, "batch"):
                    texts = [text for _, text in loaded if text is not None]
                    batch_embed = iter(embedder.batch(texts))
                for sid, text in loaded:
                    if text is None:
                        continue
                    if vector:
                        vector_value = next(batch_embed) if batch_embed is not None else embedder(text)
                        self.vectors.add(sid, vector_value if isinstance(vector_value, array)
                                         else array("f", [float(v) for v in vector_value]))
                    if fulltext:
                        # Rebuild cleared the table above, and catalog IDs are
                        # unique. Avoid an unindexed DELETE scan for every row.
                        self.fulltext.conn.execute(
                            "INSERT INTO docs(sample_id, body) VALUES (?,?)", (sid, text)
                        )
                    n += 1
        if vector:
            self.vectors.flush()
        if fulltext:
            self.fulltext.commit()
        return {"indexed": n, "vectors": len(self.vectors),
                "fulltext_docs": self._fulltext.count() if self._fulltext else 0}

    def semantic_recall(self, query: str, top_k: int = 10,
                        restrict: set[str] | None = None,
                        min_sim: float = -1.0) -> list[tuple[str, float]]:
        return self.vectors.search(
            self._embed_query(query), top_k=top_k, restrict=restrict,
            min_sim=min_sim,
        )

    def keyword_recall(self, query: str, top_k: int = 10,
                       restrict: set[str] | None = None) -> list[tuple[str, float]]:
        return self.fulltext.search(query, top_k=top_k, restrict=restrict)

    def remove(self, sample_ids) -> int:
        """Remove samples from both indexes (erasure). Returns vectors removed."""
        ids = list(sample_ids)
        n = self.vectors.remove(ids)
        self.vectors.flush()
        if (self.dir / "fulltext.db").exists() and not (self.dir / "fulltext_disabled.json").exists():
            self.fulltext.remove(ids)
        return n

    def stats(self) -> dict:
        return {"vectors": len(self.vectors),
                "fulltext_docs": self.fulltext.count() if (self.dir / "fulltext.db").exists()
                    and not (self.dir / "fulltext_disabled.json").exists()
                    and self.vector_config.get("backend") != "lancedb" else 0,
                "dim": self.vectors.dim,
                "backend": self.vector_config.get("backend", "legacy-flat"),
                "model": self.vector_config.get("model"),
                "state": self.vector_config.get("state"),
                "fulltext_enabled": not (self.dir / "fulltext_disabled.json").exists()
                    and self.vector_config.get("backend") != "lancedb"}

    def close(self) -> None:
        if self._fulltext is not None:
            self._fulltext.close()


def store_text(content) -> str:
    from . import utils
    return utils.extract_text(content)
