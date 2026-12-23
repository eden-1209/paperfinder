"""api_key param; retraction flags and OA locations (spec §6)."""
from __future__ import annotations

import json
import logging
import os
import urllib.parse

from .. import text
from ..config import is_valid_contact_email
from .base import Paper, fetch_cached, safe_http_url, safe_int

log = logging.getLogger(__name__)


def _reconstruct_abstract(inverted_index: dict | None) -> str:
    if not inverted_index or not isinstance(inverted_index, dict):
        return ""
    pos_word: list[tuple[int, str]] = []
    for word, positions in inverted_index.items():
        if not isinstance(positions, list):
            continue
        for pos in positions:
            if isinstance(pos, int):
                pos_word.append((pos, str(word)))
    if not pos_word:
        return ""
    pos_word.sort(key=lambda pair: pair[0])
    return text.clean(" ".join(w for _, w in pos_word))


def parse_openalex_json(data: bytes) -> list[Paper]:
    payload = json.loads(data.decode("utf-8", errors="replace"))
    results = payload.get("results") or []
    papers: list[Paper] = []
    for item in results:
        title = text.clean(item.get("display_name") or item.get("title"))
        if not title:
            continue
        abstract = _reconstruct_abstract(item.get("abstract_inverted_index"))
        year = safe_int(item.get("publication_year"))
        prim = item.get("primary_location") or {}
        src = prim.get("source") or {}
        venue = text.clean(src.get("display_name"))
        doi = text.norm_doi(item.get("doi"))
        citations = safe_int(item.get("cited_by_count"))
        pub_type = str(item.get("type") or "")
        language = str(item.get("language") or "")
        is_retracted = bool(item.get("is_retracted"))
        oa = item.get("open_access") or {}
        is_oa = bool(oa.get("is_oa"))
        best_oa = item.get("best_oa_location") or {}
        pdf_url = safe_http_url(best_oa.get("pdf_url"))
        if not pdf_url:
            for loc in item.get("locations") or []:
                if isinstance(loc, dict) and loc.get("is_oa"):
                    candidate = safe_http_url(loc.get("pdf_url"))
                    if candidate:
                        pdf_url = candidate
                        break
        url = (
            safe_http_url(prim.get("landing_page_url"))
            or (f"https://doi.org/{doi}" if doi else "")
            or safe_http_url(item.get("id"))
            or ""
        )
        authors = [
            text.clean((a.get("author") or {}).get("display_name"))
            for a in (item.get("authorships") or [])
            if isinstance(a, dict) and text.clean((a.get("author") or {}).get("display_name"))
        ]
        papers.append(Paper(
            title=title,
            abstract=abstract,
            year=year,
            venue=venue,
            doi=doi,
            url=url,
            pdf_url=pdf_url,
            citations=citations,
            source="openalex",
            pub_type=pub_type,
            language=language,
            is_retracted=is_retracted,
            is_oa=is_oa or bool(pdf_url),
            authors=authors,
        ))
    return papers


class OpenAlex:
    name = "openalex"
    requires_key = True

    def __init__(
        self,
        api_key: str | None = None,
        email: str | None = None,
        user_agent: str = "paperfinder/0.1 (open-access research finder)",
        timeout: int = 30,
        tries: int = 3,
        use_cache: bool = False,
        cache_dir: str = ".cache",
    ):
        self.api_key = api_key or os.environ.get("OPENALEX_API_KEY") or None
        self.email = email if is_valid_contact_email(email) else None
        self.user_agent = user_agent
        self.timeout = timeout
        self.tries = tries
        self.use_cache = use_cache
        self.cache_dir = cache_dir
        self.last_error: str | None = None
        self.last_cached: bool = False

    def search(self, query: str, limit: int) -> list[Paper]:
        self.last_error = None
        self.last_cached = False
        if not self.api_key:
            self.last_error = "missing api_key"
            log.warning("openalex skipped: missing api_key")
            return []
        try:
            qparams: dict[str, str | int] = {
                "search": query,
                "per-page": max(1, min(int(limit), 200)),
                "api_key": self.api_key,
            }
            if self.email:
                qparams["mailto"] = self.email
            url = f"https://api.openalex.org/works?{urllib.parse.urlencode(qparams)}"
            data, err, cached = fetch_cached(
                self.name, query, int(limit), url, self.user_agent,
                timeout=self.timeout, tries=self.tries,
                use_cache=self.use_cache, cache_dir=self.cache_dir,
            )
            self.last_cached = cached
            if data is None:
                self.last_error = err or "empty response"
                return []
            return parse_openalex_json(data)
        except Exception as e:
            self.last_error = str(e)
            log.warning("openalex search failed: %s", e)
            return []
