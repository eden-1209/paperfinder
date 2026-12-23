# paperfinder

Legal, open-access academic paper finder using adaptive keyword-driven rarity and similarity thresholds. Full design in [SPEC.md](SPEC.md).

## Install (one command, no pre-installed tools required)

These installers automatically bootstrap everything needed (`uv`, standalone Python 3.12, an isolated environment, all Python dependencies including `numpy` and optional `model2vec`, and `PATH` setup). You do **not** need `pip`, `git`, `python`, or admin/`sudo` pre-installed.

**macOS & Linux (Terminal):**
```sh
curl -fsSL https://raw.githubusercontent.com/eden-1209/paperfinder/main/install.sh | sh
```
*(No `curl`? Use `wget -qO- https://raw.githubusercontent.com/eden-1209/paperfinder/main/install.sh | sh`.)*

**Windows (PowerShell):**
```powershell
irm https://raw.githubusercontent.com/eden-1209/paperfinder/main/install.ps1 | iex
```

You can inspect [install.sh](install.sh) and [install.ps1](install.ps1) before running. If `uv` cannot be downloaded on a restricted network, both scripts fall back automatically to Python 3.10+ (`brew` / `apt-get` / `dnf` / `pacman` on macOS/Linux, `winget` on Windows), `ensurepip`, and an isolated virtualenv. If the optional `model2vec` embedding extra lacks wheels for your platform, they fall back cleanly to the built-in NumPy TF-IDF embedder.

After installation, open a new terminal window if needed and run:
```sh
paperfinder                                                 # open interactive local dashboard
paperfinder --topic "bone density loss in astronauts"
paperfinder --topic "bone density loss in astronauts" --explain --serve
paperfinder --calibrate
```

### Update or uninstall
- **Update:** re-run the same install command above (always pulls the latest `main`).
- **Uninstall (uv install):** `uv tool uninstall paperfinder`
- **Uninstall (fallback venv):** remove `~/.local/share/paperfinder` and `~/.local/bin/paperfinder` (macOS/Linux), or `%LOCALAPPDATA%\paperfinder` (Windows).

### Developer / editable install
If you want to work on the source code and run tests:
```sh
git clone https://github.com/eden-1209/paperfinder.git
cd paperfinder
python3 -m venv .venv
. .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[embed,dev]"
pytest
```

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
