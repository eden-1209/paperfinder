from dataclasses import dataclass, field

# §5.4 calibration (measured; reproduce with --calibrate)
NOISE_FLOOR = {"model2vec": 0.30, "tfidf": 0.10}  # off-topic ~0.00, on-topic ~0.70 for model2vec
DUP_COSINE = 0.97            # preprint vs published abstracts cluster above this
MIN_ABSTRACT_WORDS = 40      # §7
MMR_LAMBDA = 0.78            # §10
RECENCY_HALF_LIFE = 8.0      # years, §10

# §7 non-research publication types dropped unless type also contains "article"
NON_RESEARCH_TYPES = frozenset({
    "editorial",
    "erratum",
    "letter",
    "comment",
    "paratext",
    "peer-review",
    "dataset",
    "grant",
})

# Placeholder domains rejected for Unpaywall / Crossref polite pool (§6)
PLACEHOLDER_EMAIL_MARKERS = (
    "example.com",
    "example.org",
    "example.net",
    "test.com",
    "localhost",
    "change_me",
    "changeme",
    "placeholder",
    "invalid",
    "your-email",
    "youremail",
)


@dataclass(frozen=True)
class Weights:
    relevance: float = 0.62
    impact: float = 0.23
    recency: float = 0.15


@dataclass(frozen=True)
class Bounds:  # §5.5 hard clamps
    target_keep: tuple = (0.15, 0.60)
    abs_floor_max: float = 0.75  # lower bound is NOISE_FLOOR[embedder]
    modz_cut: tuple = (-4.0, -2.0)
    iqr_mult: tuple = (1.0, 2.5)
    min_anchor_hits: tuple = (0, 3)
    w_rel: tuple = (0.50, 0.85)
    max_age: tuple = (1, 60)


@dataclass(frozen=True)
class Limits:
    top: int = 15
    per_source: int = 60
    max_age: int = 30
    timeout: int = 30
    retries: int = 3


@dataclass(frozen=True)
class SourceConfig:
    enabled: tuple = ("arxiv", "europepmc", "crossref", "doaj")
    user_agent: str = "paperfinder/0.1 (open-access research finder)"
    email: str | None = None  # Unpaywall / Crossref polite pool
    api_keys: dict = field(default_factory=dict)

    def effective_user_agent(self) -> str:
        if self.email and is_valid_contact_email(self.email):
            return f"paperfinder/0.1 (mailto:{self.email})"
        return self.user_agent


def is_valid_contact_email(email: str | None) -> bool:
    """Reject empty, malformed, or placeholder addresses (Unpaywall returns 422)."""
    if not email:
        return False
    addr = email.strip().lower()
    if "@" not in addr or " " in addr:
        return False
    local, _, domain = addr.partition("@")
    if not local or "." not in domain:
        return False
    return not any(marker in addr for marker in PLACEHOLDER_EMAIL_MARKERS)
