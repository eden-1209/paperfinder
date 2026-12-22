"""§5: derive thresholds from the flagged keywords.

target_keep     = clamp(0.55 - 0.35*r_bar, 0.15, 0.60)
abs_floor       = clamp(quantile(sims, 1-target_keep), NOISE_FLOOR, 0.75)
modz_cut        = clamp(-(3.5 - 1.0*r_bar), -4.0, -2.0)  # fixed sign: tighter as r_bar rises
iqr_mult        = clamp(1.5 + 0.5*log10(pool_size/50), 1.0, 2.5)
cut             = max(iqr_floor, modz_floor, abs_floor)
min_anchor_hits = 0 if no anchors, 1 if <=2, else min(3, ceil(n/2))
weights         = intent multipliers, renormalise, keep relevance >= 0.50
fallback        = pool_size < 10, zero anchors, degenerate sims, or missing input; never emit NaN
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .config import NOISE_FLOOR, Bounds, Weights


@dataclass
class Policy:
    mode: str = "fallback"
    rarity_source: str = "static"
    n_anchors: int = 0
    anchors: list = field(default_factory=list)
    r_bar: float = 0.0
    target_keep: float | None = None
    abs_floor: float = 0.0
    modz_cut: float = -3.0      # documented fallback default (README open question #3)
    iqr_mult: float = 1.5       # documented fallback default (README open question #3)
    effective_cut: float = 0.0
    min_anchor_hits: int = 0
    weights: Weights = field(default_factory=Weights)
    max_age: int = 30
    clamps_fired: list = field(default_factory=list)
    bound_rule: str = "fallback"


def clamp(value: float, lo: float, hi: float, name: str, fired: list) -> float:
    out = min(max(value, lo), hi)
    if out != value:
        fired.append(name)
    return out


def modified_z(values: np.ndarray) -> np.ndarray:
    """Modified z-score using MAD, falling back to standard z, then zeros (§5.5)."""
    arr = np.asarray(values, dtype=float)
    if arr.size == 0:
        return arr
    med = float(np.median(arr))
    mad = float(np.median(np.abs(arr - med)))
    if mad > 0.0:
        return 0.6745 * (arr - med) / mad
    std = float(np.std(arr))
    if std > 0.0:
        return (arr - med) / std
    return np.zeros_like(arr, dtype=float)


def _fallback_policy(
    embedder: str,
    n_anchors: int,
    anchors: list[str],
    r_bar: float,
    max_age: int,
    rarity_source: str,
    bounds: Bounds,
    base_weights: Weights,
) -> Policy:
    fired: list[str] = []
    noise_floor = float(NOISE_FLOOR.get(embedder, 0.10))
    safe_r_bar = float(r_bar) if (r_bar is not None and math.isfinite(r_bar)) else 0.0
    safe_n = int(n_anchors) if n_anchors is not None and n_anchors >= 0 else 0
    clamped_age = int(clamp(int(max_age), bounds.max_age[0], bounds.max_age[1], "max_age", fired))
    return Policy(
        mode="fallback",
        rarity_source=rarity_source,
        n_anchors=safe_n,
        anchors=list(anchors),
        r_bar=round(safe_r_bar, 6),
        target_keep=None,
        abs_floor=round(noise_floor, 6),
        modz_cut=-3.0,
        iqr_mult=1.5,
        effective_cut=round(noise_floor, 6),
        min_anchor_hits=0,
        weights=base_weights,
        max_age=clamped_age,
        clamps_fired=fired,
        bound_rule="fallback",
    )


def derive_policy(
    n_anchors: int,
    r_bar: float,
    r_max: float,
    sims,
    intent_flags: set[str],
    pool_size: int,
    embedder: str,
    *,
    max_age: int = 30,
    anchors: list[str] | None = None,
    rarity_source: str = "pool",
    bounds: Bounds = Bounds(),
    base_weights: Weights = Weights(),
) -> Policy:
    """Derive bounded adaptive thresholds from query anchor features and similarity spread."""
    anchor_list = list(anchors) if anchors is not None else []
    eff_rarity_source = "static" if (pool_size is None or pool_size < 10) else rarity_source

    if (
        n_anchors is None
        or r_bar is None
        or r_max is None
        or sims is None
        or pool_size is None
        or not embedder
        or not math.isfinite(r_bar)
        or not math.isfinite(r_max)
        or pool_size < 10
        or n_anchors <= 0
    ):
        return _fallback_policy(
            embedder=embedder or "tfidf",
            n_anchors=n_anchors if n_anchors is not None else 0,
            anchors=anchor_list,
            r_bar=r_bar if r_bar is not None else 0.0,
            max_age=max_age,
            rarity_source=eff_rarity_source,
            bounds=bounds,
            base_weights=base_weights,
        )

    arr = np.asarray(sims, dtype=float)
    if arr.ndim != 1 or arr.size == 0 or not np.all(np.isfinite(arr)):
        return _fallback_policy(
            embedder=embedder,
            n_anchors=n_anchors,
            anchors=anchor_list,
            r_bar=r_bar,
            max_age=max_age,
            rarity_source=eff_rarity_source,
            bounds=bounds,
            base_weights=base_weights,
        )

    # Degenerate distribution (all similarities identical, MAD == 0 and std == 0)
    if float(np.ptp(arr)) == 0.0:
        return _fallback_policy(
            embedder=embedder,
            n_anchors=n_anchors,
            anchors=anchor_list,
            r_bar=r_bar,
            max_age=max_age,
            rarity_source=eff_rarity_source,
            bounds=bounds,
            base_weights=base_weights,
        )

    fired: list[str] = []
    r_bar_f = float(r_bar)
    noise_floor = float(NOISE_FLOOR.get(embedder, 0.10))

    # 1. Target retention & relevance floor (§5.2)
    target_keep = clamp(
        0.55 - 0.35 * r_bar_f,
        bounds.target_keep[0],
        bounds.target_keep[1],
        "target_keep",
        fired,
    )
    floor_target = float(np.quantile(arr, 1.0 - target_keep))
    abs_floor = clamp(
        floor_target,
        noise_floor,
        bounds.abs_floor_max,
        "abs_floor",
        fired,
    )

    # 2. Robust z cut — tighter (less negative, higher floor) as r_bar rises.
    # Resolves README open question #1: original -(2.5 + r_bar) inverted tightness.
    modz_cut = clamp(
        -(3.5 - 1.0 * r_bar_f),
        bounds.modz_cut[0],
        bounds.modz_cut[1],
        "modz_cut",
        fired,
    )
    med = float(np.median(arr))
    mad = float(np.median(np.abs(arr - med)))
    if mad > 0.0:
        scale = mad / 0.6745
    else:
        scale = float(np.std(arr))
    modz_floor = med + modz_cut * scale

    # 3. IQR fence multiplier — loosened slightly on larger pools
    iqr_mult = clamp(
        1.5 + 0.5 * math.log10(pool_size / 50.0),
        bounds.iqr_mult[0],
        bounds.iqr_mult[1],
        "iqr_mult",
        fired,
    )
    q1, q3 = (float(v) for v in np.quantile(arr, [0.25, 0.75]))
    iqr_floor = q1 - iqr_mult * (q3 - q1)

    # 4. Effective similarity cut: strictest (highest) of the three
    rule_floors = [
        ("iqr_floor", iqr_floor),
        ("modz_floor", modz_floor),
        ("abs_floor", abs_floor),
    ]
    tie_priority = {"iqr_floor": 0, "modz_floor": 1, "abs_floor": 2}
    bound_rule, effective_cut = max(rule_floors, key=lambda kv: (kv[1], tie_priority[kv[0]]))

    # 5. Anchor coverage gate (§5.2)
    raw_hits = 1 if n_anchors <= 2 else math.ceil(0.5 * n_anchors)
    min_anchor_hits = int(
        clamp(raw_hits, bounds.min_anchor_hits[0], bounds.min_anchor_hits[1], "min_anchor_hits", fired)
    )

    # 6. Ranking weights with intent multipliers (§5.2)
    flags = set(intent_flags or ())
    w_rel = float(base_weights.relevance)
    w_imp = float(base_weights.impact)
    w_rec = float(base_weights.recency)
    if "foundational" in flags or "historical" in flags:
        w_rec *= 0.3
        w_imp *= 1.6
    if "recency" in flags:
        w_rec *= 1.8
        w_imp *= 0.7
    if "review" in flags:
        w_imp *= 1.3
    total = w_rel + w_imp + w_rec
    if total > 0.0:
        w_rel /= total
        w_imp /= total
        w_rec /= total
    w_rel_clamped = clamp(w_rel, bounds.w_rel[0], bounds.w_rel[1], "w_rel", fired)
    if w_rel_clamped != w_rel:
        rem_old = w_imp + w_rec
        rem_new = 1.0 - w_rel_clamped
        if rem_old > 0.0:
            w_imp = w_imp * (rem_new / rem_old)
            w_rec = w_rec * (rem_new / rem_old)
        else:
            w_imp = rem_new * 0.5
            w_rec = rem_new * 0.5
        w_rel = w_rel_clamped

    # 7. Year window clamp
    max_age_clamped = int(clamp(int(max_age), bounds.max_age[0], bounds.max_age[1], "max_age", fired))

    return Policy(
        mode="adaptive",
        rarity_source=eff_rarity_source,
        n_anchors=int(n_anchors),
        anchors=anchor_list,
        r_bar=round(r_bar_f, 6),
        target_keep=round(target_keep, 6),
        abs_floor=round(abs_floor, 6),
        modz_cut=round(modz_cut, 6),
        iqr_mult=round(iqr_mult, 6),
        effective_cut=round(effective_cut, 6),
        min_anchor_hits=min_anchor_hits,
        weights=Weights(
            relevance=round(w_rel, 6),
            impact=round(w_imp, 6),
            recency=round(w_rec, 6),
        ),
        max_age=max_age_clamped,
        clamps_fired=fired,
        bound_rule=bound_rule,
    )
