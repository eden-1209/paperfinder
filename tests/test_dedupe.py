import numpy as np

from paperfinder import dedupe, rank
from paperfinder.config import Weights
from paperfinder.sources.base import Paper


def test_doi_match():
    p1 = Paper(title="Paper A", doi="https://doi.org/10.1000/XYZ", year=2024, citations=5)
    p2 = Paper(title="Paper A publisher version", doi="10.1000/xyz", year=2024, citations=50)
    kept, removed = dedupe.dedupe([p1, p2], current_year=2026)
    assert removed == 1
    assert len(kept) == 1
    assert kept[0].citations == 50


def test_title_match():
    p1 = Paper(title="Bone Loss: A Study!", year=2023, citations=10)
    p2 = Paper(title="bone loss a study", year=2023, citations=30)
    kept, removed = dedupe.dedupe([p1, p2], current_year=2026)
    assert removed == 1
    assert kept[0].citations == 30


def test_fuzzy_match():
    p1 = Paper(title="Preprint Alpha", year=2024, citations=2)
    p2 = Paper(title="Published Beta", year=2024, citations=40)
    p3 = Paper(title="Distinct Gamma", year=2024, citations=1)
    # p1 and p2 cosine = 0.99 >= DUP_COSINE (0.97); p3 orthogonal
    vecs = np.array([
        [1.0, 0.0, 0.0],
        [0.99, 0.141, 0.0],
        [0.0, 0.0, 1.0],
    ], dtype=np.float32)
    kept, removed = dedupe.dedupe([p1, p2, p3], vectors=vecs, current_year=2026)
    assert removed == 1
    assert {p.title for p in kept} == {"Published Beta", "Distinct Gamma"}


def test_keeps_higher_impact():
    # Old paper with 100 cites / 10 yrs = 10/yr vs new paper with 15 cites / 1 yr = 15/yr
    old = Paper(title="Same Topic", year=2016, citations=100)
    new = Paper(title="Same Topic", year=2025, citations=15)
    kept, removed = dedupe.dedupe([old, new], current_year=2026)
    assert removed == 1
    assert kept[0].year == 2025


def test_landmark_winsorised_not_deleted():
    papers = [
        Paper(title=f"Paper {i}", year=2024, citations=10 + i, similarity=0.6)
        for i in range(10)
    ]
    landmark = Paper(title="Landmark 50k", year=2016, citations=50000, similarity=0.6)
    papers.append(landmark)
    ranked = rank.rank(papers, None, Weights(), top=5, current_year=2026)
    assert any(p.title == "Landmark 50k" for p in ranked)
    lm = next(p for p in ranked if p.title == "Landmark 50k")
    assert lm.components["impact"] == 1.0
