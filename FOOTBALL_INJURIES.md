# European Football Injuries (2020–2025) Filter CLI

Standalone CLI tool (`football-injuries` / `filter_football_injuries.py`) that downloads, filters, deduplicates, audits, and sorts the Kaggle dataset [`sananmuzaffarov/european-football-injuries-2020-2025`](https://www.kaggle.com/datasets/sananmuzaffarov/european-football-injuries-2020-2025) across the Top 5 European leagues.

## One-command install & launch

Each installer strictly runs in order:
1. Installs runtime prerequisites (`uv` + standalone Python 3.12, or falls back to system Python 3.10+ with `venv` + `pip`).
2. Installs **every requirement first** (`numpy`, `pandas`, `kagglehub`) and verifies all imports.
3. Only after requirements succeed, installs the `football-injuries` CLI and smoke-tests it.
4. Immediately launches `football-injuries`.

**macOS & Linux (Terminal):**
```sh
curl -fsSL https://raw.githubusercontent.com/eden-1209/paperfinder/feat/kaggle-football-injury-filter/install-football-injuries.sh | sh
```
*(No `curl`? Use `wget -qO- https://raw.githubusercontent.com/eden-1209/paperfinder/feat/kaggle-football-injury-filter/install-football-injuries.sh | sh`.)*

**Windows (PowerShell):**
```powershell
irm https://raw.githubusercontent.com/eden-1209/paperfinder/feat/kaggle-football-injury-filter/install-football-injuries.ps1 | iex
```

*(Set `FOOTBALL_INJURIES_NO_LAUNCH=1` to install without launching immediately.)*

## Usage after installing

```sh
# Launch the interactive Liquid Glass loopback dashboard (auto-downloads from Kaggle)
football-injuries

# Launch dashboard with a local CSV (add --no-browser in headless environments)
football-injuries --input "full_dataset_thesis - 1.csv" --serve

# Headless CSV export only (no browser/server)
football-injuries --input "full_dataset_thesis - 1.csv" \
  --output "european_football_injuries_clean.csv" \
  --audit-output "european_football_injuries_excluded_audit.csv" \
  --export-only
```

### Flags
- `--input PATH` — local CSV path (omit to auto-download from Kaggle via `kagglehub`).
- `--serve` — launch the interactive local dashboard (also the default when run with no export flags).
- `--export-only` — write CSV outputs and exit without launching the dashboard.
- `--no-browser` — print the local dashboard URL instead of opening a browser tab.
- `--idle-timeout SECONDS` — auto-shut down idle dashboard server (default: `1800`).
- `--output PATH` — retained athletic injuries CSV (default: `european_football_injuries_clean.csv`).
- `--audit-output PATH` — excluded rows CSV with `exclusion_reason` (default: `european_football_injuries_excluded_audit.csv`).
- `--keep-repeat-intervals` — disable default collapsing of repeated `(player, injury, start_date, end_date)` rows logged under multiple clubs when a player transfers mid-injury.
- `--deduplicate` — also drop exact whole-row duplicates after filtering.

## Dashboard features
Built on the `paperfinder` Liquid Glass loopback viewer skeleton (`127.0.0.1:0`, unguessable session token, strict CSP, zero external requests, Light/Dark/Auto theme toggle):
- Live retention funnel plate and KPI summary strip.
- Instant search, Big Five league pills, season pills, position/injury/reason dropdowns, min/max days filters, and clickable column sorting.
- Live rule toggles (`Collapse club transfers`, `Drop ambiguous labels`) that re-filter the full dataset in memory.
- Interactive clickable charts (Top Athletic Injuries by records or days missed, By League, By Season, Exclusion Audit Breakdown).
- Player history drawer showing every kept and excluded/repeat entry for any clicked player.
- One-click downloads for `Clean CSV`, `Audit CSV`, and `JSON summary`.

## Exclusion rules
1. **Non-injury absences (`non_injury_absence`):** COVID-19/coronavirus, quarantine/isolation, flu/illness/infections, `Mononucleation`, rest, fitness, suspensions, card bans, doping, personal/family reasons, international duty, unknown labels.
2. **Unrelated sports / outside Big Five (`unrelated_sport_or_nfl`, `outside_big_five_european_leagues`):** NFL/American football and unrelated sports unless explicitly flagged as a methodological comparison.
3. **Unrelated clinical diseases / non-athletic medical cases (`unrelated_clinical_disease`):** cardiac/heart problems, cancer, appendicitis/appendectomy, dental issues, depression/burnout, circulation problems, traffic accidents, cerebral hemorrhage, blood poisoning, balance disorder, intestinal surgery, kidney/liver diseases, etc.
4. **Ambiguous labels without active-play cause (`ambiguous_without_active_play_cause`):** `Muscle fatigue`, bare unspecified `surgery`, `Inguinal hernia`, `Abdominal problems`, `Pneumothorax`, and `Lung contusion` are dropped unless the label explicitly specifies it occurred while actively playing the sport (e.g., during a match/training/collision or `sports hernia`).
5. **Cross-club mid-injury repeats (`duplicate_cross_club_entry` / `duplicate_injury_interval`):** collapsed by default to one deterministic row per `(player_name, Injury, injury_from_parsed, injury_until_parsed)` interval, with extras recorded in the audit CSV.

## Outputs & sorting
- `european_football_injuries_clean.csv` — sorted by `Season` (asc), `league` (asc), `Days` (desc), and `Games missed` (desc).
- `european_football_injuries_excluded_audit.csv` — every excluded and collapsed row with its `exclusion_reason`.
