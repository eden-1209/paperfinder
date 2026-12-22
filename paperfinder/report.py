"""§11: text report and JSON. Policy is always included; components only with --explain."""
from __future__ import annotations

import json


def to_dict(result, explain: bool = False) -> dict:
    pol = result.policy
    if pol is not None:
        policy_dict = {
            "mode": pol.mode,
            "rarity_source": pol.rarity_source,
            "n_anchors": pol.n_anchors,
            "anchors": list(pol.anchors),
            "r_bar": round(float(pol.r_bar), 4),
            "target_keep": round(float(pol.target_keep), 4) if pol.target_keep is not None else None,
            "abs_floor": round(float(pol.abs_floor), 4),
            "modz_cut": round(float(pol.modz_cut), 4),
            "iqr_mult": round(float(pol.iqr_mult), 4),
            "effective_cut": round(float(pol.effective_cut), 4),
            "min_anchor_hits": int(pol.min_anchor_hits),
            "weights": {
                "relevance": round(float(pol.weights.relevance), 4),
                "impact": round(float(pol.weights.impact), 4),
                "recency": round(float(pol.weights.recency), 4),
            },
            "max_age": int(pol.max_age),
            "clamps_fired": list(pol.clamps_fired),
        }
        if explain:
            policy_dict["bound_rule"] = pol.bound_rule
    else:
        policy_dict = {}

    papers_out: list[dict] = []
    for idx, p in enumerate(result.papers, start=1):
        row = {
            "rank": idx,
            "title": p.title,
            "year": p.year,
            "venue": p.venue,
            "doi": p.doi,
            "url": p.url,
            "pdf_url": p.pdf_url,
            "citations": p.citations,
            "source": p.source,
            "similarity": round(float(p.similarity), 4),
            "anchor_hits": int(p.anchor_hits),
            "score": round(float(p.score), 4),
        }
        if explain:
            row["components"] = dict(p.components)
        papers_out.append(row)

    diag = dict(result.diagnostics or {})
    # Keep internal flags out of the default §11.2 schema so live vs cached runs match byte-for-byte.
    if not explain:
        diag.pop("all_sources_failed", None)
        if isinstance(diag.get("sources"), dict):
            diag["sources"] = {
                name: {k: v for k, v in info.items() if k != "cached"}
                for name, info in diag["sources"].items()
            }

    return {
        "query": dict(result.query or {}),
        "policy": policy_dict,
        "papers": papers_out,
        "diagnostics": diag,
    }


def to_json(result, explain: bool = False) -> str:
    return json.dumps(to_dict(result, explain=explain), indent=2, ensure_ascii=False)


def render_text(result) -> str:
    lines: list[str] = []
    q = result.query or {}
    pol = result.policy
    diag = result.diagnostics or {}

    lines.append(f"Topic: {q.get('topic', '')}")
    if q.get("retrieval_query"):
        lines.append(f"Query: {q['retrieval_query']}")

    if pol is not None:
        anchors_str = ", ".join(pol.anchors) if pol.anchors else "(none)"
        lines.append(
            f"Policy [{pol.mode} / rarity={pol.rarity_source}]: "
            f"anchors=({anchors_str}), r_bar={pol.r_bar:.3f}, "
            f"cut={pol.effective_cut:.3f} ({pol.bound_rule}), "
            f"min_hits={pol.min_anchor_hits}, max_age={pol.max_age}y"
        )
        lines.append(
            f"Weights: rel={pol.weights.relevance:.2f}, "
            f"impact={pol.weights.impact:.2f}, recency={pol.weights.recency:.2f}"
            + (f" | clamps={pol.clamps_fired}" if pol.clamps_fired else "")
        )

    lines.append("")
    if not result.papers:
        lines.append("No papers matched after filtering.")
    else:
        for idx, p in enumerate(result.papers, start=1):
            cites = f"{p.citations} cites" if p.citations is not None else "cites n/a"
            yr = str(p.year) if p.year is not None else "n/a"
            venue = p.venue or p.source or "unknown venue"
            lines.append(
                f"{idx:2d}. [{p.score:.3f}] {p.title} ({yr})"
            )
            lines.append(
                f"    {venue} | {p.source} | {cites} | "
                f"sim={p.similarity:.3f} | anchors={p.anchor_hits}"
            )
            if p.pdf_url:
                lines.append(f"    PDF: {p.pdf_url}")
            if p.doi:
                lines.append(f"    DOI: https://doi.org/{p.doi}")
            elif p.url:
                lines.append(f"    URL: {p.url}")

    lines.append("")
    removed = diag.get("removed") or {}
    lines.append(
        f"Diagnostics (embedder={diag.get('embedder', '?')}): "
        f"after_filters={diag.get('after_filters', 0)}, "
        f"anchor_gate_dropped={removed.get('anchor_gate', 0)}, "
        f"outliers_dropped={removed.get('topical_outliers', 0)}, "
        f"dupes_dropped={removed.get('duplicates', 0)}, "
        f"final={diag.get('final', len(result.papers))}"
    )
    filters = diag.get("filters") or {}
    if filters:
        f_summary = ", ".join(f"{k}={v}" for k, v in filters.items())
        lines.append(f"Filters dropped: {f_summary}")
    sources = diag.get("sources") or {}
    if sources:
        s_parts = []
        for name, info in sources.items():
            if "error" in info:
                s_parts.append(f"{name}=ERROR({info['error']})")
            else:
                tag = " (cached)" if info.get("cached") else ""
                s_parts.append(f"{name}={info.get('returned', 0)}{tag}")
        lines.append(f"Sources: {', '.join(s_parts)}")

    return "\n".join(lines)
