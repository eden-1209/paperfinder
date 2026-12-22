"""§7: eligibility rules, applied in spec order, counting each drop."""
from __future__ import annotations

import datetime
import re

from . import text
from .config import MIN_ABSTRACT_WORDS, NON_RESEARCH_TYPES

_NON_RESEARCH_RE = re.compile(
    r"\b(" + "|".join(re.escape(t) for t in sorted(NON_RESEARCH_TYPES)) + r")\b"
)


def _is_non_english(language: str, title: str, abstract: str) -> bool:
    if language:
        lang = language.strip().lower()
        return not (lang == "en" or lang.startswith(("en-", "en_", "eng")) or lang == "english")
    # Metadata absent: drop only if text is predominantly non-Latin script.
    sample = f"{title} {abstract}"
    letters = [ch for ch in sample if ch.isalpha()]
    if len(letters) < 20:
        return False
    non_latin = sum(1 for ch in letters if ord(ch) > 0x024F)
    return (non_latin / len(letters)) > 0.30


def _is_non_research_type(pub_type: str) -> bool:
    if not pub_type:
        return False
    low = pub_type.strip().lower()
    if "article" in low:
        return False
    return bool(_NON_RESEARCH_RE.search(low))


def apply_filters(
    papers: list,
    max_age: int,
    oa_only: bool = False,
    *,
    current_year: int | None = None,
) -> tuple[list, dict]:
    """Filter candidate papers in the exact §7 order, recording drop counts."""
    year_now = current_year if current_year is not None else datetime.date.today().year
    counts: dict[str, int] = {
        "empty_title": 0,
        "short_abstract": 0,
        "too_old": 0,
        "retracted": 0,
        "non_english": 0,
        "non_research_type": 0,
        "not_oa": 0,
    }
    kept: list = []

    for p in papers:
        title = text.clean(p.title)
        if not title:
            counts["empty_title"] += 1
            continue

        abstract = text.clean(p.abstract)
        if len(abstract.split()) < MIN_ABSTRACT_WORDS:
            counts["short_abstract"] += 1
            continue

        if p.year is None or p.year < 1900 or p.year > year_now + 1 or (year_now - p.year) > max_age:
            counts["too_old"] += 1
            continue

        if p.is_retracted:
            counts["retracted"] += 1
            continue

        if _is_non_english(p.language, title, abstract):
            counts["non_english"] += 1
            continue

        if _is_non_research_type(p.pub_type):
            counts["non_research_type"] += 1
            continue

        if oa_only and not (p.is_oa or bool(p.pdf_url)):
            counts["not_oa"] += 1
            continue

        kept.append(p)

    return kept, {k: v for k, v in counts.items() if v > 0}
