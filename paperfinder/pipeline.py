"""Orchestration, in the §5.3 order."""
from __future__ import annotations

import datetime
import os
import random
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import numpy as np

from . import dedupe as dedupe_mod
from . import embed as embed_mod
from . import filters as filters_mod
from . import keywords, policy as policy_mod, rank as rank_mod, text
from .config import Bounds, Limits, SourceConfig
from .sources import Paper, Resolver, Unpaywall, build_sources


@dataclass
class Result:
    query: dict = field(default_factory=dict)
    policy: policy_mod.Policy | None = None
    papers: list[Paper] = field(default_factory=list)
    diagnostics: dict = field(default_factory=dict)
    dropped_sims: list[float] = field(default_factory=list, repr=False)


def _parse_source_names(sources) -> list[str]:
    if sources is None:
        return list(SourceConfig().enabled)
    if isinstance(sources, str):
        return [s.strip() for s in sources.split(",") if s.strip()]
    return [str(s).strip() for s in sources if str(s).strip()]


def _fetch_one(src, query: str, limit: int) -> tuple[str, list[Paper], dict]:
    try:
        rows = src.search(query, limit) or []
    except Exception as e:
        return src.name, [], {"error": str(e)}
    err = getattr(src, "last_error", None)
    cached = bool(getattr(src, "last_cached", False))
    if err:
        info: dict = {"error": err}
    else:
        info = {"returned": len(rows)}
    if cached:
        info["cached"] = True
    return src.name, rows, info


def run(topic: str, **options) -> Result:
    """Execute the full linear paperfinder pipeline (§1, §5.3).

    Supports offline replay by passing `papers=[...]` (skips network fetches)
    and/or injecting `embedder=...`, `resolver=...`, `role_classifier=...`,
    `current_year=...`.
    """
    if not isinstance(topic, str) or not topic.strip():
        raise ValueError("empty topic")

    seed = int(options.get("seed", 0) or 0)
    random.seed(seed)
    np.random.seed(seed % (2**32 - 1))

    limits = Limits()
    bounds = Bounds()
    top = int(options.get("top", limits.top))
    if top <= 0:
        raise ValueError("--top must be positive")
    per_source = int(options.get("per_source", limits.per_source))
    if per_source <= 0:
        raise ValueError("--per-source must be positive")

    oa_only = bool(options.get("oa_only", False))
    resolve_pdf = bool(options.get("resolve_pdf", False))
    use_cache = bool(options.get("cache", False))
    cache_dir = str(options.get("cache_dir") or ".cache")
    role_classifier = options.get("role_classifier")
    year_now = options.get("current_year")
    if year_now is None:
        year_now = datetime.date.today().year

    email = options.get("email") or os.environ.get("PAPERFINDER_EMAIL") or None
    api_keys = dict(options.get("api_keys") or {})

    # 1. Extract keyphrases, cold-start anchors, intent flags, max_age, retrieval query
    phrases = keywords.extract_keyphrases(topic, top=12)
    cold_flags = keywords.flag_keyphrases(phrases, pool_texts=None, role_classifier=role_classifier)
    keywords.select_anchors(cold_flags)
    intent_flags = keywords.detect_intent_flags(topic)

    explicit_max_age = options.get("max_age")
    if explicit_max_age is not None:
        raw_max_age = int(explicit_max_age)
    else:
        raw_max_age, _ = keywords.derive_max_age(topic, default=limits.max_age, current_year=year_now)
    filter_max_age = int(min(max(raw_max_age, bounds.max_age[0]), bounds.max_age[1]))

    retrieval_query = keywords.build_query(topic, top=8)

    # 2. Retrieve concurrently (or use injected offline pool)
    source_diag: dict[str, dict] = {}
    all_sources_failed = False
    injected_papers = options.get("papers")
    if injected_papers is not None:
        pool = list(injected_papers)
        source_diag["offline_fixture"] = {"returned": len(pool)}
    else:
        source_names = _parse_source_names(options.get("sources"))
        cfg = SourceConfig(enabled=tuple(source_names), email=email, api_keys=api_keys)
        src_objs, unknown = build_sources(
            source_names, cfg,
            timeout=limits.timeout, tries=limits.retries,
            use_cache=use_cache, cache_dir=cache_dir,
        )
        if unknown:
            for u in unknown:
                source_diag[u] = {"error": "unknown source"}
        if not src_objs:
            raise ValueError(f"no valid sources requested: {source_names}")

        pool = []
        max_workers = max(1, min(len(src_objs), 8))
        with ThreadPoolExecutor(max_workers=max_workers) as ex:
            futures = [ex.submit(_fetch_one, src, retrieval_query, per_source) for src in src_objs]
            results_by_src = [f.result() for f in futures]

        failed_count = 0
        for name, rows, info in results_by_src:
            source_diag[name] = info
            if "error" in info:
                failed_count += 1
            pool.extend(rows)
        all_sources_failed = (failed_count == len(src_objs))

    # 3. Eligibility filters (§7)
    eligible, filter_counts = filters_mod.apply_filters(
        pool, max_age=filter_max_age, oa_only=oa_only, current_year=year_now,
    )

    # 4. Embed and score similarity (§8)
    embedder = options.get("embedder")
    if embedder is None:
        embedder_pref = str(options.get("embedder_name") or options.get("embedder_pref") or "auto")
        embedder = embed_mod.get_embedder(embedder_pref)
    emb_name = getattr(embedder, "name", "tfidf")

    if eligible:
        doc_texts = [f"{text.clean(p.title)}. {text.clean(p.abstract)}" for p in eligible]
        all_vecs = embedder.encode([topic] + doc_texts)
        query_vec = all_vecs[0]
        doc_vecs = all_vecs[1:]
        sims = embed_mod.cosine_to_query(query_vec, doc_vecs)
        for p, s in zip(eligible, sims):
            p.similarity = round(float(s), 6)
    else:
        doc_vecs = np.zeros((0, 0), dtype=np.float32)
        sims = np.zeros((0,), dtype=np.float32)

    # 5. Recompute rarity over the eligible pool, reselect anchors (§4.4, §5.3)
    pool_texts = [f"{text.clean(p.title)} {text.clean(p.abstract)}" for p in eligible]
    use_pool_rarity = len(eligible) >= 10
    final_flags = keywords.flag_keyphrases(
        phrases,
        pool_texts=pool_texts if use_pool_rarity else None,
        role_classifier=role_classifier,
    )
    anchors = keywords.select_anchors(final_flags)
    rarity_source = "pool" if use_pool_rarity else "static"
    r_bar = float(np.mean([a.rarity for a in anchors])) if anchors else 0.0
    r_max = float(np.max([a.rarity for a in anchors])) if anchors else 0.0

    # 6. Derive adaptive policy (§5)
    pol = policy_mod.derive_policy(
        n_anchors=len(anchors),
        r_bar=r_bar,
        r_max=r_max,
        sims=sims,
        intent_flags=intent_flags,
        pool_size=len(eligible),
        embedder=emb_name,
        max_age=raw_max_age,
        anchors=[a.phrase for a in anchors],
        rarity_source=rarity_source,
        bounds=bounds,
    )

    # 7. Anchor coverage gate, THEN similarity cut (§5.3)
    anchor_gate_dropped = 0
    after_gate_idx: list[int] = []
    for i, p in enumerate(eligible):
        hits = keywords.count_anchor_hits(p.title, p.abstract, anchors)
        p.anchor_hits = hits
        if pol.min_anchor_hits > 0 and hits < pol.min_anchor_hits:
            anchor_gate_dropped += 1
            continue
        after_gate_idx.append(i)

    topical_outliers_dropped = 0
    dropped_sims: list[float] = []
    surviving_idx: list[int] = []
    for i in after_gate_idx:
        if eligible[i].similarity < pol.effective_cut:
            topical_outliers_dropped += 1
            dropped_sims.append(round(float(eligible[i].similarity), 4))
            continue
        surviving_idx.append(i)

    surviving_papers = [eligible[i] for i in surviving_idx]
    surviving_vecs = doc_vecs[surviving_idx] if doc_vecs.size > 0 else None

    # 8. Dedupe (§9), then rank + MMR (§10)
    deduped_papers, dup_removed, kept_local_idx = dedupe_mod.dedupe(
        surviving_papers, surviving_vecs, current_year=year_now, return_indices=True,
    )
    deduped_vecs = (
        surviving_vecs[kept_local_idx]
        if (surviving_vecs is not None and surviving_vecs.size > 0)
        else None
    )

    ranked_papers = rank_mod.rank(
        deduped_papers, deduped_vecs, pol.weights, top=top, current_year=year_now,
    )

    # 9. Optional Unpaywall OA PDF resolution (§6)
    if resolve_pdf and ranked_papers:
        resolver: Resolver | None = options.get("resolver")
        if resolver is None and email:
            resolver = Unpaywall(email=email, timeout=limits.timeout, tries=limits.retries)
        if resolver is not None:
            to_resolve = [p for p in ranked_papers if p.doi and not p.pdf_url]
            if to_resolve:
                with ThreadPoolExecutor(max_workers=min(4, len(to_resolve))) as ex:
                    pdf_results = list(ex.map(lambda p: resolver.resolve(p.doi), to_resolve))
                for p, pdf in zip(to_resolve, pdf_results):
                    if pdf:
                        p.pdf_url = pdf
                        p.is_oa = True

    query_info = {
        "topic": topic,
        "retrieval_query": retrieval_query,
        "keyphrases": [
            {
                "phrase": f.phrase,
                "rarity": round(f.rarity, 4),
                "role": f.role.name,
                "weight": f.weight,
                "is_anchor": f.is_anchor,
            }
            for f in final_flags
        ],
    }

    diagnostics = {
        "sources": source_diag,
        "filters": filter_counts,
        "removed": {
            "topical_outliers": topical_outliers_dropped,
            "anchor_gate": anchor_gate_dropped,
            "duplicates": dup_removed,
        },
        "after_filters": len(eligible),
        "final": len(ranked_papers),
        "embedder": emb_name,
        "outlier_rule": pol.bound_rule,
        "all_sources_failed": all_sources_failed,
    }

    return Result(
        query=query_info,
        policy=pol,
        papers=ranked_papers,
        diagnostics=diagnostics,
        dropped_sims=dropped_sims,
    )


def find(topic: str, **options) -> list[Paper]:
    return run(topic, **options).papers
