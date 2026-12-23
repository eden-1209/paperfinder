from __future__ import annotations

import hashlib
import logging
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

log = logging.getLogger(__name__)


@dataclass
class Paper:
    title: str
    abstract: str = ""
    year: int | None = None
    venue: str = ""
    doi: str | None = None
    url: str = ""
    pdf_url: str | None = None    # open-access routes only
    citations: int | None = None  # None = unknown, never impute
    source: str = ""
    pub_type: str = ""
    language: str = ""
    is_retracted: bool = False
    is_oa: bool = False
    authors: list[str] = field(default_factory=list)
    similarity: float = 0.0
    anchor_hits: int = 0
    score: float = 0.0
    components: dict = field(default_factory=dict)


class Source(Protocol):
    name: str
    requires_key: bool
    def search(self, query: str, limit: int) -> list[Paper]: ...


class Resolver(Protocol):
    name: str
    def resolve(self, doi: str) -> str | None: ...


def safe_int(val) -> int | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        return int(val)
    except (TypeError, ValueError):
        return None


def safe_http_url(val: str | None) -> str | None:
    if not val or not isinstance(val, str):
        return None
    s = val.strip()
    if s.startswith(("http://", "https://")):
        return s
    return None


def cache_path(cache_dir: Path | str, source: str, query: str, limit: int) -> Path:
    key = hashlib.sha1(f"{source}:{query}:{limit}".encode("utf-8")).hexdigest()
    return Path(cache_dir) / f"{key}.bin"


def read_cache(cache_dir: Path | str, source: str, query: str, limit: int) -> bytes | None:
    p = cache_path(cache_dir, source, query, limit)
    if p.is_file():
        try:
            return p.read_bytes()
        except OSError as e:
            log.warning("cache read failed for %s: %s", p, e)
    return None


def write_cache(cache_dir: Path | str, source: str, query: str, limit: int, data: bytes) -> None:
    p = cache_path(cache_dir, source, query, limit)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    except OSError as e:
        log.warning("cache write failed for %s: %s", p, e)


def http_get_with_status(
    url: str,
    user_agent: str,
    timeout: int = 30,
    tries: int = 3,
    headers: dict[str, str] | None = None,
) -> tuple[bytes | None, str | None]:
    """GET with linear backoff on 429/5xx and network errors. Never raises.
    Returns (body, None) on success or (None, error_reason) on failure."""
    req_headers = {"User-Agent": user_agent}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers)
    last_err = "unknown"
    for attempt in range(1, max(1, tries) + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read(), None
        except urllib.error.HTTPError as e:
            last_err = str(e.code)
            log.warning("HTTP %s from %s", e.code, url.split("?")[0])
            if e.code != 429 and e.code < 500:
                return None, last_err
        except TimeoutError as e:
            last_err = "timeout"
            log.warning("timeout from %s: %s", url.split("?")[0], e)
        except OSError as e:
            last_err = f"network: {e}"
            log.warning("%s from %s", e, url.split("?")[0])
        if attempt < tries:
            time.sleep(attempt)
    return None, last_err


def http_get(
    url: str,
    user_agent: str,
    timeout: int = 30,
    tries: int = 3,
    headers: dict[str, str] | None = None,
) -> bytes | None:
    """GET with linear backoff on 429/5xx and network errors. Never raises on those."""
    data, _ = http_get_with_status(url, user_agent, timeout=timeout, tries=tries, headers=headers)
    return data


def fetch_cached(
    source: str,
    query: str,
    limit: int,
    url: str,
    user_agent: str,
    *,
    timeout: int = 30,
    tries: int = 3,
    headers: dict[str, str] | None = None,
    use_cache: bool = False,
    cache_dir: Path | str = ".cache",
) -> tuple[bytes | None, str | None, bool]:
    """Fetch URL with optional raw-response disk cache keyed by sha1(source+query+limit)."""
    if use_cache:
        cached = read_cache(cache_dir, source, query, limit)
        if cached is not None:
            return cached, None, True
    data, err = http_get_with_status(url, user_agent, timeout=timeout, tries=tries, headers=headers)
    if data is not None and use_cache:
        write_cache(cache_dir, source, query, limit, data)
    return data, err, False
