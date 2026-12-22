# paperfinder

Legal, open-access sources only. Full design in [SPEC.md](SPEC.md).

    pip install -e ".[embed,dev]"
    pytest
    paperfinder                                                 # open interactive local dashboard
    paperfinder --topic "bone density loss in astronauts"
    paperfinder --topic "bone density loss in astronauts" --explain --serve
    paperfinder --calibrate

## Resolved spec decisions
1. **§5.2 `modz_cut`**: uses `-(3.5 - 1.0 * r_bar)` so specific queries (`r_bar -> 1`) yield a tighter (less negative, higher floor) cut than broad queries. `SPEC.md` §5.2 and §12 updated to match.
2. **§5.3 vs §9 ordering**: anchor coverage gate runs *before* the similarity cut so `anchor_gate` and `topical_outliers` are counted separately.
3. **§5.5 fallback defaults**: `modz_cut = -3.0`, `iqr_mult = 1.5`, `abs_floor = effective_cut = NOISE_FLOOR[embedder]`, `min_anchor_hits = 0`, default weights `(0.62, 0.23, 0.15)`.
4. **§12 clamp tests**: `test_policy.py` tests `clamp()` directly across every named bound and tests `derive_policy()` hitting natural and out-of-range boundaries.
5. **§4.1 n-grams**: strictly forbids bigrams spanning stopwords, short tokens, or punctuation (matches `text.ngrams()` and §14).
6. **§3 layout**: `viewer.py`, `calibrate.py`, `data/freq_table.json`, `test_sources.py`, and `test_viewer.py` added and documented in `SPEC.md`.

## Data & optional keys
- `paperfinder/data/freq_table.json`: bundled 50,032-term static English + academic Zipf frequency table used for cold-start rarity (§4.4).
- Optional API keys via environment variables (`OPENALEX_API_KEY`, `SEMANTICSCHOLAR_API_KEY`/`S2_API_KEY`, `CORE_API_KEY`) or `SourceConfig.api_keys`.
- Pass `--email you@domain.org` (or `PAPERFINDER_EMAIL`) for the Crossref polite pool and Unpaywall `--resolve-pdf` (placeholder addresses are rejected).
