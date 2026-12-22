from __future__ import annotations

from ..config import SourceConfig
from .arxiv import Arxiv
from .base import Paper, Resolver, Source
from .core import CORE
from .crossref import Crossref
from .doaj import DOAJ
from .europepmc import EuropePMC
from .openalex import OpenAlex
from .semanticscholar import SemanticScholar
from .unpaywall import Unpaywall

SOURCE_NAMES = (
    "arxiv",
    "europepmc",
    "crossref",
    "doaj",
    "openalex",
    "semanticscholar",
    "core",
)


def build_sources(
    names: list[str] | tuple[str, ...],
    config: SourceConfig,
    *,
    timeout: int = 30,
    tries: int = 3,
    use_cache: bool = False,
    cache_dir: str = ".cache",
) -> tuple[list[Source], list[str]]:
    """Instantiate requested sources. Returns (sources, unknown_names)."""
    ua = config.effective_user_agent()
    keys = config.api_keys or {}
    built: list[Source] = []
    unknown: list[str] = []
    for raw in names:
        n = raw.strip().lower()
        if not n:
            continue
        if n == "arxiv":
            built.append(Arxiv(user_agent=ua, timeout=timeout, tries=tries,
                               use_cache=use_cache, cache_dir=cache_dir))
        elif n == "europepmc":
            built.append(EuropePMC(user_agent=ua, timeout=timeout, tries=tries,
                                   use_cache=use_cache, cache_dir=cache_dir))
        elif n == "crossref":
            built.append(Crossref(email=config.email, user_agent=ua, timeout=timeout,
                                  tries=tries, use_cache=use_cache, cache_dir=cache_dir))
        elif n == "doaj":
            built.append(DOAJ(user_agent=ua, timeout=timeout, tries=tries,
                              use_cache=use_cache, cache_dir=cache_dir))
        elif n == "openalex":
            built.append(OpenAlex(api_key=keys.get("openalex"), email=config.email,
                                  user_agent=ua, timeout=timeout, tries=tries,
                                  use_cache=use_cache, cache_dir=cache_dir))
        elif n in ("semanticscholar", "s2"):
            built.append(SemanticScholar(api_key=keys.get("semanticscholar") or keys.get("s2"),
                                         user_agent=ua, timeout=timeout, tries=tries,
                                         use_cache=use_cache, cache_dir=cache_dir))
        elif n == "core":
            built.append(CORE(api_key=keys.get("core"), user_agent=ua, timeout=timeout,
                              tries=tries, use_cache=use_cache, cache_dir=cache_dir))
        else:
            unknown.append(raw)
    return built, unknown


__all__ = [
    "Paper",
    "Resolver",
    "Source",
    "Arxiv",
    "EuropePMC",
    "Crossref",
    "DOAJ",
    "OpenAlex",
    "SemanticScholar",
    "CORE",
    "Unpaywall",
    "SOURCE_NAMES",
    "build_sources",
]
