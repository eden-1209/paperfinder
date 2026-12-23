"""resultType=core, citedByCount, OA full-text URLs (spec §6)."""
from __future__ import annotations

import json
import logging
import urllib.parse

from .. import text
from .base import Paper, fetch_cached, safe_http_url, safe_int

log = logging.getLogger(__name__)


def parse_europepmc_json(data: bytes) -> list[Paper]:
    payload = json.loads(data.decode("utf-8", errors="replace"))
    results = ((payload.get("resultList") or {}).get("result")) or []
    papers: list[Paper] = []
    for item in results:
        title = text.clean(item.get("title"))
        if not title:
            continue
        abstract = text.clean(item.get("abstractText"))
        year = safe_int(item.get("pubYear"))
        journal_info = item.get("journalInfo") or {}
        venue = text.clean(
            item.get("journalTitle")
            or (journal_info.get("journal") or {}).get("title")
            or (item.get("bookOrReportDetails") or {}).get("publisher")
            or ""
        )
        doi = text.norm_doi(item.get("doi"))
        citations = safe_int(item.get("citedByCount"))
        pt_raw = (item.get("pubTypeList") or {}).get("pubType") or []
        if isinstance(pt_raw, str):
            pub_type = pt_raw
        else:
            pub_type = ", ".join(str(x) for x in pt_raw if x)
        language = str(item.get("language") or "")
        is_oa = str(item.get("isOpenAccess", "")).upper() == "Y"
        is_retracted = "retracted publication" in pub_type.lower()

        pdf_url: str | None = None
        url_entries = (item.get("fullTextUrlList") or {}).get("fullTextUrl") or []
        for entry in url_entries:
            style = str(entry.get("documentStyle") or "").lower()
            avail_code = str(entry.get("availabilityCode") or "").upper()
            avail = str(entry.get("availability") or "").lower()
            href = safe_http_url(entry.get("url"))
            if not href:
                continue
            if style == "pdf" and (avail_code in ("OA", "F") or "open" in avail or "free" in avail):
                pdf_url = href
                is_oa = True
                break

        pmcid = item.get("pmcid")
        if not pdf_url and pmcid and is_oa and str(item.get("inPMC", "")).upper() == "Y":
            pdf_url = f"https://europepmc.org/articles/{pmcid}?pdf=render"

        src_code = item.get("source") or "MED"
        rec_id = item.get("id") or ""
        if doi:
            url = f"https://doi.org/{doi}"
        elif rec_id:
            url = f"https://europepmc.org/article/{src_code}/{rec_id}"
        else:
            url = ""

        author_list = (item.get("authorList") or {}).get("author") or []
        authors = []
        for a in author_list:
            if not isinstance(a, dict):
                continue
            name = text.clean(a.get("fullName") or f"{a.get('firstName', '')} {a.get('lastName', '')}")
            if name:
                authors.append(name)
        if not authors and item.get("authorString"):
            authors = [text.clean(x) for x in str(item["authorString"]).rstrip(".").split(",") if text.clean(x)]

        papers.append(Paper(
            title=title,
            abstract=abstract,
            year=year,
            venue=venue,
            doi=doi,
            url=url,
            pdf_url=pdf_url,
            citations=citations,
            source="europepmc",
            pub_type=pub_type,
            language=language,
            is_retracted=is_retracted,
            is_oa=is_oa,
            authors=authors,
        ))
    return papers


class EuropePMC:
    name = "europepmc"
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
            params = urllib.parse.urlencode({
                "query": query,
                "format": "json",
                "pageSize": max(1, min(int(limit), 1000)),
                "resultType": "core",
            })
            url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/search?{params}"
            data, err, cached = fetch_cached(
                self.name, query, int(limit), url, self.user_agent,
                timeout=self.timeout, tries=self.tries,
                use_cache=self.use_cache, cache_dir=self.cache_dir,
            )
            self.last_cached = cached
            if data is None:
                self.last_error = err or "empty response"
                return []
            return parse_europepmc_json(data)
        except Exception as e:
            self.last_error = str(e)
            log.warning("europepmc search failed: %s", e)
            return []
