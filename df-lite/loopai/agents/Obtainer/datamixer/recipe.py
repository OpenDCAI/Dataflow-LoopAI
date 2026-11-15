"""Recipe recall, sampling & export engine (L5) -- the core differentiator.

A *recipe* is a versionable, replayable data-mix configuration (see
``examples/recipe.yaml``). The engine:

1. parses the recipe and compiles each bucket's filter to a catalog query,
2. recalls candidate samples per bucket,
3. balances the mix to a token / sample budget under a sampling strategy,
4. materializes content from the store and exports a training-ready package,
5. records a manifest with the recipe fingerprint for reproducibility/lineage.

The same engine serves pretrain / SFT / preference / agent stages -- only the
schema and the export shape differ.
"""
from __future__ import annotations

import io
import copy
import random
import re
import tarfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import yaml

from . import catalog, schema, utils
from .store import DataStore

VALID_STRATEGIES = {"weighted_token", "weighted_sample", "temperature", "epoch_repeat"}
VALID_FORMATS = {"jsonl"}


# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------

@dataclass
class QualityTier:
    min: float          # inclusive lower bound on the quality column
    weight: float       # share of the bucket's budget drawn from this tier
    label: str = ""


@dataclass
class Bucket:
    name: str
    weight: float
    filter: str = ""
    semantic_query: str = ""     # optional L3 semantic recall within the filter
    keyword: str = ""            # optional FTS5 keyword recall within the filter
    top_k: int = 0               # 0 => unlimited
    min_sim: float = -1.0        # cosine threshold for semantic recall
    # quality-graded recall
    quality_column: str = "quality_score"
    min_quality: float | None = None      # hard floor folded into the filter
    quality_grade: bool = False           # draw best-quality-first
    quality_tiers: list = field(default_factory=list)  # [QualityTier, ...]




class ExportSchemaError(ValueError):
    """Structured export-schema diagnostic for agents to repair recipe YAML."""

    def __init__(self, diagnostic: dict):
        self.diagnostic = diagnostic
        super().__init__(str(diagnostic.get("message") or diagnostic.get("code") or "export schema error"))


class ExportQualityError(ValueError):
    """Structured source-quality diagnostic that blocks materialization."""

    def __init__(self, diagnostic: dict):
        self.diagnostic = diagnostic
        super().__init__(str(diagnostic.get("message") or diagnostic.get("code") or "export quality error"))


@dataclass
class Recipe:
    name: str
    stage: str | None = None
    total_tokens: float | None = None
    total_samples: int | None = None
    buckets: list[Bucket] = field(default_factory=list)
    dedup_across_buckets: bool = True
    strategy: str = "weighted_token"
    temperature: float = 1.0
    max_repeat: int = 1
    seed: int = 42
    apply_stage_filter: bool = True
    tokenizer: str | None = None      # which tokenizer the token budget is in
    split: dict | None = None         # train/val/test ratios, e.g. {train:.98,...}
    export_format: str = "jsonl"
    shard_size: str = "256MB"
    shuffle: bool = True
    raw: dict = field(default_factory=dict)

    @property
    def fingerprint(self) -> str:
        return utils.fingerprint(self.raw)


def load_recipe(path: str) -> Recipe:
    with open(path, "r", encoding="utf-8") as fh:
        doc = yaml.safe_load(fh)
    return parse_recipe(doc)


def parse_recipe(doc: dict) -> Recipe:
    r = doc.get("recipe", doc)
    raw = copy.deepcopy(doc)
    raw_recipe = raw.setdefault("recipe", raw) if "recipe" in doc else raw
    sampling = r.get("sampling", {}) or {}
    export = r.get("export", {}) or {}
    strategy = sampling.get("strategy", "weighted_token")
    if strategy not in VALID_STRATEGIES:
        raise ValueError(f"invalid strategy {strategy!r}; choose {VALID_STRATEGIES}")
    fmt = export.get("format", "jsonl")
    if fmt not in VALID_FORMATS:
        raise ValueError(f"invalid export format {fmt!r}; choose {VALID_FORMATS}")
    buckets = []
    for b in r.get("buckets", []):
        tiers = [
            QualityTier(float(qt.get("min", 0.0)), float(qt.get("weight", 0.0)),
                        qt.get("label", ""))
            for qt in (b.get("quality_tiers") or [])
        ]
        buckets.append(Bucket(
            b["name"], float(b.get("weight", 0.0)), b.get("filter", ""),
            semantic_query=b.get("semantic_query", "") or b.get("query", ""),
            keyword=b.get("keyword", ""),
            top_k=int(b.get("top_k", 0)),
            min_sim=float(b.get("min_sim", -1.0)),
            quality_column=b.get("quality_column", "quality_score"),
            min_quality=(float(b["min_quality"]) if b.get("min_quality") is not None
                         else None),
            quality_grade=bool(b.get("quality_grade", False)),
            quality_tiers=tiers,
        ))
    total_tokens = _num(r.get("total_tokens"))
    total_samples = _int(r.get("total_samples"))
    stage = r.get("stage")
    if total_tokens is not None and total_samples is not None:
        raise ValueError("recipe must set only one of total_tokens or total_samples")
    if total_tokens is None and total_samples is None:
        if str(stage or "").lower() == "sft":
            total_samples = 100_000
            raw_recipe["total_samples"] = total_samples
        else:
            raise ValueError("recipe must set total_tokens or total_samples")
    total_w = sum(b.weight for b in buckets)
    if total_w <= 0:
        raise ValueError("recipe bucket weights must sum to > 0")
    return Recipe(
        name=r.get("name", "recipe"),
        stage=stage,
        total_tokens=total_tokens,
        total_samples=total_samples,
        buckets=buckets,
        dedup_across_buckets=bool(r.get("dedup_across_buckets", True)),
        strategy=strategy,
        temperature=float(sampling.get("temperature", 1.0)),
        max_repeat=int(sampling.get("max_repeat", 1)),
        seed=int(sampling.get("seed", 42)),
        apply_stage_filter=bool(r.get("apply_stage_filter", True)),
        tokenizer=r.get("tokenizer"),
        split=_parse_split(export.get("split") or r.get("split")),
        export_format=fmt,
        shard_size=str(export.get("shard_size", "256MB")),
        shuffle=bool(export.get("shuffle", True)),
        raw=raw,
    )








def _num(v) -> float | None:
    return float(v) if v is not None else None


def _int(v) -> int | None:
    return int(v) if v is not None else None


def _parse_split(v) -> dict | None:
    if not v:
        return None
    if not isinstance(v, dict):
        raise ValueError(f"split must be a mapping of name->ratio, got {v!r}")
    split = {k: float(x) for k, x in v.items()}
    if any(x < 0 for x in split.values()) or sum(split.values()) <= 0:
        raise ValueError(f"split ratios must be positive: {split}")
    return split


_SIZE_RE = re.compile(r"^\s*([\d.]+)\s*([KMGT]?B)\s*$", re.IGNORECASE)
_UNITS = {"B": 1, "KB": 1024, "MB": 1024**2, "GB": 1024**3, "TB": 1024**4}


def parse_size(s: str) -> int:
    m = _SIZE_RE.match(s)
    if not m:
        raise ValueError(f"bad shard_size: {s!r}")
    return int(float(m.group(1)) * _UNITS[m.group(2).upper()])


# ---------------------------------------------------------------------------
# Planning / recall
# ---------------------------------------------------------------------------

def _protected_dataset_ids(store: DataStore) -> set[str]:
    from . import contam
    protected: set[str] = set()
    for item in contam.list_sets(store.root):
        ref = item.get("benchmark_dataset") or {}
        if ref.get("id"):
            protected.add(str(ref["id"]))
        elif ref.get("name"):
            dataset_id = store.catalog.resolve_dataset(str(ref["name"]))
            if dataset_id:
                protected.add(dataset_id)
    return protected


def _training_filter(store: DataStore | None = None) -> str:
    parts = ["(is_contaminated IS NULL OR is_contaminated = 0)",
             "(stage IS NULL OR stage != 'eval')",
             "(json_extract(tags_json, '$.guard_only') IS NULL OR "
             "json_extract(tags_json, '$.guard_only') = 0)"]
    if store is not None:
        protected = _protected_dataset_ids(store)
        if protected:
            quoted = ["'" + value.replace("'", "''") + "'" for value in sorted(protected)]
            parts.append("dataset_id NOT IN (" + ", ".join(quoted) + ")")
    return " AND ".join(parts)


def _bucket_filter(recipe: Recipe, bucket: Bucket, store: DataStore | None = None) -> str:
    parts = [_training_filter(store)]
    if bucket.filter:
        parts.append(f"({bucket.filter})")
    if recipe.apply_stage_filter and recipe.stage:
        parts.append(f"stage = '{recipe.stage}'")
    if bucket.min_quality is not None:
        parts.append(f"{bucket.quality_column} >= {bucket.min_quality}")
    return " AND ".join(parts)


_FAILURE_TAG_KEYS = ("bug_type", "failure_type", "error_type",
                     "failure_taxonomy", "error_category")
_FAILURE_CLASSES = ("syntax", "logic", "runtime", "assertion")


def _validate_failure_taxonomy_filter(bucket: Bucket) -> None:
    text = f"{bucket.name} {bucket.filter} {bucket.semantic_query} {bucket.keyword}".lower()
    expected = [name for name in _FAILURE_CLASSES if name in text]
    if not expected:
        return
    has_semantic_key = any(key in bucket.filter for key in _FAILURE_TAG_KEYS)
    has_expected_value = any(value in bucket.filter.lower() for value in expected)
    if not (has_semantic_key and has_expected_value):
        raise ValueError(
            "failure-taxonomy bucket "
            f"{bucket.name!r} must filter by a semantic failure tag "
            f"({_FAILURE_TAG_KEYS}); broad proxies such as lang/domain are not sufficient"
        )


# columns carried on each candidate (also surfaced in export provenance)
_CAND_COLS = "sample_id,dataset_id,cid,n_tokens,domain,lang,stage,quality_score"


def _bucket_candidates(store: DataStore, recipe: Recipe, bucket: Bucket) -> list[dict]:
    """Recall a bucket's candidate samples: scalar filter, then optional
    semantic / keyword recall from the L3 index (ranked by relevance)."""
    flt = _bucket_filter(recipe, bucket, store)
    rows = store.catalog.query(where=flt or None, columns=_CAND_COLS)
    if bucket.quality_grade and not (bucket.semantic_query or bucket.keyword):
        rows.sort(key=lambda r: r.get(bucket.quality_column) or -1, reverse=True)
    if not (bucket.semantic_query or bucket.keyword):
        return rows
    restrict = {r["sample_id"] for r in rows}
    by_id = {r["sample_id"]: r for r in rows}
    if bucket.semantic_query:
        ranked = store.index.semantic_recall(
            bucket.semantic_query, top_k=bucket.top_k or len(restrict),
            restrict=restrict, min_sim=bucket.min_sim,
        )
    else:
        ranked = store.index.keyword_recall(
            bucket.keyword, top_k=bucket.top_k or len(restrict), restrict=restrict
        )
    return [by_id[sid] for sid, _ in ranked if sid in by_id]


def _is_ranked(bucket: Bucket) -> bool:
    return bool(bucket.semantic_query or bucket.keyword)


def _weighted_round_robin(groups: list[list[dict]]) -> list[dict]:
    groups = [list(group) for group in groups if group]
    totals = [len(group) for group in groups]
    emitted = [0 for _ in groups]
    out: list[dict] = []
    while groups:
        best = min(
            range(len(groups)),
            key=lambda i: (emitted[i] / max(totals[i], 1), i),
        )
        out.append(groups[best].pop(0))
        emitted[best] += 1
        if not groups[best]:
            groups.pop(best)
            totals.pop(best)
            emitted.pop(best)
    return out


def _clustered_dataset_order(rows: list[dict], rng: random.Random) -> list[dict]:
    clustered: dict[str, list[dict]] = {}
    random_pool: list[dict] = []
    for row in rows:
        if row.get("cluster_id"):
            clustered.setdefault(str(row["cluster_id"]), []).append(row)
        else:
            random_pool.append(row)
    cluster_groups = []
    for cluster_id in sorted(clustered):
        group = sorted(
            clustered[cluster_id],
            key=lambda r: (float(r.get("cluster_similarity") or 0.0), str(r.get("sample_id") or "")),
            reverse=True,
        )
        cluster_groups.append(group)
    rng.shuffle(random_pool)
    clustered_order = _weighted_round_robin(cluster_groups)
    return _weighted_round_robin([clustered_order, random_pool])


def _attach_cluster_metadata(store: DataStore, candidates: list[dict]) -> list[dict]:
    from .clusters import cluster_assignments

    assignments = cluster_assignments(store.root, {c["sample_id"] for c in candidates})
    rows: list[dict] = []
    for candidate in candidates:
        row = dict(candidate)
        assignment = assignments.get(row["sample_id"])
        if assignment:
            row.update(
                {
                    "cluster_id": assignment.get("cluster_id", ""),
                    "cluster_similarity": assignment.get("cluster_similarity"),
                    "embedding_model": assignment.get("embedding_model", ""),
                }
            )
        rows.append(row)
    return rows


def _cluster_aware_order(store: DataStore, candidates: list[dict], rng: random.Random) -> list[dict]:
    """Default recipe sampling order.

    Dataset proportions come from the recalled candidate pool. Within each
    dataset, clustered samples are drawn cluster-by-cluster, preferring records
    closest to their centroid. Unclustered samples stay random. If a dataset is
    only partially embedded, clustered and random pools are interleaved in their
    available ratio.
    """
    if not candidates:
        return []
    by_dataset: dict[str, list[dict]] = {}
    for row in _attach_cluster_metadata(store, candidates):
        by_dataset.setdefault(str(row.get("dataset_id") or ""), []).append(row)
    dataset_orders = [
        _clustered_dataset_order(by_dataset[dataset_id], rng)
        for dataset_id in sorted(by_dataset)
    ]
    return _weighted_round_robin(dataset_orders)


def _sampling_stats(candidates: list[dict]) -> dict:
    total = len(candidates)
    clustered = sum(1 for c in candidates if c.get("cluster_id"))
    return {
        "strategy": "cluster_similarity" if clustered else "random",
        "clustered_candidates": clustered,
        "random_candidates": total - clustered,
        "clustered_ratio": round(clustered / total, 6) if total else 0.0,
    }


def _effective_weights(recipe: Recipe) -> dict[str, float]:
    weights = {b.name: b.weight for b in recipe.buckets}
    if recipe.strategy == "temperature" and recipe.temperature != 1.0:
        t = recipe.temperature
        adj = {k: (w ** (1.0 / t)) for k, w in weights.items()}
        s = sum(adj.values()) or 1.0
        return {k: v / s for k, v in adj.items()}
    s = sum(weights.values()) or 1.0
    return {k: v / s for k, v in weights.items()}


@dataclass
class BucketPlan:
    name: str
    weight: float
    filter: str
    available_samples: int
    available_tokens: int
    target_tokens: int
    target_samples: int
    tiers: list = field(default_factory=list)   # quality-tier availability


def _tier_availability(store, recipe, bucket, budget_kind, bucket_target):
    """Per-tier available/target for a bucket with quality_tiers (for plan)."""
    base = _bucket_filter(recipe, bucket, store)
    col = bucket.quality_column
    tiers = sorted(bucket.quality_tiers, key=lambda x: x.min, reverse=True)
    tw = sum(t.weight for t in tiers) or 1.0
    out = []
    prev_hi = None
    for t in tiers:
        cond = f"{col} >= {t.min}" + (f" AND {col} < {prev_hi}" if prev_hi is not None else "")
        prev_hi = t.min
        flt = (f"({base}) AND ({cond})") if base else cond
        n = store.catalog.count(where=flt)
        tk = store.catalog.sum_tokens(where=flt)
        share = t.weight / tw
        out.append({
            "tier": t.label or f">={t.min}", "min": t.min, "weight": t.weight,
            "available_samples": n, "available_tokens": tk,
            "target_samples": int(round(share * bucket_target)) if budget_kind == "sample" else 0,
            "target_tokens": int(share * bucket_target) if budget_kind == "token" else 0,
        })
    return out


def plan(store: DataStore, recipe: Recipe) -> dict:
    """Compute per-bucket availability and targets without materializing."""
    weights = _effective_weights(recipe)
    budget_kind = "token" if recipe.total_tokens else "sample"
    plans: list[BucketPlan] = []
    for b in recipe.buckets:
        _validate_failure_taxonomy_filter(b)
        flt = _bucket_filter(recipe, b, store)
        if _is_ranked(b):
            cands = _bucket_candidates(store, recipe, b)
            avail_n = len(cands)
            avail_t = sum(c.get("n_tokens") or 0 for c in cands)
        else:
            avail_n = store.catalog.count(where=flt or None)
            avail_t = store.catalog.sum_tokens(where=flt or None)
        w = weights[b.name]
        tgt_tok = int(w * recipe.total_tokens) if recipe.total_tokens else 0
        tgt_smp = int(round(w * recipe.total_samples)) if recipe.total_samples else 0
        tiers = []
        if b.quality_tiers:
            tiers = _tier_availability(
                store, recipe, b, budget_kind,
                tgt_tok if budget_kind == "token" else tgt_smp)
        plans.append(
            BucketPlan(b.name, w, flt, avail_n, avail_t, tgt_tok, tgt_smp, tiers)
        )
    warnings = []
    for p in plans:
        if p.available_samples == 0:
            warnings.append(f"bucket '{p.name}' recalled 0 samples")
        elif budget_kind == "token" and p.available_tokens < p.target_tokens and recipe.max_repeat <= 1:
            warnings.append(
                f"bucket '{p.name}' short on tokens "
                f"({p.available_tokens} < {p.target_tokens}); enable epoch_repeat"
            )
        elif budget_kind == "sample" and p.available_samples < p.target_samples and recipe.max_repeat <= 1:
            warnings.append(
                f"bucket '{p.name}' short on samples "
                f"({p.available_samples} < {p.target_samples}); enable epoch_repeat"
            )
    # token-budget integrity: warn if n_tokens were produced by a tokenizer other
    # than the one the recipe budgets in (the mix ratios would be distorted).
    token_sources = {d["value"] or "unknown": d["n"]
                     for d in store.catalog.distribution("tokenizer")}
    if budget_kind == "token":
        want = recipe.tokenizer
        others = {k: v for k, v in token_sources.items() if k != want}
        if want and others:
            warnings.append(
                f"token budget is in '{want}' but samples were counted with "
                f"{others}; re-run token_count with tokenizer={want}")
        elif not want and ("heuristic" in token_sources or "unknown" in token_sources):
            warnings.append(
                "token budget uses *estimated* (heuristic) n_tokens; set a recipe "
                "'tokenizer:' and re-count for exact budgeting")
    return {
        "recipe": recipe.name,
        "fingerprint": recipe.fingerprint,
        "stage": recipe.stage,
        "strategy": recipe.strategy,
        "budget_kind": budget_kind,
        "tokenizer": recipe.tokenizer,
        "token_sources": token_sources,
        "total_tokens": recipe.total_tokens,
        "total_samples": recipe.total_samples,
        "buckets": [p.__dict__ for p in plans],
        "warnings": warnings,
    }


def preview(store: DataStore, recipe: Recipe, per_bucket: int = 3) -> dict:
    """Recall preview: the plan plus a few real sampled rows per bucket."""
    p = plan(store, recipe)
    rng = random.Random(recipe.seed)
    samples = {}
    for b in recipe.buckets:
        cands = _bucket_candidates(store, recipe, b)
        if not _is_ranked(b):
            cands = _cluster_aware_order(store, cands, rng)
        previews = []
        for c in cands[:per_bucket]:
            smp = store.catalog.get_sample(c["sample_id"]) or {}
            row = {
                "sample_id": c["sample_id"], "cid": c["cid"],
                "domain": smp.get("domain"), "lang": smp.get("lang"),
                "quality_score": smp.get("quality_score"),
                "n_tokens": smp.get("n_tokens"),
            }
            if c.get("cluster_id"):
                row["cluster_id"] = c.get("cluster_id")
                row["cluster_similarity"] = c.get("cluster_similarity")
            try:
                row["preview"] = utils.extract_text(store.get_content(c["cid"]))[:160]
            except KeyError:
                row["preview"] = None
            previews.append(row)
        samples[b.name] = previews
    p["samples"] = samples
    return p


# ---------------------------------------------------------------------------
# Selection
# ---------------------------------------------------------------------------

_META_KEYS = (
    "domain",
    "lang",
    "stage",
    "quality_score",
    "n_tokens",
    "cluster_id",
    "cluster_similarity",
    "embedding_model",
)


@dataclass
class Selected:
    sample_id: str
    cid: str
    n_tokens: int
    bucket: str
    meta: dict = field(default_factory=dict)
    tier: str = ""


def _meta_of(c: dict) -> dict:
    return {k: c.get(k) for k in _META_KEYS if c.get(k) is not None}


def _select_bucket(
    candidates: list[dict],
    budget_kind: str,
    target: float,
    rng: random.Random,
    max_repeat: int,
    used_cids: set[str],
    dedup_across: bool,
    bucket_name: str,
    preserve_order: bool = False,
    tier: str = "",
    already_ordered: bool = False,
) -> tuple[list[Selected], int, int, str]:
    pool = candidates[:]
    if not preserve_order and not already_ordered:
        rng.shuffle(pool)
    if dedup_across:
        pool = [c for c in pool if c["cid"] not in used_cids]
    selected: list[Selected] = []
    realized_tokens = 0
    realized_count = 0
    if not pool or target <= 0:
        return selected, 0, 0, "empty" if not pool else "ok"
    idx = 0
    repeats = 0
    while True:
        if budget_kind == "token" and realized_tokens >= target:
            break
        if budget_kind == "sample" and realized_count >= target:
            break
        if idx >= len(pool):
            if repeats < max_repeat - 1:
                repeats += 1
                idx = 0
            else:
                return selected, realized_tokens, realized_count, "insufficient"
        c = pool[idx]
        idx += 1
        selected.append(
            Selected(c["sample_id"], c["cid"], c.get("n_tokens") or 0,
                     bucket_name, _meta_of(c), tier)
        )
        realized_tokens += c.get("n_tokens") or 0
        realized_count += 1
        if dedup_across:
            used_cids.add(c["cid"])
    return selected, realized_tokens, realized_count, "ok"


def _select_tiered(candidates, bucket, budget_kind, target, rng, max_repeat,
                   used, dedup_across, store):
    """Quality-graded recall: split the bucket budget across quality tiers and
    draw from each tier's quality band. Tiers are sorted high->low by ``min``."""
    col = bucket.quality_column
    tiers = sorted(bucket.quality_tiers, key=lambda x: x.min, reverse=True)
    tw = sum(t.weight for t in tiers) or 1.0
    all_sel: list[Selected] = []
    rtok = rcnt = 0
    statuses = []
    reports = []
    prev_hi = None
    for t in tiers:
        band = [c for c in candidates
                if c.get(col) is not None
                and c[col] >= t.min
                and (prev_hi is None or c[col] < prev_hi)]
        prev_hi = t.min
        label = t.label or f">={t.min}"
        sub = target * (t.weight / tw)
        if not bucket.quality_grade:
            band = _cluster_aware_order(store, band, rng)
        sel, st, sc, status = _select_bucket(
            band, budget_kind, sub, rng, max_repeat, used, dedup_across,
            bucket.name, preserve_order=bucket.quality_grade, tier=label,
            already_ordered=not bucket.quality_grade)
        all_sel.extend(sel)
        rtok += st
        rcnt += sc
        statuses.append(status)
        reports.append({"tier": label, "min": t.min, "weight": t.weight,
                        "available": len(band), "realized_samples": sc,
                        "realized_tokens": st, "status": status})
    overall = "ok" if all(s in ("ok", "empty") for s in statuses) else "insufficient"
    return all_sel, rtok, rcnt, overall, reports


def grade(store: DataStore, where: str | None = None,
          column: str = "quality_score",
          thresholds: list[float] | None = None) -> dict:
    """Quality-grade a selection: count samples/tokens per quality band.

    ``thresholds`` are descending cut points (default ``[0.8, 0.6, 0.4]``) that
    produce bands A>=0.8, 0.6<=B<0.8, 0.4<=C<0.6, D<0.4, plus an ``unscored``
    band for NULLs.
    """
    if column not in schema.CORE_FIELD_NAMES:
        raise ValueError(f"not a core column: {column}")
    thresholds = sorted(thresholds or [0.8, 0.6, 0.4], reverse=True)
    base = catalog.validate_filter(where) if where else ""
    bands = []
    labels = ["A", "B", "C", "D", "E", "F"]
    prev_hi = None
    for i, lo in enumerate(thresholds):
        cond = f"{column} >= {lo}" + (f" AND {column} < {prev_hi}" if prev_hi is not None else "")
        bands.append((labels[i], lo, prev_hi, cond))
        prev_hi = lo
    bands.append((labels[len(thresholds)], None, prev_hi, f"{column} < {prev_hi}"))

    def _count(cond):
        flt = f"({cond})" + (f" AND ({base})" if base else "")
        n = store.catalog.count(where=flt)
        tk = store.catalog.sum_tokens(where=flt)
        return n, tk

    out = []
    for label, lo, hi, cond in bands:
        n, tk = _count(cond)
        out.append({"tier": label, "min": lo, "max": hi, "samples": n, "tokens": tk})
    nflt = f"{column} IS NULL" + (f" AND ({base})" if base else "")
    nn = store.catalog.count(where=nflt)
    if nn:
        out.append({"tier": "unscored", "min": None, "max": None,
                    "samples": nn, "tokens": store.catalog.sum_tokens(where=nflt)})
    return {"column": column, "thresholds": thresholds, "filter": where,
            "tiers": out}


def select(store: DataStore, recipe: Recipe) -> tuple[list[Selected], dict]:
    weights = _effective_weights(recipe)
    budget_kind = "token" if recipe.total_tokens else "sample"
    rng = random.Random(recipe.seed)
    used: set[str] = set()
    all_selected: list[Selected] = []
    report = []
    for b in recipe.buckets:
        cands = _bucket_candidates(store, recipe, b)
        w = weights[b.name]
        if budget_kind == "token":
            target = w * (recipe.total_tokens or 0)
        else:
            target = round(w * (recipe.total_samples or 0))
        if b.quality_tiers:
            sel, rtok, rcnt, status, tiers = _select_tiered(
                cands, b, budget_kind, target, rng, recipe.max_repeat, used,
                recipe.dedup_across_buckets, store)
            sampling = _sampling_stats(_attach_cluster_metadata(store, cands))
        else:
            already_ordered = False
            if not _is_ranked(b):
                cands = _cluster_aware_order(store, cands, rng)
                already_ordered = True
            sel, rtok, rcnt, status = _select_bucket(
                cands, budget_kind, target, rng, recipe.max_repeat, used,
                recipe.dedup_across_buckets, b.name, preserve_order=_is_ranked(b),
                already_ordered=already_ordered)
            tiers = None
            sampling = _sampling_stats(cands)
        all_selected.extend(sel)
        entry = {
            "bucket": b.name,
            "weight": round(w, 4),
            "target": int(target),
            "realized_samples": rcnt,
            "realized_tokens": rtok,
            "status": status,
            "sampling": sampling,
        }
        if tiers is not None:
            entry["tiers"] = tiers
        report.append(entry)
    if recipe.shuffle:
        rng.shuffle(all_selected)
    summary = {
        "selected_samples": len(all_selected),
        "selected_tokens": sum(s.n_tokens for s in all_selected),
        "buckets": report,
    }
    return all_selected, summary


# ---------------------------------------------------------------------------
# Export / materialization
# ---------------------------------------------------------------------------

def diff(a: Recipe, b: Recipe) -> dict:
    """Structural diff between two recipe versions (for L6 version compare)."""
    wa = {bk.name: bk.weight for bk in a.buckets}
    wb = {bk.name: bk.weight for bk in b.buckets}
    names = sorted(set(wa) | set(wb))
    bucket_changes = []
    for n in names:
        x, y = wa.get(n), wb.get(n)
        if x != y:
            bucket_changes.append({
                "bucket": n, "from": x, "to": y,
                "status": "added" if x is None else
                          "removed" if y is None else "changed",
            })
    fields = {}
    for f in ("stage", "total_tokens", "total_samples", "strategy",
              "temperature", "max_repeat", "dedup_across_buckets",
              "export_format"):
        if getattr(a, f) != getattr(b, f):
            fields[f] = {"from": getattr(a, f), "to": getattr(b, f)}
    return {
        "a": {"name": a.name, "fingerprint": a.fingerprint},
        "b": {"name": b.name, "fingerprint": b.fingerprint},
        "identical": a.fingerprint == b.fingerprint,
        "bucket_changes": bucket_changes,
        "field_changes": fields,
    }


def _record(store: DataStore, sel: Selected) -> dict:
    content = store.get_content(sel.cid)
    if isinstance(content, dict):
        rec = dict(content)
    else:
        rec = {"text": content}
    sample = store.catalog.get_sample(sel.sample_id) or {}
    for k, v in (sample.get("tags") or {}).items():
        # DataFlow derived fields are stored in tags.  A number of external
        # source records carry placeholder empty fields (for example
        # ``instruction``/``output``); in that case the non-empty derived
        # value must be visible to recipe mapping.  Preserve any non-empty
        # source content so provenance/source records are never overwritten.
        if v is None:
            continue
        if k not in rec or not _present(rec.get(k)):
            rec[k] = v
    prov = {"bucket": sel.bucket, "sample_id": sel.sample_id, "cid": sel.cid}
    if sel.tier:
        prov["tier"] = sel.tier
    prov.update(sel.meta)        # domain/lang/stage/quality_score/n_tokens
    rec["_dm"] = prov
    return rec














def _requires_export_schema(recipe: Recipe) -> bool:
    return str(recipe.stage or "").lower() == "sft"



def _export_schema_config_report(recipe: Recipe) -> dict:
    return {"enabled": _requires_export_schema(recipe), "default": "alpaca",
            "fields": ["instruction", "input", "output"], "include_dm": False}





def _validate_export_schema_config(recipe: Recipe) -> None:
    return None

















def _mapped_record(rec: dict, recipe: Recipe, bucket_name=None):
    if not _requires_export_schema(recipe):
        return rec, []
    out = {key: rec.get(key, "" if key == "input" else None)
           for key in ("instruction", "input", "output")}
    invalid = [key for key, value in out.items()
               if not isinstance(value, str) or (key != "input" and not value.strip())]
    return out, invalid



def _export_record(store: DataStore, sel: Selected, recipe: Recipe) -> dict:
    if _requires_export_schema(recipe):
        content = store.get_content(sel.cid)
        return dict(content) if isinstance(content, dict) else {}
    return _record(store, sel)



def _assert_export_schema(store: DataStore, selected: list[Selected], recipe: Recipe) -> dict:
    if not _requires_export_schema(recipe):
        return {"enabled": False}
    failures = []
    for sel in selected:
        _, invalid = _mapped_record(_export_record(store, sel, recipe), recipe)
        if invalid:
            failures.append({"sample_id": sel.sample_id, "invalid": invalid})
            if len(failures) >= 10:
                break
    if failures:
        raise ExportSchemaError({"valid": False, "code": "invalid_alpaca_content",
            "message": "L4 SFT content requires string instruction/input/output; instruction and output must be nonempty.",
            "failures": failures, "action_required": "Fix final L4 content before export."})
    return {"enabled": True, "default": "alpaca", "checked": len(selected),
            "fields": ["instruction", "input", "output"], "include_dm": False}



def _selected_from_snapshot(store: DataStore, snap: dict) -> tuple[list, dict]:
    sel = [Selected(m["sample_id"], m["cid"], m.get("n_tokens") or 0, "snapshot")
           for m in snap["members"]]
    summary = {"selected_samples": len(sel),
               "selected_tokens": sum(s.n_tokens for s in sel),
               "buckets": [], "from_snapshot": snap["id"]}
    return sel, summary


def export(store: DataStore, recipe: Recipe, out_dir: str | None = None,
           from_snapshot: str | None = None, snapshot: bool = False) -> dict:
    from . import snapshot as snap_mod
    if from_snapshot:
        selected, summary = _selected_from_snapshot(
            store, snap_mod.get(store, from_snapshot))
    else:
        p = plan(store, recipe)
        blockers = [
            warning for warning in p.get("warnings", [])
            if "recalled 0 samples" in warning or "short on" in warning
        ]
        if blockers:
            raise ValueError("recipe plan has blocking shortages: " + "; ".join(blockers))
        selected, summary = select(store, recipe)
    # Snapshots pin content, but never bypass current contamination protection.
    protected = _protected_dataset_ids(store)
    unsafe = []
    for sel in selected:
        sample = store.catalog.get_sample(sel.sample_id)
        if (not sample or sample.get("is_contaminated") or (sample.get("tags") or {}).get("guard_only")
                or sample.get("stage") == "eval" or sample.get("dataset_id") in protected):
            unsafe.append(sel.sample_id)
    if unsafe:
        raise ExportQualityError({
            "ok": False, "code": "protected_training_data",
            "message": "Training export excludes contaminated samples and evaluation/guard records, including snapshots.",
            "sample_ids": unsafe[:10],
        })
    # All production SFT materialization paths, including pinned snapshots,
    # must use the final L4 dataset rather than unprocessed source records.
    if str(recipe.stage or "").lower() == "sft":
        invalid = []
        for sel in selected:
            sample = store.catalog.get_sample(sel.sample_id) or {}
            if sample.get("quality_level") != "L4":
                invalid.append({"sample_id": sel.sample_id,
                                "quality_level": sample.get("quality_level")})
                if len(invalid) == 10:
                    break
        if invalid:
            raise ExportQualityError({
                "ok": False,
                "code": "sft_requires_l4",
                "message": "Production SFT export requires L4 samples. Ingest the completed "
                           "DataFlow training results with quality_level=L4 before export.",
                "failures": invalid,
            })
    realized_samples = len(selected)
    realized_tokens = sum(item.n_tokens for item in selected)
    if ((recipe.total_samples is not None and realized_samples < recipe.total_samples)
            or (recipe.total_tokens is not None and realized_tokens < recipe.total_tokens)):
        raise ExportQualityError({
            "ok": False, "code": "recipe_target_unmet",
            "message": "Selected data does not meet the recipe target, including pinned snapshots.",
            "selected_samples": realized_samples, "selected_tokens": realized_tokens,
            "target_samples": recipe.total_samples, "target_tokens": recipe.total_tokens,
        })
    export_schema_report = _assert_export_schema(store, selected, recipe)
    export_id = "exp-" + utils.fingerprint(
        {"r": recipe.fingerprint, "ts": time.time()}
    )
    out = Path(out_dir) if out_dir else (store.exports_dir / export_id)
    out.mkdir(parents=True, exist_ok=True)
    shard_bytes = parse_size(recipe.shard_size)

    # train/val/test split: deterministically partition the selection, each split
    # to its own subdir with its own digest (reproducible, leakage-free).
    splits = None
    if recipe.split:
        parts = _split_selection(selected, recipe.split, recipe.seed)
        splits = {}
        for name, items in parts.items():
            sub = out / name
            sub.mkdir(parents=True, exist_ok=True)
            sfiles = _materialize(store, items, sub, recipe, shard_bytes)
            splits[name] = {"count": len(items),
                            "tokens": sum(s.n_tokens for s in items),
                            "digest": snap_mod.selection_digest(items),
                            "files": sfiles}
        files = []
    else:
        files = _materialize(store, selected, out, recipe, shard_bytes)

    # the data digest pins the *actual* set chosen, so the export is reproducible
    # as the pair (recipe_fingerprint, dataset_digest).
    dataset_digest = snap_mod.selection_digest(selected)
    snapshot_id = from_snapshot
    if snapshot and not from_snapshot:
        ids = {s.sample_id for s in selected}
        # record a snapshot of exactly this selection
        snap = {"id": "snap-" + utils.fingerprint({"d": dataset_digest}),
                "name": f"{recipe.name}@export", "created_at": time.time(),
                "count": len(selected), "digest": dataset_digest,
                "tokens": summary.get("selected_tokens", 0),
                "members": [{"sample_id": s.sample_id, "cid": s.cid,
                             "n_tokens": s.n_tokens} for s in selected]}
        sd = Path(store.root) / "snapshots"
        sd.mkdir(parents=True, exist_ok=True)
        (sd / f"{snap['id']}.json").write_text(utils.canonical_json(snap).decode())
        snapshot_id = snap["id"]

    manifest = {
        "kind": "export",
        "export_id": export_id,
        "timestamp": time.time(),
        "recipe_name": recipe.name,
        "recipe_fingerprint": recipe.fingerprint,
        "recipe": recipe.raw,
        "tokenizer": recipe.tokenizer,
        "dataset_digest": dataset_digest,
        "snapshot_id": snapshot_id,
        "format": recipe.export_format,
        "export_schema": export_schema_report,
        "summary": summary,
        "splits": splits,
        "files": files,
    }
    manifest_path = out / "manifest.json"
    manifest_path.write_text(
        utils.canonical_json(manifest).decode()
    )
    return {
        "export_id": export_id,
        "out_dir": str(out),
        "format": recipe.export_format,
        "recipe_fingerprint": recipe.fingerprint,
        "dataset_digest": dataset_digest,
        "snapshot_id": snapshot_id,
        "manifest_path": str(manifest_path),
        "splits": {k: v["count"] for k, v in splits.items()} if splits else None,
        "files": len(files),
        **summary,
    }


def _materialize(store, selected, out: Path, recipe: Recipe, shard_bytes) -> list:
    return _export_jsonl(store, selected, out, recipe, shard_bytes, gz=False)





def _split_selection(selected, split: dict, seed: int) -> dict:
    """Deterministically partition a selection into named splits by ratio.

    Order-independent: sort by sample_id, shuffle with the recipe seed, then
    slice — so the same (selection, split, seed) always yields the same splits
    and there is no leakage between them (disjoint by construction)."""
    items = sorted(selected, key=lambda s: s.sample_id)
    random.Random(seed).shuffle(items)
    names = list(split.keys())
    ratios = [split[n] for n in names]
    total = sum(ratios) or 1.0
    n = len(items)
    out, start = {}, 0
    for i, name in enumerate(names):
        if i == len(names) - 1:
            end = n
        else:
            end = start + int(round(n * ratios[i] / total))
        out[name] = items[start:end]
        start = end
    return out


def _export_jsonl(store, selected, out: Path, recipe: Recipe, shard_bytes, gz: bool) -> list[dict]:
    import gzip
    files = []
    shard_idx = 0
    written = 0
    buf = io.BytesIO()

    def flush():
        nonlocal shard_idx, buf, written
        if written == 0:
            return
        ext = "jsonl.gz" if gz else "jsonl"
        name = f"part-{shard_idx:05d}.{ext}"
        data = buf.getvalue()
        if gz:
            data = gzip.compress(data, 6)
        (out / name).write_bytes(data)
        files.append({"name": name, "bytes": len(data), "records": written})
        shard_idx += 1
        buf = io.BytesIO()
        written = 0

    for sel in selected:
        rec, _missing = _mapped_record(_export_record(store, sel, recipe), recipe, sel.bucket)
        line = utils.canonical_json(rec) + b"\n"
        buf.write(line)
        written += 1
        if buf.tell() >= shard_bytes:
            flush()
    flush()
    return files
