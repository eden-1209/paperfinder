"""§9.5 & §10: min-max similarity, winsorised impact percentile (never delete landmarks),
8-year half-life recency, missing-impact renormalisation, and MMR diversification."""
from __future__ import annotations

import datetime

import numpy as np

from . import text
from .config import MMR_LAMBDA, RECENCY_HALF_LIFE, Weights


def _percentile_ranks(values: np.ndarray) -> np.ndarray:
    """Average-tie percentile rank mapped to [0, 1]."""
    n = values.size
    if n == 0:
        return values
    if n == 1:
        return np.array([0.5], dtype=float)
    order = np.argsort(values, kind="mergesort")
    sorted_vals = values[order]
    ranks = np.empty(n, dtype=float)
    i = 0
    while i < n:
        j = i + 1
        while j < n and sorted_vals[j] == sorted_vals[i]:
            j += 1
        avg_rank = 0.5 * (i + j - 1)
        ranks[order[i:j]] = avg_rank / (n - 1)
        i = j
    return ranks


def _minmax(values: np.ndarray) -> np.ndarray:
    if values.size == 0:
        return values
    lo = float(np.min(values))
    hi = float(np.max(values))
    if hi - lo <= 1e-12:
        return np.full(values.shape, 0.5, dtype=float)
    return (values - lo) / (hi - lo)


def _mmr_select(
    scores: np.ndarray,
    vectors: np.ndarray | None,
    top: int,
    lam: float = MMR_LAMBDA,
) -> list[int]:
    n = scores.size
    if n <= top or vectors is None or vectors.size == 0 or vectors.shape[0] != n:
        return list(range(min(top, n)))

    mat = np.asarray(vectors, dtype=np.float32)
    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    safe = np.where(norms > 1e-12, norms, 1.0)
    normed = mat / safe
    sim_matrix = np.clip(normed @ normed.T, 0.0, 1.0)

    selected: list[int] = []
    remaining = list(range(n))
    first = max(remaining, key=lambda i: (float(scores[i]), -i))
    selected.append(first)
    remaining.remove(first)

    while remaining and len(selected) < top:
        best_i = max(
            remaining,
            key=lambda i: (
                lam * float(scores[i]) - (1.0 - lam) * float(np.max(sim_matrix[i, selected])),
                float(scores[i]),
                -i,
            ),
        )
        selected.append(best_i)
        remaining.remove(best_i)
    return selected


def rank(
    papers: list,
    vectors: np.ndarray | None,
    weights: Weights,
    top: int,
    *,
    current_year: int | None = None,
    mmr_lambda: float = MMR_LAMBDA,
) -> list:
    """Compute composite scores, diversify via MMR when top < len(papers),
    and restore monotonic score order for display (§10).

    Impact is winsorised at the 99th percentile rather than outlier-removed:
    a paper with 50,000 citations is a landmark, not noise (§9.5).
    """
    if not papers or top <= 0:
        return []

    year_now = current_year if current_year is not None else datetime.date.today().year
    n = len(papers)

    # Min-max normalise similarities within the retained pool (§8).
    raw_sims = np.array([float(p.similarity) for p in papers], dtype=float)
    sim_norm = _minmax(raw_sims)

    # Winsorise log1p(citations / max(1, age)) at the 99th percentile -> percentile rank (§9.5).
    impact_pct: list[float | None] = [None] * n
    known_indices: list[int] = []
    raw_rates: list[float] = []
    for i, p in enumerate(papers):
        if p.citations is not None and p.citations >= 0:
            age = max(1, year_now - p.year) if p.year is not None else 1
            known_indices.append(i)
            raw_rates.append(float(np.log1p(float(p.citations) / float(age))))

    if known_indices:
        rate_arr = np.array(raw_rates, dtype=float)
        cap = float(np.quantile(rate_arr, 0.99))
        winsorised = np.clip(rate_arr, 0.0, cap)
        pcts = _percentile_ranks(winsorised)
        for idx, pct in zip(known_indices, pcts):
            impact_pct[idx] = float(pct)

    scores = np.zeros(n, dtype=float)
    for i, p in enumerate(papers):
        age = max(0, year_now - p.year) if p.year is not None else 0
        rec = float(0.5 ** (age / RECENCY_HALF_LIFE))
        rel = float(sim_norm[i])
        imp = impact_pct[i]

        num = weights.relevance * rel + weights.recency * rec
        den = weights.relevance + weights.recency
        comps = {
            "relevance": round(rel, 3),
            "recency": round(rec, 3),
        }
        if imp is not None:
            num += weights.impact * imp
            den += weights.impact
            comps["impact"] = round(imp, 3)

        s = num / den if den > 0.0 else rel
        scores[i] = s
        p.score = round(float(s), 6)
        p.components = comps

    # Deterministic tie-breaking order before MMR
    order = sorted(
        range(n),
        key=lambda i: (-float(scores[i]), text.norm_title(papers[i].title), text.norm_doi(papers[i].doi) or ""),
    )
    ordered_papers = [papers[i] for i in order]
    ordered_scores = scores[order]
    ordered_vecs = None
    if vectors is not None and len(vectors) == n:
        ordered_vecs = np.asarray(vectors, dtype=np.float32)[order]

    chosen_local = _mmr_select(ordered_scores, ordered_vecs, top=top, lam=mmr_lambda)
    # Restore monotonic score order for display (§10).
    chosen_local.sort(key=lambda idx: (-float(ordered_scores[idx]), idx))
    return [ordered_papers[idx] for idx in chosen_local]
