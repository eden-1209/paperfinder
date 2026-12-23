"""1 RPS with key; optional only (spec §6)."""
from __future__ import annotations

import json
import logging
import os
import urllib.parse

from .. import text
from .base import Paper, fetch_cached, safe_http_url, safe_int

log = logging.getLogger(__name__)

_FIELDS = "title,abstract,year,venue,externalIds,url,openAccessPdf,isOpenAccess,citationCount,publicationTypes"


def parse_s2_json(data: bytes) -> list[Paper]:
    payload = json.loads(data.decode("utf-8", errors="replace"))
    items = payload.get("data") or []
    papers: list[Paper] = []
    for item in items:
        title = text.clean(item.get("title"))
        if not title:
            continue
        abstract = text.clean(item.get("abstract"))
        year = safe_int(item.get("year"))
        venue = text.clean(item.get("venue"))
        ext = item.get("externalIds") or {}
        doi = text.norm_doi(ext.get("DOI"))
        citations = safe_int(item.get("citationCount"))
        oa_pdf = item.get("openAccessPdf") or {}
        pdf_url = safe_http_url(oa_pdf.get("url"))
        is_oa = bool(item.get("isOpenAccess")) or bool(pdf_url)
        pt_list = item.get("publicationTypes") or []
        pub_type = ", ".join(str(x) for x in pt_list if x)
        url = safe_http_url(item.get("url")) or (f"https://doi.org/{doi}" if doi else "")
        is_retracted = "retraction" in pub_type.lower() or "retracted" in pub_type.lower()

        authors = [
            text.clean(a.get("name"))
            for a in (item.get("authors") or [])
            if isinstance(a, dict) and text.clean(a.get("name"))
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
            source="semanticscholar",
            pub_type=pub_type,
            language="",
            is_retracted=is_retracted,
            is_oa=is_oa,
            authors=authors,
        ))
    return papers


class SemanticScholar:
    name = "semanticscholar"
    requires_key = True

    def __init__(
        self,
        api_key: str | None = None,
        user_agent: str = "paperfinder/0.1 (open-access research finder)",
        timeout: int = 30,
        tries: int = 3,
        use_cache: bool = False,
        cache_dir: str = ".cache",
    ):
        self.api_key = (
            api_key
            or os.environ.get("SEMANTICSCHOLAR_API_KEY")
            or os.environ.get("S2_API_KEY")
            or None
        )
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
            log.warning("semanticscholar skipped: missing api_key")
            return []
        try:
            params = urllib.parse.urlencode({
                "query": query,
                "limit": max(1, min(int(limit), 100)),
                "fields": _FIELDS,
            })
            url = f"https://api.semanticscholar.org/graph/v1/paper/search?{params}"
            headers = {"x-api-key": self.api_key}
            data, err, cached = fetch_cached(
                self.name, query, int(limit), url, self.user_agent,
                timeout=self.timeout, tries=self.tries, headers=headers,
                use_cache=self.use_cache, cache_dir=self.cache_dir,
            )
            self.last_cached = cached
            if data is None:
                self.last_error = err or "empty response"
                return []
            return parse_s2_json(data)
        except Exception as e:
            self.last_error = str(e)
            log.warning("semanticscholar search failed: %s", e)
            return []
