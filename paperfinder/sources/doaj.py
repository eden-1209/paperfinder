"""Everything returned is open access; no citation counts (spec §6)."""
from __future__ import annotations

import json
import logging
import urllib.parse

from .. import text
from .base import Paper, fetch_cached, safe_http_url, safe_int

log = logging.getLogger(__name__)


def parse_doaj_json(data: bytes) -> list[Paper]:
    payload = json.loads(data.decode("utf-8", errors="replace"))
    results = payload.get("results") or []
    papers: list[Paper] = []
    for item in results:
        bib = item.get("bibjson") or {}
        title = text.clean(bib.get("title"))
        if not title:
            continue
        abstract = text.clean(bib.get("abstract"))
        year = safe_int(bib.get("year"))
        journal = bib.get("journal") or {}
        venue = text.clean(journal.get("title"))
        langs = journal.get("language") or []
        language = str(langs[0]) if langs else ""

        doi: str | None = None
        for ident in bib.get("identifier") or []:
            if isinstance(ident, dict) and str(ident.get("type") or "").lower() == "doi":
                doi = text.norm_doi(ident.get("id"))
                if doi:
                    break

        url = ""
        pdf_url: str | None = None
        for link in bib.get("link") or []:
            if not isinstance(link, dict):
                continue
            href = safe_http_url(link.get("url"))
            if not href:
                continue
            if not url and str(link.get("type") or "").lower() == "fulltext":
                url = href
            ctype = str(link.get("content_type") or "").lower()
            if not pdf_url and ("pdf" in ctype or href.lower().split("?")[0].endswith(".pdf")):
                pdf_url = href

        if not url and doi:
            url = f"https://doi.org/{doi}"

        authors = [
            text.clean(a.get("name"))
            for a in (bib.get("author") or [])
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
            citations=None,  # DOAJ provides no citation counts
            source="doaj",
            pub_type="article",
            language=language,
            is_retracted=False,
            is_oa=True,
            authors=authors,
        ))
    return papers


class DOAJ:
    name = "doaj"
    requires_key = False

    def __init__(
        self,
        user_agent: str = "paperfinder/0.1 (open-access research finder)",
        timeout: int = 30,
        tries: int = 3,
        use_cache: bool = False,
        cache_dir: str = ".cache",
    ):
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
        try:
            encoded = urllib.parse.quote(query, safe="")
            page_size = max(1, min(int(limit), 100))
            url = f"https://doaj.org/api/search/articles/{encoded}?pageSize={page_size}"
            data, err, cached = fetch_cached(
                self.name, query, int(limit), url, self.user_agent,
                timeout=self.timeout, tries=self.tries,
                use_cache=self.use_cache, cache_dir=self.cache_dir,
            )
            self.last_cached = cached
            if data is None:
                self.last_error = err or "empty response"
                return []
            return parse_doaj_json(data)
        except Exception as e:
            self.last_error = str(e)
            log.warning("doaj search failed: %s", e)
            return []
