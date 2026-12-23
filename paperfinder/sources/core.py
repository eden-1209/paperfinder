"""Open-access aggregator (spec §6)."""
from __future__ import annotations

import json
import logging
import os
import urllib.parse

from .. import text
from .base import Paper, fetch_cached, safe_http_url, safe_int

log = logging.getLogger(__name__)


def parse_core_json(data: bytes) -> list[Paper]:
    payload = json.loads(data.decode("utf-8", errors="replace"))
    results = payload.get("results") or []
    papers: list[Paper] = []
    for item in results:
        title = text.clean(item.get("title"))
        if not title:
            continue
        abstract = text.clean(item.get("abstract"))
        year = safe_int(item.get("yearPublished"))
        journals = item.get("journals") or []
        venue = ""
        if journals and isinstance(journals[0], dict):
            venue = text.clean(journals[0].get("title"))
        if not venue:
            venue = text.clean(item.get("publisher"))
        doi = text.norm_doi(item.get("doi"))
        citations = safe_int(item.get("citationCount"))
        lang_obj = item.get("language") or {}
        language = str(lang_obj.get("code") or "") if isinstance(lang_obj, dict) else str(lang_obj)
        pub_type = str(item.get("documentType") or "")
        pdf_url = safe_http_url(item.get("downloadUrl"))
        src_urls = item.get("sourceFulltextUrls") or []
        url = ""
        for u in src_urls:
            safe_u = safe_http_url(u)
            if safe_u:
                url = safe_u
                if not pdf_url and safe_u.lower().split("?")[0].endswith(".pdf"):
                    pdf_url = safe_u
                break
        if not url and doi:
            url = f"https://doi.org/{doi}"
        elif not url and pdf_url:
            url = pdf_url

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
            source="core",
            pub_type=pub_type,
            language=language,
            is_retracted=False,
            is_oa=True,
            authors=authors,
        ))
    return papers


class CORE:
    name = "core"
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
        self.api_key = api_key or os.environ.get("CORE_API_KEY") or None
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
            log.warning("core skipped: missing api_key")
            return []
        try:
            params = urllib.parse.urlencode({
                "q": query,
                "limit": max(1, min(int(limit), 100)),
            })
            url = f"https://api.core.ac.uk/v3/search/works/?{params}"
            headers = {"Authorization": f"Bearer {self.api_key}"}
            data, err, cached = fetch_cached(
                self.name, query, int(limit), url, self.user_agent,
                timeout=self.timeout, tries=self.tries, headers=headers,
                use_cache=self.use_cache, cache_dir=self.cache_dir,
            )
            self.last_cached = cached
            if data is None:
                self.last_error = err or "empty response"
                return []
            return parse_core_json(data)
        except Exception as e:
            self.last_error = str(e)
            log.warning("core search failed: %s", e)
            return []
