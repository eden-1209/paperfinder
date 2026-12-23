# paperfinder

Legal, open-access academic paper finder using adaptive keyword-driven rarity and similarity thresholds. Full design in [SPEC.md](SPEC.md).

## Quick Install (Copy & Paste One Line)

You do **not** need `git`, `pip`, `python`, or admin/`sudo` installed beforehand. Paste the single command for your OS — it automatically installs all prerequisites, sets up an isolated environment, and installs `paperfinder`.

### Windows (PowerShell)
```powershell
irm https://raw.githubusercontent.com/eden-1209/paperfinder/main/install.ps1 | iex
```

### macOS & Linux (Terminal)
```sh
curl -fsSL https://raw.githubusercontent.com/eden-1209/paperfinder/main/install.sh | sh
```
*(If `curl` is not installed on Linux: `wget -qO- https://raw.githubusercontent.com/eden-1209/paperfinder/main/install.sh | sh`.)*

> **Note:** Open a new terminal/PowerShell window if `paperfinder` is not recognized immediately, then run:
> ```sh
> paperfinder
> ```

### CLI usage
```sh
paperfinder                                                 # open interactive local dashboard
paperfinder --topic "bone density loss in astronauts"
paperfinder --topic "bone density loss in astronauts" --explain --serve
paperfinder --calibrate
```

### Update or uninstall
- **Update:** re-run the single install command for your OS above.
- **Uninstall (`uv` default):** `uv tool uninstall paperfinder`
- **Uninstall (fallback venv):** delete `~/.local/share/paperfinder` and `~/.local/bin/paperfinder` (macOS/Linux), or `%LOCALAPPDATA%\paperfinder` (Windows).

<details>
<summary>How the installers handle missing tools &amp; contributor source setup</summary>

Both [install.sh](install.sh) and [install.ps1](install.ps1) work in any directory without requiring `git` or `pip`:
1. Installs `uv` if missing, downloads standalone **Python 3.12**, and installs `paperfinder[embed]` directly from the GitHub ZIP archive into an isolated tool environment (avoiding PEP 668 and Microsoft Store `python3` alias errors).
2. If `uv` cannot be reached, falls back to Python 3.10+ (`brew`/`apt-get`/`dnf`/`pacman` on macOS/Linux; `winget`/real Python binaries excluding Windows Store stubs on Windows), `ensurepip`, and an isolated virtualenv.
3. If optional `model2vec` wheels aren't available on your platform, falls back cleanly to base `paperfinder` (built-in NumPy TF-IDF embedder).

**Contributing / editable install (requires Git &amp; Python 3.10+):**

macOS / Linux:
```sh
git clone https://github.com/eden-1209/paperfinder.git
cd paperfinder
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[embed,dev]"
pytest
```

Windows (PowerShell):
```powershell
git clone https://github.com/eden-1209/paperfinder.git
cd paperfinder
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[embed,dev]"
pytest
```

</details>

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
