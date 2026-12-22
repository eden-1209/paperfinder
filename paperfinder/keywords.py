"""§4: extraction, role flags, rarity, anchors; §14: retrieval query builder."""
from __future__ import annotations

import datetime
import functools
import json
import math
import re
import statistics
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Callable

from . import text

Role = Enum("Role", "entity method outcome domain intent generic")
ROLE_WEIGHT = {
    Role.entity: 1.0,
    Role.method: 0.7,
    Role.outcome: 0.8,
    Role.domain: 0.5,
    Role.intent: 0.0,
    Role.generic: 0.2,
}

INTENT_LEXICON = {
    "review", "survey", "overview", "state of the art", "recent", "latest",
    "foundational", "seminal", "historical", "benchmark", "comparison", "tutorial",
}
METHOD_LEXICON = {
    "network", "model", "algorithm", "regression", "classification", "sequencing",
    "spectroscopy", "assay", "simulation", "transformer", "embedding",
}
OUTCOME_LEXICON = {
    "prediction", "detection", "yield", "mortality", "accuracy", "survival",
    "risk", "efficacy", "toxicity", "loss",
}
DOMAIN_LEXICON = {
    "patient", "astronaut", "mouse", "cell", "soil", "ocean", "student", "firm",
    "market",
}
GENERIC_LEXICON = {
    "effect", "impact", "role", "study", "analysis", "approach", "factor",
    "change", "relationship",
}

_ZIPF_MAX = 7.5
_UNKNOWN_ZIPF = 1.0
_DATA_FILE = Path(__file__).parent / "data" / "freq_table.json"


@dataclass
class KeywordFlag:
    phrase: str
    tokens: list[str]
    rarity: float
    role: Role
    weight: float
    is_anchor: bool = False


@functools.lru_cache(maxsize=1)
def load_freq_table() -> dict[str, float]:
    """Load the bundled static Zipf frequency table (~50k terms, §4.4)."""
    if not _DATA_FILE.exists():
        return {}
    try:
        data = json.loads(_DATA_FILE.read_text("utf-8"))
        return {str(k): float(v) for k, v in data.items()}
    except (OSError, ValueError, TypeError):
        return {}


def _static_rarity(tokens: list[str], freq_table: dict[str, float]) -> float:
    """Cold-start rarity: 1 - normalised Zipf frequency averaged over tokens (§4.4)."""
    if not tokens:
        return 0.0
    vals: list[float] = []
    for tok in tokens:
        zipf = freq_table.get(tok)
        if zipf is None:
            zipf = freq_table.get(text.stem(tok), _UNKNOWN_ZIPF)
        norm_zipf = min(max(zipf / _ZIPF_MAX, 0.0), 1.0)
        vals.append(1.0 - norm_zipf)
    return float(sum(vals) / len(vals))


def _contains_subseq(haystack: list[str], needle: list[str]) -> bool:
    if not needle or len(needle) > len(haystack):
        return False
    n = len(needle)
    first = needle[0]
    limit = len(haystack) - n + 1
    for i in range(limit):
        if haystack[i] == first and haystack[i:i + n] == needle:
            return True
    return False


def _token_in_lexicon(tok: str, lex: set[str]) -> bool:
    return tok in lex or text.stem(tok) in lex


def _coerce_role(value) -> Role | None:
    if isinstance(value, Role):
        return value
    if isinstance(value, str):
        return Role.__members__.get(value.strip().lower())
    return None


def classify_role(phrase: str, role_classifier: Callable | None = None) -> Role:
    """Lexical role classification in spec order (§4.3):
    intent -> method -> outcome -> domain -> generic -> entity.

    An optional role_classifier callable is consulted only to disambiguate
    entity/generic results; exceptions or None preserve the lexical role.
    """
    raw_toks = text.tokenize(phrase)
    norm_phrase = " ".join(raw_toks)
    stemmed = [text.stem(t) for t in raw_toks]
    stem_phrase = " ".join(stemmed)

    lexical: Role | None = None
    if norm_phrase in INTENT_LEXICON or stem_phrase in INTENT_LEXICON or "state of the art" in norm_phrase:
        lexical = Role.intent
    elif norm_phrase in METHOD_LEXICON or stem_phrase in METHOD_LEXICON:
        lexical = Role.method
    elif norm_phrase in OUTCOME_LEXICON or stem_phrase in OUTCOME_LEXICON:
        lexical = Role.outcome
    elif norm_phrase in DOMAIN_LEXICON or stem_phrase in DOMAIN_LEXICON:
        lexical = Role.domain
    elif norm_phrase in GENERIC_LEXICON or stem_phrase in GENERIC_LEXICON:
        lexical = Role.generic

    if lexical is None and raw_toks:
        if any(_token_in_lexicon(t, INTENT_LEXICON) for t in raw_toks):
            lexical = Role.intent
        elif any(_token_in_lexicon(t, METHOD_LEXICON) for t in raw_toks):
            lexical = Role.method
        elif any(_token_in_lexicon(t, OUTCOME_LEXICON) for t in raw_toks):
            lexical = Role.outcome
        elif _token_in_lexicon(raw_toks[-1], DOMAIN_LEXICON):
            lexical = Role.domain
        elif all(_token_in_lexicon(t, GENERIC_LEXICON) for t in raw_toks):
            lexical = Role.generic
        else:
            lexical = Role.entity
    elif lexical is None:
        lexical = Role.entity

    if role_classifier is not None and lexical in (Role.entity, Role.generic):
        try:
            override = _coerce_role(role_classifier(phrase))
            if override is not None:
                return override
        except Exception:
            pass
    return lexical


def extract_keyphrases(topic: str, top: int = 12) -> list[str]:
    """Score freq*(1+0.5*(n-1)); drop token subsets of already-kept phrases (§4.1)."""
    grams = text.ngrams(topic, n_max=3)
    if not grams:
        return []

    counts: dict[tuple[str, ...], int] = {}
    surface: dict[tuple[str, ...], str] = {}
    first_pos: dict[tuple[str, ...], int] = {}
    for idx, g in enumerate(grams):
        toks = g.split()
        key = tuple(text.stem(t) for t in toks)
        counts[key] = counts.get(key, 0) + 1
        if key not in surface:
            surface[key] = g
            first_pos[key] = idx

    scored = [
        (counts[k] * (1.0 + 0.5 * (len(k) - 1)), first_pos[k], surface[k], k)
        for k in counts
    ]
    scored.sort(key=lambda item: (-item[0], item[1], item[2]))

    kept: list[str] = []
    kept_sets: list[frozenset[str]] = []
    for _score, _pos, phrase, key in scored:
        kset = frozenset(key)
        # Skip subsets and overlapping sliding windows (e.g. "neural network molecular"
        # when "graph neural network" is already kept) so anchors stay clean (§4.1, §14).
        if any(kset & existing for existing in kept_sets):
            continue
        kept.append(phrase)
        kept_sets.append(kset)
        if len(kept) >= top:
            break
    return kept


def flag_keyphrases(
    phrases: list[str],
    pool_texts: list[str] | None = None,
    role_classifier: Callable | None = None,
) -> list[KeywordFlag]:
    """Assign role, weight, and rarity. Uses static Zipf table when pool < 10,
    otherwise normalised pool IDF (§4.4)."""
    if not phrases:
        return []

    use_pool = pool_texts is not None and len(pool_texts) >= 10
    tokenized_phrases = [[text.stem(t) for t in text.tokenize(p)] for p in phrases]

    if use_pool:
        docs = [[text.stem(t) for t in text.tokenize(text.clean(d))] for d in pool_texts]
        n_docs = len(docs)
        raw_idfs: list[float] = []
        for toks in tokenized_phrases:
            df = sum(1 for doc in docs if _contains_subseq(doc, toks))
            raw_idfs.append(math.log((1.0 + n_docs) / (1.0 + df)) + 1.0)
        max_idf = max(raw_idfs) if raw_idfs else 1.0
        rarities = [v / max_idf if max_idf > 0 else 0.0 for v in raw_idfs]
    else:
        freq_table = load_freq_table()
        rarities = [_static_rarity(toks, freq_table) for toks in tokenized_phrases]

    flags: list[KeywordFlag] = []
    for phrase, toks, rarity in zip(phrases, tokenized_phrases, rarities):
        role = classify_role(phrase, role_classifier=role_classifier)
        flags.append(KeywordFlag(
            phrase=phrase,
            tokens=toks,
            rarity=round(min(max(rarity, 0.0), 1.0), 6),
            role=role,
            weight=ROLE_WEIGHT[role],
            is_anchor=False,
        ))
    return flags


def select_anchors(flags: list[KeywordFlag]) -> list[KeywordFlag]:
    """§4.5: exclude intent/generic; keep weight>=0.7 and rarity>=median;
    sort by rarity*weight, keep up to 5 (minimum 1 if any qualify)."""
    for f in flags:
        f.is_anchor = False

    remaining = [f for f in flags if f.role not in (Role.intent, Role.generic)]
    if not remaining:
        return []

    med = statistics.median(f.rarity for f in remaining)
    qualifying = [f for f in remaining if f.weight >= 0.7 and f.rarity >= med]
    if not qualifying:
        return []

    qualifying.sort(key=lambda f: (-(f.rarity * f.weight), -f.rarity, f.phrase))
    chosen = qualifying[:5]
    for f in chosen:
        f.is_anchor = True
    return chosen


def count_anchor_hits(title: str, abstract: str, anchors: list[KeywordFlag]) -> int:
    """Count anchors matched verbatim on stemmed tokens in title + abstract (§5.2)."""
    if not anchors:
        return 0
    haystack = [text.stem(t) for t in text.tokenize(f"{text.clean(title)} {text.clean(abstract)}")]
    return sum(1 for a in anchors if _contains_subseq(haystack, a.tokens))


def build_query(topic: str, top: int = 8) -> str:
    """§14: top content words by frequency, restored to original order. No bigrams."""
    raw = [t for t in text.tokenize(topic) if len(t) >= 3 and t not in text.STOPWORDS]
    if not raw:
        return " ".join(text.tokenize(topic)[:top])

    # Drop pure intent words when substantive terms exist so API queries stay focused.
    non_intent = [t for t in raw if not _token_in_lexicon(t, INTENT_LEXICON)]
    words = non_intent if non_intent else raw

    counts: dict[str, int] = {}
    first_pos: dict[str, int] = {}
    surface: dict[str, str] = {}
    for idx, w in enumerate(words):
        key = text.stem(w)
        counts[key] = counts.get(key, 0) + 1
        if key not in first_pos:
            first_pos[key] = idx
            surface[key] = w

    ranked = sorted(counts.keys(), key=lambda k: (-counts[k], first_pos[k], surface[k]))
    chosen = ranked[:top]
    chosen.sort(key=lambda k: first_pos[k])
    return " ".join(surface[k] for k in chosen)


def detect_intent_flags(topic: str) -> set[str]:
    """Detect ranking-weight intent flags (§5.1 / §5.2)."""
    toks = text.tokenize(topic)
    norm = " ".join(toks)
    stems = {text.stem(t) for t in toks}
    flags: set[str] = set()
    if stems & {"review", "survey", "overview"} or "state of the art" in norm or "meta analysis" in norm:
        flags.add("review")
    if stems & {"recent", "latest", "newest", "emerging"} or "state of the art" in norm:
        flags.add("recency")
    if stems & {"foundational", "seminal", "classic", "landmark", "pioneering"}:
        flags.add("foundational")
    if stems & {"historical", "history", "origin"}:
        flags.add("historical")
    return flags


def derive_max_age(
    topic: str,
    default: int = 30,
    current_year: int | None = None,
) -> tuple[int, bool]:
    """Conservatively parse an explicit year or window from the topic (§5.2).
    Returns (max_age, derived_from_topic)."""
    year_now = current_year if current_year is not None else datetime.date.today().year
    low = text.fold(topic)

    # "past decade" / "last decade"
    if re.search(r"\b(past|last)\s+decade\b", low):
        return 10, True

    # "last N years" / "past N years"
    m = re.search(r"\b(last|past)\s+(\d{1,3})\s+years?\b", low)
    if m:
        return int(m.group(2)), True

    # "since YYYY"
    m = re.search(r"\bsince\s+(19\d{2}|20\d{2}|2100)\b", low)
    if m:
        start = int(m.group(1))
        return max(1, year_now - start), True

    # "YYYY-YYYY" or "YYYY to YYYY"
    m = re.search(r"\b(19\d{2}|20\d{2}|2100)\s*(?:-|to)\s*(19\d{2}|20\d{2}|2100)\b", low)
    if m:
        y1, y2 = int(m.group(1)), int(m.group(2))
        start = min(y1, y2)
        return max(1, year_now - start), True

    return default, False
