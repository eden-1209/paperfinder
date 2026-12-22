"""§9: exact DOI/title, then cosine >= DUP_COSINE (O(n^2), pools under a few thousand).
Keep the record with the higher citations / max(1, age)."""
from __future__ import annotations

import datetime

import numpy as np

from . import text
from .config import DUP_COSINE


def _impact_rate(paper, year_now: int) -> float:
    if paper.citations is None:
        return -1.0  # prefer records with known citation counts on ties with None
    age = max(1, year_now - paper.year) if paper.year is not None else 1
    return float(paper.citations) / float(age)


def _prefer_key(paper, year_now: int) -> tuple:
    return (
        _impact_rate(paper, year_now),
        1 if paper.pdf_url else 0,
        1 if paper.is_oa else 0,
        len(paper.abstract or ""),
        text.norm_title(paper.title),
    )


def dedupe(
    papers: list,
    vectors: np.ndarray | None = None,
    *,
    current_year: int | None = None,
    return_indices: bool = False,
):
    """Collapse exact (normalised DOI or title) and fuzzy (abstract cosine >= DUP_COSINE)
    duplicates. Fuzzy matching is O(n^2), suited to candidate pools under a few thousand.

    When return_indices=True, returns (kept_papers, removed_count, kept_indices).
    """
    if not papers:
        return ([], 0, []) if return_indices else ([], 0)

    year_now = current_year if current_year is not None else datetime.date.today().year
    n = len(papers)
    order = sorted(range(n), key=lambda i: _prefer_key(papers[i], year_now), reverse=True)

    seen_dois: set[str] = set()
    seen_titles: set[str] = set()
    exact_kept_idx: list[int] = []

    for idx in order:
        p = papers[idx]
        doi = text.norm_doi(p.doi)
        title = text.norm_title(p.title)
        if (doi and doi in seen_dois) or (title and title in seen_titles):
            continue
        if doi:
            seen_dois.add(doi)
        if title:
            seen_titles.add(title)
        exact_kept_idx.append(idx)

    # Fuzzy duplicate pass using L2-normalised pairwise cosine >= DUP_COSINE (O(n^2)).
    if vectors is not None and len(exact_kept_idx) > 1:
        mat = np.asarray(vectors, dtype=np.float32)
        if mat.shape[0] == n and mat.size > 0:
            sub = mat[exact_kept_idx]
            norms = np.linalg.norm(sub, axis=1, keepdims=True)
            safe = np.where(norms > 1e-12, norms, 1.0)
            normed = sub / safe
            sims = normed @ normed.T

            final_idx: list[int] = []
            kept_positions: list[int] = []
            for pos, orig_idx in enumerate(exact_kept_idx):
                is_dup = False
                for prev_pos in kept_positions:
                    if float(sims[pos, prev_pos]) >= DUP_COSINE:
                        is_dup = True
                        break
                if not is_dup:
                    kept_positions.append(pos)
                    final_idx.append(orig_idx)
            kept_idx = final_idx
        else:
            kept_idx = exact_kept_idx
    else:
        kept_idx = exact_kept_idx

    # Restore original relative order (ranking stage orders monotonically by score).
    kept_idx.sort()
    kept = [papers[i] for i in kept_idx]
    removed = n - len(kept)
    if return_indices:
        return kept, removed, kept_idx
    return kept, removed
