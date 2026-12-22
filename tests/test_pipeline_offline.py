import json
from pathlib import Path

import pytest

from paperfinder import embed, pipeline, report
from paperfinder.sources.base import Paper

FIXTURES = Path(__file__).parent / "fixtures"


def _load_fixture(name: str) -> tuple[str, int, list[Paper]]:
    data = json.loads((FIXTURES / name).read_text("utf-8"))
    papers = [Paper(**row) for row in data["papers"]]
    return data["topic"], data["current_year"], papers


def test_top5_ordering():
    for fname, expected_substrings in (
        (
            "pool_bones.json",
            ["Bone Density Loss", "Spaceflight", "Microgravity"],
        ),
        (
            "pool_gnn.json",
            ["Graph Neural Network", "Molecular"],
        ),
        (
            "pool_broad.json",
            ["Ocean Carbon Sequestration"],
        ),
    ):
        topic, year_now, papers = _load_fixture(fname)
        res = pipeline.run(
            topic,
            papers=papers,
            embedder=embed.TfidfEmbedder(),
            current_year=year_now,
            top=5,
        )
        assert len(res.papers) == 5
        # Monotonic score order (§10)
        scores = [p.score for p in res.papers]
        assert scores == sorted(scores, reverse=True)
        # All top-5 titles match the core domain (zero off-topic noise leaks through)
        for p in res.papers:
            assert any(sub.lower() in p.title.lower() for sub in expected_substrings), p.title
        # Snapshot exact deterministic top-5 ordering on repeated run
        res2 = pipeline.run(
            topic,
            papers=_load_fixture(fname)[2],
            embedder=embed.TfidfEmbedder(),
            current_year=year_now,
            top=5,
        )
        assert [p.title for p in res.papers] == [p.title for p in res2.papers]
        assert report.to_json(res, explain=True) == report.to_json(res2, explain=True)


def test_diagnostic_counts():
    topic, year_now, papers = _load_fixture("pool_bones.json")
    res = pipeline.run(
        topic,
        papers=papers,
        embedder=embed.TfidfEmbedder(),
        current_year=year_now,
        top=15,
    )
    diag = res.diagnostics
    assert diag["embedder"] == "tfidf"
    assert diag["filters"] == {
        "empty_title": 1,
        "short_abstract": 1,
        "too_old": 1,
        "retracted": 1,
        "non_english": 1,
        "non_research_type": 1,
    }
    assert diag["after_filters"] == 33
    assert diag["removed"]["duplicates"] == 2  # 1 DOI duplicate + 1 fuzzy preprint duplicate
    assert diag["removed"]["anchor_gate"] >= 1
    assert diag["final"] == len(res.papers)
    assert res.policy.mode == "adaptive"
    assert res.policy.rarity_source == "pool"

    # §11.2 schema: policy always present; components only with explain=True
    plain = json.loads(report.to_json(res, explain=False))
    assert "policy" in plain and "query" in plain and "papers" in plain and "diagnostics" in plain
    assert "components" not in plain["papers"][0]
    explained = json.loads(report.to_json(res, explain=True))
    assert "components" in explained["papers"][0]
    assert "relevance" in explained["papers"][0]["components"]
    assert "recency" in explained["papers"][0]["components"]


def test_landmark_survives_broad_pool():
    topic, year_now, papers = _load_fixture("pool_broad.json")
    res = pipeline.run(
        topic,
        papers=papers,
        embedder=embed.TfidfEmbedder(),
        current_year=year_now,
        top=5,
    )
    assert any("Landmark Synthesis" in p.title for p in res.papers)


@pytest.mark.network
def test_live_smoke():
    res = pipeline.run(
        "bone density loss in astronauts during microgravity spaceflight",
        sources="arxiv,europepmc,crossref,doaj",
        top=5,
        per_source=15,
        embedder=embed.TfidfEmbedder(),
    )
    assert len(res.papers) > 0
    for p in res.papers:
        if p.pdf_url:
            assert p.pdf_url.startswith(("http://", "https://"))
