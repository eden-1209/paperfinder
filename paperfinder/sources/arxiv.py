"""AND-ed bare terms; long quoted phrases are rejected (spec §6)."""
from __future__ import annotations

import logging
import re
import urllib.parse
import xml.etree.ElementTree as ET

from .. import text
from .base import Paper, fetch_cached, safe_http_url, safe_int

log = logging.getLogger(__name__)

_ATOM = "{http://www.w3.org/2005/Atom}"
_ARXIV = "{http://arxiv.org/schemas/atom}"


def _build_arxiv_query(query: str) -> str:
    terms = [t for t in re.findall(r"[A-Za-z0-9]+", query) if len(t) >= 2]
    if not terms:
        return "all:*"
    return "+AND+".join(f"all:{urllib.parse.quote(t)}" for t in terms)


def parse_arxiv_xml(data: bytes) -> list[Paper]:
    root = ET.fromstring(data)
    papers: list[Paper] = []
    for entry in root.findall(f"{_ATOM}entry"):
        title = text.clean(entry.findtext(f"{_ATOM}title"))
        abstract = text.clean(entry.findtext(f"{_ATOM}summary"))
        published = (entry.findtext(f"{_ATOM}published") or "").strip()
        year = safe_int(published[:4]) if len(published) >= 4 else None
        entry_id = (entry.findtext(f"{_ATOM}id") or "").strip()
        url = safe_http_url(entry_id) or ""
        pdf_url: str | None = None
        for link in entry.findall(f"{_ATOM}link"):
            href = safe_http_url(link.attrib.get("href"))
            if not href:
                continue
            if link.attrib.get("title") == "pdf" or link.attrib.get("type") == "application/pdf":
                pdf_url = href
                break
            if not url and link.attrib.get("rel") == "alternate":
                url = href
        if not pdf_url and "/abs/" in url:
            pdf_url = url.replace("/abs/", "/pdf/", 1)
        doi = text.norm_doi(entry.findtext(f"{_ARXIV}doi"))
        venue = text.clean(entry.findtext(f"{_ARXIV}journal_ref")) or "arXiv"
        authors = [
            text.clean(a.findtext(f"{_ATOM}name"))
            for a in entry.findall(f"{_ATOM}author")
        ]
        authors = [a for a in authors if a]
        if not title:
            continue
        papers.append(Paper(
            title=title,
            abstract=abstract,
            year=year,
            venue=venue,
            doi=doi,
            url=url,
            pdf_url=pdf_url,
            citations=None,  # arXiv provides no citation counts
            source="arxiv",
            pub_type="article",
            language="",
            is_retracted=False,
            is_oa=True,
            authors=authors,
        ))
    return papers


class Arxiv:
    name = "arxiv"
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
            sq = _build_arxiv_query(query)
            url = (
                f"http://export.arxiv.org/api/query?"
                f"search_query={sq}&start=0&max_results={max(1, int(limit))}"
            )
            data, err, cached = fetch_cached(
                self.name, query, int(limit), url, self.user_agent,
                timeout=self.timeout, tries=self.tries,
                use_cache=self.use_cache, cache_dir=self.cache_dir,
            )
            self.last_cached = cached
            if data is None:
                self.last_error = err or "empty response"
                return []
            return parse_arxiv_xml(data)
        except Exception as e:
            self.last_error = str(e)
            log.warning("arxiv search failed: %s", e)
            return []
