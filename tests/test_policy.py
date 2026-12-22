import math

import numpy as np
import pytest

from paperfinder import policy
from paperfinder.config import NOISE_FLOOR, Bounds

SYNTH_SIMS = np.linspace(0.20, 0.80, 60)


@pytest.mark.parametrize(
    "n_anchors,r_bar,pool_size,expected_target,expected_modz,expected_hits",
    [
        (1, 0.85, 50, 0.2525, -2.65, 1),
        (2, 0.20, 50, 0.48, -3.30, 1),
        (3, 0.50, 50, 0.375, -3.00, 2),
        (5, 0.90, 500, 0.235, -2.60, 3),
        (8, 0.10, 10, 0.515, -3.40, 3),  # min_anchor_hits clamped from 4 to 3
    ],
)
def test_table_driven_policy(n_anchors, r_bar, pool_size, expected_target, expected_modz, expected_hits):
    pol = policy.derive_policy(
        n_anchors=n_anchors,
        r_bar=r_bar,
        r_max=min(1.0, r_bar + 0.05),
        sims=SYNTH_SIMS,
        intent_flags=set(),
        pool_size=pool_size,
        embedder="model2vec",
    )
    assert pol.mode == "adaptive"
    assert pol.target_keep == pytest.approx(expected_target, abs=1e-5)
    assert pol.modz_cut == pytest.approx(expected_modz, abs=1e-5)
    assert pol.min_anchor_hits == expected_hits


def test_specific_vs_broad():
    specific = policy.derive_policy(3, 0.9, 0.95, SYNTH_SIMS, set(), 60, "model2vec")
    broad = policy.derive_policy(3, 0.2, 0.30, SYNTH_SIMS, set(), 60, "model2vec")
    assert specific.target_keep < broad.target_keep
    assert specific.abs_floor > broad.abs_floor
    # Tighter (less negative) modz_cut for specific queries (README open question #1).
    assert specific.modz_cut > broad.modz_cut
    assert specific.effective_cut >= broad.effective_cut


def test_foundational_shifts_weights():
    base = policy.derive_policy(3, 0.5, 0.6, SYNTH_SIMS, set(), 50, "model2vec")
    found = policy.derive_policy(3, 0.5, 0.6, SYNTH_SIMS, {"foundational"}, 50, "model2vec")
    assert found.weights.impact > base.weights.impact
    assert found.weights.recency < base.weights.recency
    assert found.weights.relevance >= 0.50
    assert (found.weights.relevance + found.weights.impact + found.weights.recency) == pytest.approx(1.0, abs=1e-4)

    # With base weights where intent multipliers push raw w_rel below 0.50, clamp must hold.
    from paperfinder.config import Weights
    low_rel = policy.derive_policy(
        3, 0.5, 0.6, SYNTH_SIMS, {"foundational"}, 50, "model2vec",
        base_weights=Weights(relevance=0.40, impact=0.35, recency=0.25),
    )
    assert low_rel.weights.relevance == pytest.approx(0.50, abs=1e-5)
    assert "w_rel" in low_rel.clamps_fired
    assert (low_rel.weights.relevance + low_rel.weights.impact + low_rel.weights.recency) == pytest.approx(1.0, abs=1e-4)


def test_clamps_recorded():
    bounds = Bounds()
    # Test every single clamp boundary directly (README open question #4).
    cases = [
        ("target_keep", 0.01, bounds.target_keep[0], bounds.target_keep[1], 0.15),
        ("target_keep", 0.99, bounds.target_keep[0], bounds.target_keep[1], 0.60),
        ("abs_floor", 0.05, NOISE_FLOOR["model2vec"], bounds.abs_floor_max, 0.30),
        ("abs_floor", 0.95, NOISE_FLOOR["model2vec"], bounds.abs_floor_max, 0.75),
        ("modz_cut", -5.0, bounds.modz_cut[0], bounds.modz_cut[1], -4.0),
        ("modz_cut", -1.0, bounds.modz_cut[0], bounds.modz_cut[1], -2.0),
        ("iqr_mult", 0.5, bounds.iqr_mult[0], bounds.iqr_mult[1], 1.0),
        ("iqr_mult", 3.5, bounds.iqr_mult[0], bounds.iqr_mult[1], 2.5),
        ("min_anchor_hits", 4, bounds.min_anchor_hits[0], bounds.min_anchor_hits[1], 3),
        ("w_rel", 0.30, bounds.w_rel[0], bounds.w_rel[1], 0.50),
        ("w_rel", 0.95, bounds.w_rel[0], bounds.w_rel[1], 0.85),
        ("max_age", 0, bounds.max_age[0], bounds.max_age[1], 1),
        ("max_age", 120, bounds.max_age[0], bounds.max_age[1], 60),
    ]
    for name, val, lo, hi, expected in cases:
        fired = []
        assert policy.clamp(val, lo, hi, name, fired) == expected
        assert fired == [name]

    # Also verify derive_policy() records clamps naturally and on extreme inputs.
    from paperfinder.config import Weights
    pol = policy.derive_policy(
        n_anchors=8,
        r_bar=1.8,
        r_max=1.8,
        sims=np.linspace(0.05, 0.95, 50000),
        intent_flags={"foundational"},
        pool_size=50000,
        embedder="model2vec",
        max_age=99,
        base_weights=Weights(relevance=0.40, impact=0.35, recency=0.25),
    )
    for expected_clamp in ("target_keep", "abs_floor", "modz_cut", "iqr_mult", "min_anchor_hits", "w_rel", "max_age"):
        assert expected_clamp in pol.clamps_fired


def test_degenerate_inputs_fallback():
    cases = [
        (3, 0.5, 0.6, np.full(20, 0.5), 20),      # identical similarities (MAD == 0, std == 0)
        (3, 0.5, 0.6, np.linspace(0.2, 0.7, 5), 5),  # pool_size < 10
        (0, 0.0, 0.0, SYNTH_SIMS, 60),            # zero anchors
        (3, float("nan"), 0.5, SYNTH_SIMS, 60),   # NaN r_bar
        (3, 0.5, 0.6, None, 60),                  # missing sims
    ]
    for n_anchors, r_bar, r_max, sims, pool_size in cases:
        pol = policy.derive_policy(n_anchors, r_bar, r_max, sims, set(), pool_size, "model2vec")
        assert pol.mode == "fallback"
        assert pol.min_anchor_hits == 0
        assert pol.abs_floor == NOISE_FLOOR["model2vec"]
        assert math.isfinite(pol.effective_cut)
        assert math.isfinite(pol.modz_cut)
        assert math.isfinite(pol.iqr_mult)

    # modified_z MAD=0 fallback to standard z and to zeros
    assert np.allclose(policy.modified_z(np.full(5, 0.5)), 0.0)
    z = policy.modified_z(np.array([0.0, 0.5, 0.5, 0.5, 1.0]))
    assert np.all(np.isfinite(z))
    assert z[0] < 0 < z[-1]


def test_monotonic_in_r_bar():
    r_values = np.linspace(0.0, 1.0, 21)
    policies = [policy.derive_policy(3, float(r), float(r), SYNTH_SIMS, set(), 60, "model2vec") for r in r_values]
    for a, b in zip(policies, policies[1:]):
        assert b.target_keep <= a.target_keep + 1e-9
        assert b.abs_floor >= a.abs_floor - 1e-9
        assert b.modz_cut >= a.modz_cut - 1e-9
