"""
Filter and sort the Kaggle 'European Football Injuries (2020-2025)' dataset
(sananmuzaffarov/european-football-injuries-2020-2025).

Excludes:
  1. Non-injury absences (illness, COVID-19, quarantine, suspensions, rest/fitness).
  2. American football (NFL) or unrelated sports (unless explicitly flagged as
     a methodological comparison).
  3. Unrelated clinical diseases and non-athletic medical cases.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Dict, List, Optional, Pattern

import pandas as pd

# ---------------------------------------------------------------------------
# 1. Scope & Exclusion Rules
# ---------------------------------------------------------------------------

# Canonical Top-5 European football leagues + common Transfermarkt naming variants
BIG_FIVE_LEAGUES = {
    "premier league",
    "english premier league",
    "epl",
    "la liga",
    "laliga",
    "laliga ea sports",
    "laliga santander",
    "primera division",
    "bundesliga",
    "1. bundesliga",
    "serie a",
    "serie a tim",
    "serie a enilive",
    "ligue 1",
    "ligue 1 uber eats",
    "ligue 1 mcdonald's",
    "ligue 1 mcdonalds",
}

# Explicit allowlist if a cross-sport record is explicitly annotated for methodology
METHODOLOGY_ALLOW_RE: Pattern[str] = re.compile(
    r"\b(methodolog(?:y|ical)|benchmark|cross[- ]sport\s+comparison|comparative\s+method)\b",
    flags=re.IGNORECASE,
)

# Rule A: Non-injury absences (word boundaries prevent false hits like 'ill' in 'Achilles')
NON_INJURY_ABSENCE_PATTERNS: List[str] = [
    # COVID-19 & quarantine
    r"\bcovid(?:[- ]?19)?\b",
    r"\bcorona(?:virus|\s+virus)?\b",
    r"\bsars[- ]cov[- ]?2\b",
    r"\bquarantine\b",
    r"\bisolation\b",
    # General infectious illnesses
    r"\bill(?:ness)?\b",
    r"\bsick(?:ness)?\b",
    r"\bflu\b",
    r"\binfluenza\b",
    r"\bcold\b",
    r"\bfever\b",
    r"\bviral\b",
    r"\bvirus\b",
    r"\binfection\b",
    r"\bangina\b",
    r"\btonsillitis\b",
    r"\bbronchitis\b",
    r"\bpneumonia\b",
    r"\bsinusitis\b",
    r"\bgastro(?:enteritis)?\b",
    r"\bstomach\s+(?:flu|bug|problems?|complaints?)\b",
    r"\bfood\s+poisoning\b",
    r"\bchickenpox\b",
    r"\bmalaria\b",
    r"\bdengue\b",
    r"\bmononucleosis\b",
    r"\bmononucleation\b",  # Observed Transfermarkt spelling in Kaggle v2 CSV
    r"\bpfeiffer(?:'s)?\b",
    r"\bshingles\b",
    # Disciplinary / administrative / rest / fitness
    r"\bsuspen(?:ded|sion)\b",
    r"\bred\s+card\b",
    r"\byellow\s+card\b",
    r"\bban(?:ned)?\b",
    r"\bdoping\b",
    r"\bfitness\b",
    r"\bmatch\s+fitness\b",
    r"\btraining\s+deficit\b",
    r"\brest(?:ing|ed)?\b",
    r"\bpersonal\s+reasons?\b",
    r"\bfamily\s+reasons?\b",
    r"\binternational\s+duty\b",
    r"\bnot\s+in\s+squad\b",
    r"\bcoach(?:'s)?\s+decision\b",
    r"\bunknown\s+(?:injury|absence)\b",
    r"^unknown$",
]

# Rule B: American football (NFL) and unrelated sports
UNRELATED_SPORTS_PATTERNS: List[str] = [
    r"\bnfl\b",
    r"\bamerican\s+football\b",
    r"\bgridiron\b",
    r"\bncaa\s+football\b",
    r"\bsuper\s+bowl\b",
    r"\bquarterback\b",
    r"\blinebacker\b",
    r"\btight\s+end\b",
    r"\bwide\s+receiver\b",
    r"\brunning\s+back\b",
    r"\bnba\b",
    r"\bmlb\b",
    r"\bnhl\b",
    r"\brugby\b",
    r"\bcricket\b",
    r"\bbaseball\b",
    r"\bbasketball\b",
    r"\bice\s+hockey\b",
    r"\btennis\b",
    r"\bformula\s*1\b",
]

# Rule C: Unrelated clinical diseases & non-athletic medical cases
CLINICAL_DISEASE_PATTERNS: List[str] = [
    # Oncological
    r"\bcancer\b",
    r"\btumou?r\b",
    r"\bleuk(?:a)?emia\b",
    r"\blymphoma\b",
    r"\bchemotherapy\b",
    r"\btesticular\s+(?:cancer|tumou?r)\b",
    # Cardiovascular / cerebrovascular / hematological
    r"\bheart\s+(?:problems?|condition|attack|failure|surgery|disease|rhythm)\b",
    r"\bcardiac\b",
    r"\barrhythmia\b",
    r"\bmyocarditis\b",
    r"\bpericarditis\b",
    r"\bcirculation\s+problems?\b",
    r"\bthrombosis\b",
    r"\bblood\s+clot\b",
    r"\bblood\s+poisoning\b",
    r"\ban(?:a)?emia\b",
    r"\bstroke\b",
    r"\bcerebral\s+h(?:a)?emorrhage\b",
    # Systemic, autoimmune, endocrine, organ, dental, psychiatric, non-athletic
    r"\bdiabetes\b",
    r"\bepilepsy\b",
    r"\basthma\b",
    r"\bappendicitis\b",
    r"\bappendectomy\b",
    r"\bintestinal\s+surgery\b",
    r"\bkidney\b",
    r"\bliver\b",
    r"\bhepatitis\b",
    r"\bgallbladder\b",
    r"\bthyroid\b",
    r"\bcrohn(?:'s)?\b",
    r"\bcolitis\b",
    r"\bulcer\b",
    r"\bdepression\b",
    r"\bburnout\b",
    r"\bmental\s+(?:health|exhaustion|problems?)\b",
    r"\bmigraine\b",
    r"\bvertigo\b",
    r"\bbalance\s+disorder\b",
    r"\ballerg(?:y|ic)\b",
    r"\bdental\b",
    r"\btooth(?:ache)?\b",
    r"\bwisdom\s+teeth\b",
    r"\bconjunctivitis\b",
    r"\beye\s+infection\b",
    r"\bear\s+infection\b",
    r"\bskin\s+disease\b",
    r"\bherpes\b",
    r"\bkidney\s+stones?\b",
    r"\btraffic\s+accident\b",
]

NON_INJURY_RE = re.compile("|".join(NON_INJURY_ABSENCE_PATTERNS), flags=re.IGNORECASE)
UNRELATED_SPORTS_RE = re.compile("|".join(UNRELATED_SPORTS_PATTERNS), flags=re.IGNORECASE)
CLINICAL_DISEASE_RE = re.compile("|".join(CLINICAL_DISEASE_PATTERNS), flags=re.IGNORECASE)

# Rule D: Ambiguous / non-specific conditions dropped unless explicitly caused
# while actively playing the sport.
AMBIGUOUS_UNLESS_ACTIVE_PLAY_PATTERNS: List[str] = [
    r"\b(?:muscle|muscular)\s+fatigue\b",
    r"^\s*surgery\s*$",
    r"\binguinal\s+hernia\b",
    r"\babdominal\s+problems?\b",
    r"\bpneumothorax\b",
    r"\blung\s+contusion\b",
]
ACTIVE_PLAY_CAUSE_RE: Pattern[str] = re.compile(
    r"\b(?:"
    r"(?:during|in|from)\s+(?:a\s+|the\s+)?(?:match|game|play|training|practice|session|collision|tackle|challenge|sprint)|"
    r"while\s+playing|"
    r"(?:match|training|in[- ]game|on[- ]pitch|on[- ]field|sports?)[- ](?:induced|related|caused|sustained)|"
    r"sports?\s+hernia|"
    r"contact\s+injury|"
    r"collision"
    r")\b",
    flags=re.IGNORECASE,
)
AMBIGUOUS_RE = re.compile("|".join(AMBIGUOUS_UNLESS_ACTIVE_PLAY_PATTERNS), flags=re.IGNORECASE)


# ---------------------------------------------------------------------------
# 2. Loading & Schema Normalization
# ---------------------------------------------------------------------------

def resolve_dataset_path(csv_path: Optional[str]) -> Path:
    """Use a local CSV if supplied, otherwise download via kagglehub."""
    if csv_path:
        path = Path(csv_path)
        if not path.exists():
            raise FileNotFoundError(f"CSV file not found: {path}")
        return path

    import kagglehub  # Lazy import so local CSV users don't require kagglehub

    dataset_dir = Path(
        kagglehub.dataset_download("sananmuzaffarov/european-football-injuries-2020-2025")
    )
    csv_files = list(dataset_dir.glob("*.csv"))
    if not csv_files:
        raise FileNotFoundError(f"No CSV files found in {dataset_dir}")
    # Prefer the primary thesis CSV if multiple files exist
    for f in csv_files:
        if "full_dataset_thesis" in f.name.lower():
            return f
    return csv_files[0]


def map_columns(df: pd.DataFrame) -> Dict[str, Optional[str]]:
    """Map actual CSV headers (case/whitespace-insensitive) to canonical roles."""
    lookup = {col.strip().lower().replace("_", " "): col for col in df.columns}

    def find_first(candidates: List[str]) -> Optional[str]:
        for c in candidates:
            if c in lookup:
                return lookup[c]
        return None

    mapping = {
        "season": find_first(["season"]),
        "injury": find_first(["injury", "injury type", "diagnosis", "reason"]),
        "days": find_first(["days", "days out", "days clean", "duration"]),
        "games_missed": find_first(["games missed", "matches missed", "games"]),
        "age": find_first(["age", "player age", "age at injury"]),
        "position": find_first(["position", "player position", "main position"]),
        "club": find_first(["club", "team", "club name"]),
        "league": find_first(["league", "competition", "league name"]),
        "player": find_first(["player", "name", "player name"]),
        "start_date": find_first(["injury from parsed", "injury from", "from", "start date"]),
        "end_date": find_first(["injury until parsed", "injury until", "until", "end date"]),
    }

    if not mapping["injury"]:
        raise ValueError(f"Could not locate an 'Injury' column in {list(df.columns)}")
    return mapping


# ---------------------------------------------------------------------------
# 3. Classification & Filtering
# ---------------------------------------------------------------------------

def _cell_str(row: pd.Series, col: Optional[str]) -> str:
    if not col:
        return ""
    val = row[col]
    if pd.isna(val):
        return ""
    return str(val).strip()


def classify_row(
    row: pd.Series,
    cols: Dict[str, Optional[str]],
    *,
    drop_ambiguous: bool = True,
) -> Optional[str]:
    """
    Return an exclusion reason string if the row should be excluded,
    or None if the row is a valid European football athletic injury.
    """
    injury_text = _cell_str(row, cols["injury"])
    league_text = _cell_str(row, cols["league"])
    row_text = " ".join(
        part
        for c in (cols["injury"], cols["league"], cols["club"], cols["position"])
        if (part := _cell_str(row, c))
    )

    # Reject empty/missing injury descriptions
    if not injury_text or injury_text.lower() in {"nan", "none", "-", "n/a"}:
        return "missing_injury_label"

    # Rule B: American football (NFL) or unrelated sports (unless methodology comparison)
    is_methodology = bool(METHODOLOGY_ALLOW_RE.search(row_text))
    if not is_methodology:
        if UNRELATED_SPORTS_RE.search(row_text):
            return "unrelated_sport_or_nfl"
        if cols["league"] and league_text.lower() not in BIG_FIVE_LEAGUES:
            return "outside_big_five_european_leagues"

    # Rule A: Non-injury absence labels
    if NON_INJURY_RE.search(injury_text):
        return "non_injury_absence"

    # Rule C: Unrelated clinical diseases & non-athletic medical cases
    if CLINICAL_DISEASE_RE.search(injury_text):
        return "unrelated_clinical_disease"

    # Rule D: Ambiguous conditions dropped unless explicitly caused in active play
    if drop_ambiguous and AMBIGUOUS_RE.search(injury_text) and not ACTIVE_PLAY_CAUSE_RE.search(injury_text):
        return "ambiguous_without_active_play_cause"

    return None


def _coerce_numeric_series(series: pd.Series) -> pd.Series:
    """Coerce numeric values, extracting numbers from strings like '43 days'."""
    if pd.api.types.is_numeric_dtype(series):
        return pd.to_numeric(series, errors="coerce")
    extracted = (
        series.astype("string")
        .str.replace(",", "", regex=False)
        .str.extract(r"(-?\d+(?:\.\d+)?)", expand=False)
    )
    return pd.to_numeric(extracted, errors="coerce")


def _collapse_repeat_intervals(
    kept: pd.DataFrame,
    cols: Dict[str, Optional[str]],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Keep one entry per (player, injury, start_date, end_date) interval.

    Players who move clubs mid-injury appear twice in the raw dataset with
    identical dates, days, and games missed. Extra rows are returned with an
    explicit `exclusion_reason` for auditing.
    """
    key_roles = ("player", "injury", "start_date", "end_date")
    if not all(cols.get(role) for role in key_roles):
        return kept, kept.iloc[0:0].assign(exclusion_reason=pd.Series(dtype="string"))

    # Sort canonically first so the retained representative club row is deterministic.
    tie_break_cols = [cols[k] for k in ("season", "league", "club") if cols.get(k)]
    ordered = kept.sort_values(
        by=tie_break_cols,
        ascending=True,
        na_position="last",
        kind="mergesort",
    ) if tie_break_cols else kept

    norm_cols = pd.DataFrame(index=ordered.index)
    for role in ("player", "injury"):
        col = cols[role]
        assert col is not None
        norm_cols[role] = ordered[col].astype("string").str.strip().str.lower().fillna("")
    for role in ("start_date", "end_date"):
        col = cols[role]
        assert col is not None
        norm_cols[role] = ordered[col].dt.strftime("%Y-%m-%d").fillna("")

    key_names = list(key_roles)
    has_full_key = (norm_cols["player"] != "") & (norm_cols["injury"] != "") & (norm_cols["start_date"] != "")
    is_dup = has_full_key & norm_cols.duplicated(subset=key_names, keep="first")

    if not is_dup.any():
        return kept, kept.iloc[0:0].assign(exclusion_reason=pd.Series(dtype="string"))

    dup_rows = ordered.loc[is_dup].copy()
    club_col = cols.get("club")
    if club_col:
        club_norm = ordered[club_col].astype("string").str.strip().str.lower().fillna("")
        group_clubs = club_norm.groupby([norm_cols[k] for k in key_names]).transform("nunique")
        dup_reasons = group_clubs.loc[is_dup].map(
            lambda n: "duplicate_cross_club_entry" if n > 1 else "duplicate_injury_interval"
        )
        dup_rows["exclusion_reason"] = dup_reasons
    else:
        dup_rows["exclusion_reason"] = "duplicate_injury_interval"

    unique_kept = ordered.loc[~is_dup].copy()
    return unique_kept, dup_rows


def clean_and_sort(
    df: pd.DataFrame,
    cols: Dict[str, Optional[str]],
    sort_by: List[str],
    ascending: List[bool],
    *,
    dedupe_transfer_entries: bool = True,
    drop_ambiguous: bool = True,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Coerce numeric/date fields, split kept vs. excluded records, dedupe, and sort."""
    work = df.copy()

    # Coerce numeric columns cleanly (handles strings such as '43 days' in Kaggle v2)
    for key in ("days", "games_missed", "age"):
        col = cols.get(key)
        if col:
            work[col] = _coerce_numeric_series(work[col])

    # Parse date columns if present
    for key in ("start_date", "end_date"):
        col = cols.get(key)
        if col:
            work[col] = pd.to_datetime(work[col], format="mixed", errors="coerce")

    # Apply exclusion logic
    work["exclusion_reason"] = work.apply(
        lambda r: classify_row(r, cols, drop_ambiguous=drop_ambiguous), axis=1
    )

    excluded = work[work["exclusion_reason"].notna()].copy()
    kept = work[work["exclusion_reason"].isna()].drop(columns=["exclusion_reason"]).copy()

    if dedupe_transfer_entries and not kept.empty:
        kept, transfer_dups = _collapse_repeat_intervals(kept, cols)
        if not transfer_dups.empty:
            excluded = pd.concat([excluded, transfer_dups], ignore_index=True)

    # Resolve requested sort columns against actual dataset headers
    resolved_sort_cols = [cols[k] for k in sort_by if cols.get(k)]
    resolved_asc = [asc for k, asc in zip(sort_by, ascending) if cols.get(k)]

    if resolved_sort_cols:
        kept = kept.sort_values(
            by=resolved_sort_cols,
            ascending=resolved_asc,
            na_position="last",
            kind="mergesort",
        ).reset_index(drop=True)

    return kept, excluded


# ---------------------------------------------------------------------------
# 4. Reporting & CLI Entrypoint
# ---------------------------------------------------------------------------

def print_audit_report(
    total_rows: int,
    kept: pd.DataFrame,
    excluded: pd.DataFrame,
    cols: Dict[str, Optional[str]],
) -> None:
    inj_col = cols["injury"]
    kept_pct = (len(kept) / total_rows) if total_rows else 0.0
    excl_pct = (len(excluded) / total_rows) if total_rows else 0.0

    print("\n=== European Football Injuries (2020-2025) Filter Report ===")
    print(f"Total input rows : {total_rows:,}")
    print(f"Kept injuries    : {len(kept):,} ({kept_pct:.1%})")
    print(f"Excluded rows    : {len(excluded):,} ({excl_pct:.1%})")

    if not excluded.empty:
        print("\nExclusion Breakdown:")
        for reason, count in excluded["exclusion_reason"].value_counts().items():
            print(f"  - {reason:<36} {count:>6,}")

        print("\nTop 15 Excluded Labels (verify no false positives):")
        print(excluded[inj_col].value_counts().head(15).to_string())

    if not kept.empty:
        print("\nTop 15 Retained Athletic Injury Labels:")
        print(kept[inj_col].value_counts().head(15).to_string())

        if cols["league"]:
            print("\nRetained Records by League:")
            print(kept[cols["league"]].value_counts().to_string())

        if cols["season"]:
            print("\nRetained Records by Season:")
            print(kept[cols["season"]].value_counts().sort_index().to_string())


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(
        description="Filter and sort European Football Injuries (2020-2025) Kaggle records."
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        help="Path to local CSV (e.g., 'full_dataset_thesis - 1.csv'). "
             "Omit to auto-download from Kaggle via kagglehub.",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=None,
        help="Output CSV path for cleaned & sorted athletic injury records "
             "(default when exporting: european_football_injuries_clean.csv).",
    )
    parser.add_argument(
        "--audit-output",
        type=str,
        default=None,
        help="Output CSV path for excluded records with exclusion_reason "
             "(default when exporting: european_football_injuries_excluded_audit.csv).",
    )
    parser.add_argument(
        "--keep-repeat-intervals",
        action="store_true",
        help="Keep repeated entries for the same player/injury/date interval when moving clubs mid-injury.",
    )
    parser.add_argument(
        "--deduplicate",
        action="store_true",
        help="Optionally drop exact duplicate rows after filtering.",
    )
    parser.add_argument(
        "--serve",
        action="store_true",
        help="Launch the interactive local dashboard (also the default when no export flags are given).",
    )
    parser.add_argument(
        "--export-only",
        action="store_true",
        help="Write CSV files and print the audit report without launching the dashboard.",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Print the dashboard URL instead of opening a browser window.",
    )
    parser.add_argument(
        "--idle-timeout",
        type=int,
        default=1800,
        help="Seconds before an idle dashboard server shuts down automatically (default: 1800).",
    )
    args = parser.parse_args(argv)

    csv_path = resolve_dataset_path(args.input)
    df = pd.read_csv(csv_path)
    cols = map_columns(df)

    explicit_export = bool(args.export_only or args.output or args.audit_output)
    has_cli_export_intent = bool(explicit_export or args.input or args.deduplicate or args.keep_repeat_intervals)
    launch_dashboard = bool(args.serve or (not args.export_only and not has_cli_export_intent))

    if explicit_export or not launch_dashboard:
        out_path = args.output or "european_football_injuries_clean.csv"
        audit_path = args.audit_output or "european_football_injuries_excluded_audit.csv"
        kept, excluded = clean_and_sort(
            df=df,
            cols=cols,
            sort_by=["season", "league", "days", "games_missed"],
            ascending=[True, True, False, False],
            dedupe_transfer_entries=not args.keep_repeat_intervals,
        )
        if args.deduplicate:
            before = len(kept)
            kept = kept.drop_duplicates().reset_index(drop=True)
            print(f"Removed {before - len(kept):,} exact duplicate rows.")

        kept.to_csv(out_path, index=False)
        excluded.to_csv(audit_path, index=False)

        print_audit_report(len(df), kept, excluded, cols)
        print(f"\nSaved cleaned dataset : {out_path}")
        print(f"Saved exclusion audit : {audit_path}")

    if launch_dashboard:
        import injury_viewer

        injury_viewer.serve_dashboard(
            df,
            source_label=str(csv_path),
            open_browser=not args.no_browser,
            idle_timeout=args.idle_timeout,
        )


if __name__ == "__main__":
    main()
