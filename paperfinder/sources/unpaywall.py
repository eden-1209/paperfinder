"""Unpaywall DOI -> legal OA PDF resolver (spec §6). Email param only."""
from __future__ import annotations

import json
import logging
import urllib.parse

from .. import text
from ..config import is_valid_contact_email
from .base import http_get_with_status, safe_http_url

log = logging.getLogger(__name__)


def parse_unpaywall_pdf(data: bytes) -> str | None:
    payload = json.loads(data.decode("utf-8", errors="replace"))
    best = payload.get("best_oa_location") or {}
    pdf = safe_http_url(best.get("url_for_pdf"))
    if pdf:
        return pdf
    for loc in payload.get("oa_locations") or []:
        if isinstance(loc, dict):
            pdf = safe_http_url(loc.get("url_for_pdf"))
            if pdf:
                return pdf
    return None


class Unpaywall:
    name = "unpaywall"

    def __init__(
        self,
        email: str,
        user_agent: str = "paperfinder/0.1 (open-access research finder)",
        timeout: int = 30,
        tries: int = 3,
    ):
        self.email = email
        self.user_agent = user_agent
        self.timeout = timeout
        self.tries = tries

    def resolve(self, doi: str) -> str | None:
        if not is_valid_contact_email(self.email):
            log.warning("unpaywall skipped: valid non-placeholder email required (422 otherwise)")
            return None
        norm = text.norm_doi(doi)
        if not norm:
            return None
        try:
            quoted_doi = urllib.parse.quote(norm, safe="")
            params = urllib.parse.urlencode({"email": self.email.strip()})
            url = f"https://api.unpaywall.org/v2/{quoted_doi}?{params}"
            data, err = http_get_with_status(
                url, self.user_agent, timeout=self.timeout, tries=self.tries,
            )
            if data is None:
                if err:
                    log.warning("unpaywall lookup failed for %s: %s", norm, err)
                return None
            return parse_unpaywall_pdf(data)
        except Exception as e:
            log.warning("unpaywall parse failed for %s: %s", norm, e)
            return None
