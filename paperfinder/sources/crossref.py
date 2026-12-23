"""Send mailto; clean() the JATS abstracts (spec §6)."""
from __future__ import annotations

import json
import logging
import urllib.parse

from .. import text
from ..config import is_valid_contact_email
from .base import Paper, fetch_cached, safe_http_url, safe_int

log = logging.getLogger(__name__)


def _extract_year(item: dict) -> int | None:
    for key in ("published", "published-print", "published-online", "issued", "created"):
        parts = ((item.get(key) or {}).get("date-parts")) or []
        if parts and isinstance(parts[0], list) and parts[0]:
            y = safe_int(parts[0][0])
            if y is not None:
                return y
    return None


def parse_crossref_json(data: bytes) -> list[Paper]:
    payload = json.loads(data.decode("utf-8", errors="replace"))
    items = ((payload.get("message") or {}).get("items")) or []
    papers: list[Paper] = []
    for item in items:
        titles = item.get("title") or []
        title = text.clean(titles[0] if titles else "")
        if not title:
            continue
        abstract = text.clean(item.get("abstract"))
        year = _extract_year(item)
        containers = item.get("container-title") or []
        venue = text.clean(containers[0] if containers else "")
        doi = text.norm_doi(item.get("DOI"))
        citations = safe_int(item.get("is-referenced-by-count"))
        pub_type = str(item.get("type") or "")
        language = str(item.get("language") or "")
        url = safe_http_url(item.get("URL")) or (f"https://doi.org/{doi}" if doi else "")

        licenses = item.get("license") or []
        is_oa = any(
            "creativecommons.org" in str(lic.get("URL") or "").lower()
            for lic in licenses if isinstance(lic, dict)
        )
        pdf_url: str | None = None
        if is_oa:
            for link in item.get("link") or []:
                if not isinstance(link, dict):
                    continue
                if "pdf" in str(link.get("content-type") or "").lower():
                    href = safe_http_url(link.get("URL"))
                    if href:
                        pdf_url = href
                        break

        rel = item.get("relation") or {}
        is_retracted = bool(rel.get("is-retracted-by"))

        authors = []
        for a in item.get("author") or []:
            if not isinstance(a, dict):
                continue
            name = text.clean(f"{a.get('given', '')} {a.get('family', '')}" or a.get("name", ""))
            if name:
                authors.append(name)

        papers.append(Paper(
            title=title,
            abstract=abstract,
            year=year,
            venue=venue,
            doi=doi,
            url=url,
            pdf_url=pdf_url,
            citations=citations,
            source="crossref",
            pub_type=pub_type,
            language=language,
            is_retracted=is_retracted,
            is_oa=is_oa,
            authors=authors,
        ))
    return papers


class Crossref:
    name = "crossref"
    requires_key = False

    def __init__(
        self,
        email: str | None = None,
        user_agent: str = "paperfinder/0.1 (open-access research finder)",
        timeout: int = 30,
        tries: int = 3,
        use_cache: bool = False,
        cache_dir: str = ".cache",
    ):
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
        try:
            qparams: dict[str, str | int] = {
                "query": query,
                "rows": max(1, min(int(limit), 1000)),
            }
            if self.email:
                qparams["mailto"] = self.email
            url = f"https://api.crossref.org/works?{urllib.parse.urlencode(qparams)}"
            data, err, cached = fetch_cached(
                self.name, query, int(limit), url, self.user_agent,
                timeout=self.timeout, tries=self.tries,
                use_cache=self.use_cache, cache_dir=self.cache_dir,
            )
            self.last_cached = cached
            if data is None:
                self.last_error = err or "empty response"
                return []
            return parse_crossref_json(data)
        except Exception as e:
            self.last_error = str(e)
            log.warning("crossref search failed: %s", e)
            return []
