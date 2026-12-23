#!/usr/bin/env python3
"""Filter and sort Kaggle European Football Injuries (2020-2025) records.

Designed primarily for the Kaggle CSV dataset:
"European Football Injuries (2020-2025)" (15,603 rows across Premier League,
La Liga, Bundesliga, Serie A, and Ligue 1; e.g. `full_dataset_thesis - 1.csv`).
Also supports TSV, JSON, and JSONL record exports (including Kaggle metadata
or `paperfinder --json` outputs) so text-rich records can be screened with the
methodology-comparison exception intact.

Exclusion criteria:
1. Non-injury absence labels:
   - COVID-19 / coronavirus / quarantine / isolation
   - Illness / infections / general sickness
   - Suspensions / cards / disciplinary bans
   - General fitness / rest / rotation / load management
   - Administrative / personal / international-duty absences
2. American football (NFL) or unrelated sports, UNLESS explicitly compared
   with European football for methodology.
3. Unrelated clinical diseases or non-athletic medical cases.
4. Optional scope filters (enabled by default for tabular records):
   - Top 5 European leagues (disable with --all-leagues)
   - Seasons 20/21 through 24/25 (disable with --all-seasons)

Uses only the Python standard library.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import re
import statistics
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

TARGET_LEAGUES: tuple[str, ...] = (
    "Premier League",
    "La Liga",
    "Bundesliga",
    "Serie A",
    "Ligue 1",
)

TARGET_SEASONS: frozenset[str] = frozenset(
    {"20/21", "21/22", "22/23", "23/24", "24/25"}
)

LEAGUE_ALIASES: dict[str, str] = {
    "premier league": "Premier League",
    "english premier league": "Premier League",
    "epl": "Premier League",
    "england premier league": "Premier League",
    "premier league england": "Premier League",
    "la liga": "La Liga",
    "laliga": "La Liga",
    "spanish la liga": "La Liga",
    "la liga spain": "La Liga",
    "laliga ea sports": "La Liga",
    "laliga santander": "La Liga",
    "primera division": "La Liga",
    "bundesliga": "Bundesliga",
    "1. bundesliga": "Bundesliga",
    "1 bundesliga": "Bundesliga",
    "german bundesliga": "Bundesliga",
    "bundesliga germany": "Bundesliga",
    "serie a": "Serie A",
    "serie a tim": "Serie A",
    "serie a enilive": "Serie A",
    "italian serie a": "Serie A",
    "serie a italy": "Serie A",
    "ligue 1": "Ligue 1",
    "ligue1": "Ligue 1",
    "french ligue 1": "Ligue 1",
    "ligue 1 france": "Ligue 1",
    "ligue 1 uber eats": "Ligue 1",
    "ligue 1 mcdonalds": "Ligue 1",
    "ligue 1 mcdonald's": "Ligue 1",
}

FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "season": ("season", "competitive year", "year"),
    "injury": (
        "injury",
        "injury type",
        "injury type raw",
        "diagnosis",
        "absence reason",
        "reason for absence",
        "reason",
        "absence",
    ),
    "days": (
        "days",
        "days out",
        "days missed",
        "duration days",
        "sidelined days",
    ),
    "games_missed": (
        "games missed",
        "matches missed",
        "missed games",
        "missed matches",
        "games",
        "matches",
    ),
    "from_date": (
        "injury from parsed",
        "injury from",
        "from date",
        "start date",
        "date from",
        "injury start",
    ),
    "until_date": (
        "injury until parsed",
        "injury until",
        "until date",
        "end date",
        "date until",
        "injury end",
    ),
    "player": ("name", "player", "player name", "full name", "athlete"),
    "age": ("age", "player age", "age at injury"),
    "position": ("position", "playing position", "player position"),
    "club": ("club", "team", "club name", "team name"),
    "league": ("league", "league name", "competition", "national league"),
    "sport": ("sport", "sport name"),
    "title": ("title", "dataset title", "name"),
    "description": (
        "abstract",
        "description",
        "subtitle",
        "summary",
        "notes",
        "tags",
        "keywords",
    ),
}

EMPTY_MARKERS: frozenset[str] = frozenset(
    {"", "-", "--", "n/a", "na", "null", "none", "nan", "?"}
)

# ---------------------------------------------------------------------------
# Compiled classification patterns (word-boundary guarded to prevent leakage)
# ---------------------------------------------------------------------------

_COVID_QUARANTINE_RE = re.compile(
    r"\b("
    r"corona\s*virus|coronavirus|corona|"
    r"covid(?:\s*-\s*19|\s*19)?|"
    r"sars[-\s]*cov[-\s]*2|"
    r"quarantin\w*|"
    r"self[-\s]*isolation|isolation|"
    r"pandemic\s+protocol\w*|"
    r"health\s+and\s+safety\s+protocol\w*|"
    r"close\s+contact"
    r")\b",
    re.IGNORECASE,
)

_ILLNESS_RE = re.compile(
    r"\b("
    r"ill|illness\w*|sick|sickness|unwell|under\s+the\s+weather|"
    r"infection\w*|viral|virus|bacterial|"
    r"flu|flu[-\s]*like|influenza|cold|common\s+cold|cold\s+symptoms?|"
    r"fever|gastro\w*|"
    r"stomach\s+(?:bug|flu|virus|infection|issues?|problems?|upset|ache)|"
    r"food\s+poisoning|tonsillitis|bronchitis|pneumonia|sinusitis|"
    r"strep(?:\s+throat)?|pharyngitis|laryngitis|"
    r"ear\s+infection|eye\s+infection|conjunctivitis|throat\s+infection|"
    r"chest\s+infection|skin\s+infection|respiratory\s+(?:infection|illness|issue|virus|problem)s?|"
    r"urinary(?:\s+tract)?\s+infection|bladder\s+infection|uti|"
    r"migraine\w*|headache\w*|toothache|wisdom\s+(?:tooth|teeth)|"
    r"dental\s+(?:infection|abscess|surgery|extraction|issue|problem)s?|"
    r"abscess|shingles|chicken\s*pox|mumps|measles|dengue|malaria|"
    r"mononucleosis|mono|glandular\s+fever|"
    r"allerg(?:y|ies)|allergic\s+reaction|"
    r"fungal|cellulitis|vertigo|dizziness|nausea|vomiting|diarrh?oea|"
    r"digestive|intestinal|bowel(?:\s+issue|\s+problem|\s+infection)?|"
    r"angina|kidney\s+stones?|gallstones?|"
    r"health\s+problems?|medical\s+issues?"
    r")\b",
    re.IGNORECASE,
)

_SUSPENSION_RE = re.compile(
    r"\b("
    r"suspend\w*|suspension\w*|"
    r"red\s+card|yellow\s+card|card\s+suspension|two\s+yellow\s+cards?|indirect\s+card|"
    r"booking\s+suspension|sent\s+off|disciplinary|"
    r"ban|banned|doping\s+(?:ban|violation|suspension)|"
    r"club\s+suspension|internal\s+suspension|"
    r"fifa\s+ban|uefa\s+ban|fa\s+ban"
    r")\b",
    re.IGNORECASE,
)

_FITNESS_REST_RE = re.compile(
    r"\b("
    r"rest|rested|resting|"
    r"squad\s+rotation|rotation|"
    r"load\s+management|manage[ds]?\s+load|workload|"
    r"fitness|lack\s+of\s+(?:match\s+)?fitness|match\s+fitness|not\s+match\s+fit|unfit|"
    r"training\s+deficit|conditioning|reconditioning|"
    r"pre[-\s]*season|build[-\s]*up|match\s+sharpness|"
    r"tiredness|general\s+fatigue|individual\s+training|fitness\s+training|"
    r"special\s+training|no\s+match\s+practice"
    r")\b"
    r"|^\s*(?:fatigue|recovery|precaution(?:ary)?)\s*$",
    re.IGNORECASE,
)

_MUSCLE_FATIGUE_RE = re.compile(
    r"\b(?:muscle|muscular)\s+fatigue\b",
    re.IGNORECASE,
)

_ADMIN_PERSONAL_RE = re.compile(
    r"\b("
    r"international\s+duty|national\s+team|call[-\s]*up|"
    r"not\s+eligible|ineligible|no\s+eligibility|unregistered|registration\s+issue|"
    r"not\s+in\s+squad|coach(?:'s)?\s+decision|manager(?:'s)?\s+decision|tactical(?:\s+decision)?|"
    r"personal\s+reasons?|family\s+reasons?|compassionate\s+leave|paternity(?:\s+leave)?|"
    r"bereavement|special\s+leave|leave\s+of\s+absence|excused|unexcused|"
    r"transfer\s+(?:saga|pending|issue|delay|ban)|contract\s+(?:dispute|issue)|"
    r"visa(?:\s+issue)?|work\s+permit|travel\s+(?:issue|delay)|paperwork|"
    r"olympic\s+games?|afcon|copa\s+america|asian\s+cup"
    r")\b"
    r"|^\s*(?:absent|absence|other\s+absence|personal\s+absence|missing|unknown|unknown\s+absence|transfer)\s*$",
    re.IGNORECASE,
)

_UNKNOWN_INJURY_RE = re.compile(
    r"^\s*(?:unknown\s+injury|unspecified\s+injury|injury|not\s+specified)\s*$",
    re.IGNORECASE,
)

_ORTHOPEDIC_INJURY_GUARD_RE = re.compile(
    r"\b("
    r"concussion|fracture|broken|tear|torn|rupture|sprain|strain|"
    r"dislocat\w*|subluxat\w*|bruis\w*|contusion|lacerat\w*|ligament|"
    r"menisc\w*|hamstring|groin|adductor|calf|thigh|quadriceps|achilles|"
    r"tendon|knee|ankle|foot|toe|heel|shin|hip|pelvis|back|shoulder|elbow|"
    r"wrist|hand|finger|thumb|arm|rib|jaw|orbital|cheekbone|nose|"
    r"arthroscopy|cruciate|acl|mcl|lcl|pcl|syndesmosis|bursitis|"
    r"sports\s+hernia|athletic\s+pubalgia|inguinal\s+hernia|pubalgia|"
    r"osteitis\s+pubis|dead\s+leg|knock|muscular|muscle\s+injury"
    r")\b",
    re.IGNORECASE,
)

_UNRELATED_SPORT_RE = re.compile(
    r"\b("
    r"nfl|american\s+football|gridiron|college\s+football|ncaa\s+football|"
    r"cfl|xfl|ufl|super\s+bowl|quarterback|linebacker|running\s+back|"
    r"wide\s+receiver|tight\s+end|touchdown|"
    r"nba|wnba|basketball|ncaa\s+basketball|"
    r"mlb|baseball|"
    r"nhl|ice\s+hockey|field\s+hockey|hockey|"
    r"cricket|rugby|afl|australian\s+rules|aussie\s+rules|nrl|gaelic\s+football|"
    r"tennis|atp|wta|golf|pga|formula\s+1|f1|motorsport|"
    r"ufc|mma|boxing|wrestling|volleyball|handball|cycling|swimming|"
    r"track\s+and\s+field|marathon|running\s+injur\w*|skiing|snowboarding|"
    r"gymnastics|badminton|table\s+tennis|squash|horse\s+racing|esports|"
    r"rowing|water\s+polo|lacrosse|softball|kabaddi|futsal"
    r")\b",
    re.IGNORECASE,
)

_EUROPEAN_FOOTBALL_REF_RE = re.compile(
    r"\b("
    r"european\s+football|association\s+football|soccer|footballer\w*|"
    r"premier\s+league|epl|la\s+liga|laliga|bundesliga|serie\s+a|ligue\s+1|"
    r"uefa|fifa|top\s*5\s+(?:european\s+)?leagues?"
    r")\b",
    re.IGNORECASE,
)

_METHODOLOGY_COMPARISON_RE = re.compile(
    r"\b("
    r"compared?\s+(?:to|with)|comparison\s+(?:with|to|between|across)|"
    r"cross[-\s]*sport|methodolog\w*|benchmark\w*|"
    r"reporting\s+standard\w*|surveillance\s+framework\w*|"
    r"consensus\s+statement\w*|injury\s+definition\w*|"
    r"osics|strobe|transferab\w*|external\s+validation|"
    r"generalizab\w*|baseline\s+model\w*|compatible\s+mapping|"
    r"harmoniz\w*|cross[-\s]*league"
    r")\b",
    re.IGNORECASE,
)

_CLINICAL_DISEASE_RE = re.compile(
    r"\b("
    r"heart(?:\s+(?:problem|issue|disease|condition|surgery|attack|failure|rhythm))?|"
    r"cardiac|arrhythmia|myocarditis|pericarditis|atrial\s+fibrillation|"
    r"coronary|myocardial|pacemaker|valve\s+(?:disease|surgery|replacement|problem)|"
    r"stroke|cerebrovascular|aneurysm|thrombosis|deep\s+vein|dvt|"
    r"pulmonary\s+embolism|blood\s+clot|embolism|hypertension|"
    r"cancer\w*|carcinoma|tumou?r\w*|lymphoma|leukae?mia|melanoma|sarcoma|"
    r"chemotherapy|radiotherapy|biopsy|malignant|oncolog\w*|neoplasm|"
    r"diabetes|diabetic|thyroid|crohn(?:'s)?|colitis|celiac|lupus|"
    r"multiple\s+sclerosis|rheumatoid\s+arthritis|psoriatic\s+arthritis|gout|"
    r"ana?emia|epilep\w*|seizure\w*|parkinson(?:'s)?|alzheimer(?:'s)?|dementia|"
    r"fibromyalgia|chronic\s+fatigue|"
    r"kidney\s+(?:disease|failure|problem|surgery|transplant)|renal|"
    r"liver\s+(?:disease|failure|problem|surgery)|cirrhosis|pancreatitis|"
    r"appendic(?:itis|ectomy)|appendix|peptic\s+ulcer|stomach\s+ulcer|"
    r"tuberculosis|hiv|aids|hepatitis|meningitis|sepsis|"
    r"sickle\s+cell|ha?emophilia|psoriasis|eczema|glaucoma|cataract|"
    r"gallbladder|cholecystectomy|hiatal\s+hernia|umbilical\s+hernia|"
    r"varicose\s+veins?|vasectomy|tonsillectomy|sinus\s+surgery|eye\s+surgery|"
    r"root\s+canal|tooth\s+extraction|pneumothorax|collapsed\s+lung|"
    r"depression|depressive|anxiety|burnout|mental\s+health|psychiatric|"
    r"psychological|eating\s+disorder|anorexia|bulimia|addiction|"
    r"alcohol\w*|drug\s+overdose|substance\s+abuse|insomnia|sleep\s+disorder|"
    r"non[-\s]*athletic|sedentary|elderly|geriatric|nursing\s+home|"
    r"inpatient|icu|hospitalized|"
    r"car\s+accident|motor\s+vehicle|traffic\s+accident|domestic\s+accident|"
    r"workplace\s+injur\w*|occupational\s+injur\w*|"
    r"pregnancy|maternity|postpartum|obstetric|gynecolog\w*|neonatal|"
    r"pediatric\s+cancer|diabetic\s+foot|stroke\s+patients?"
    r")\b",
    re.IGNORECASE,
)

# Clauses that explicitly state an absence/disease is excluded or used only as
# an example inside a dataset/paper description (never applied to tabular labels).
_DESC_EXAMPLE_OR_EXCLUSION_RE = re.compile(
    r"(?:\(\s*(?:e\.g\.|excluding|excludes?|without|except|removed?|"
    r"filtered?\s+out|omit(?:ted|ting)?|not\s+including)[^)]*\)|"
    r"\b(?:excluding|excludes?|without|except|removed?|filtered?\s+out|"
    r"omit(?:ted|ting)?|not\s+including)\b[^.;\n]*)",
    re.IGNORECASE,
)

_FOOTBALL_INJURY_CONTEXT_RE = re.compile(
    r"\b("
    r"hamstring|cruciate|acl|mcl|meniscus|ankle|knee|groin|adductor|calf|"
    r"muscle\s+injur\w*|muscular|strain|sprain|fracture|tear|ligament|"
    r"tendon|achilles|concussion|injur(?:y|ies)|recovery\s+time|games\s+missed"
    r")\b",
    re.IGNORECASE,
)


@dataclass
class FilterOptions:
    date_order: str = "mdy"
    all_leagues: bool = False
    all_seasons: bool = False
    exclude_unknown: bool = False
    exclude_muscle_fatigue: bool = False
    dedupe_intervals: bool = False


@dataclass
class EvaluatedRecord:
    raw: dict[str, Any]
    status: str  # "kept" or "excluded"
    category: str
    reason: str
    matched_terms: list[str] = field(default_factory=list)
    methodology_comparison: bool = False
    review_flags: list[str] = field(default_factory=list)
    normalized_league: str = ""
    normalized_season: str = ""
    parsed_days: float | int | None = None
    parsed_games_missed: int | None = None
    parsed_age: int | None = None
    parsed_from_date: str = ""
    parsed_until_date: str = ""
    injury_value: str = ""
    player_value: str = ""
    club_value: str = ""
    position_value: str = ""
    repeat_interval_flag: str = ""


def _norm_header(name: str) -> str:
    return re.sub(r"[\s_\-/]+", " ", name.strip().lower())


def _is_empty(val: Any) -> bool:
    if val is None:
        return True
    return str(val).strip().lower() in EMPTY_MARKERS


def _str_val(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, list):
        return " ".join(str(x).strip() for x in val if x is not None).strip()
    return str(val).strip()


def resolve_field_map(fieldnames: list[str]) -> dict[str, str]:
    """Map canonical keys to the first matching source column name."""
    norm_to_raw: dict[str, str] = {}
    for col in fieldnames:
        key = _norm_header(col)
        norm_to_raw.setdefault(key, col)

    mapping: dict[str, str] = {}
    for canonical, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in norm_to_raw:
                mapping[canonical] = norm_to_raw[alias]
                break
    return mapping


def _extract_field(row: dict[str, Any], field_map: dict[str, str], key: str) -> str:
    col = field_map.get(key)
    if col is None:
        return ""
    return _str_val(row.get(col))


def normalize_league(raw: str) -> str:
    if _is_empty(raw):
        return ""
    cleaned = re.sub(r"[()]", " ", raw.strip().lower())
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return LEAGUE_ALIASES.get(cleaned, raw.strip())


def normalize_season(raw: str) -> str:
    if _is_empty(raw):
        return ""
    s = raw.strip()
    # e.g. "2020/2021", "2020-21", "20/21", "2024 / 2025"
    m = re.match(r"^(?:20)?(\d{2})\s*[/\-]\s*(?:20)?(\d{2})$", s)
    if m:
        return f"{m.group(1)}/{m.group(2)}"
    return s


def _season_in_scope(norm_season: str) -> bool:
    if norm_season in TARGET_SEASONS:
        return True
    # Allow bare publication/dataset years within 2020-2025 for metadata records
    if re.match(r"^202[0-5]$", norm_season):
        return True
    return False


def parse_number(raw: Any) -> float | int | None:
    if _is_empty(raw):
        return None
    if isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        num = float(raw)
    else:
        s = str(raw).strip().replace(",", "")
        m = re.search(r"-?\d+(?:\.\d+)?", s)
        if not m:
            return None
        num = float(m.group(0))
    if num < 0:
        return None
    if num.is_integer():
        return int(num)
    return round(num, 2)


def parse_age(raw: Any) -> int | None:
    num = parse_number(raw)
    if num is None:
        return None
    age = int(round(num))
    if 14 <= age <= 55:
        return age
    return None


def parse_date(raw: Any, date_order: str = "mdy") -> str:
    """Parse common date formats into YYYY-MM-DD, returning '' if unparseable."""
    if _is_empty(raw):
        return ""
    s = str(raw).strip()
    # Strip ISO time component if present
    s = re.sub(r"[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?$", "", s)

    # ISO YYYY-MM-DD or YYYY/MM/DD
    m = re.match(r"^(\d{4})[/\-](\d{1,2})[/\-](\d{1,2})$", s)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            return dt.date(y, mo, d).isoformat()
        except ValueError:
            return ""

    # Numeric XX-YY-YYYY or XX/YY/YYYY
    m = re.match(r"^(\d{1,2})[/\-](\d{1,2})[/\-](\d{4})$", s)
    if m:
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if a > 12 and b <= 12:
            d, mo = a, b
        elif b > 12 and a <= 12:
            mo, d = a, b
        elif date_order == "dmy":
            d, mo = a, b
        else:
            mo, d = a, b
        try:
            return dt.date(y, mo, d).isoformat()
        except ValueError:
            return ""

    for fmt in ("%b %d, %Y", "%d %b %Y", "%B %d, %Y", "%d %B %Y"):
        try:
            return dt.datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return ""


def _find_terms(pattern: re.Pattern[str], text: str) -> list[str]:
    if not text:
        return []
    seen: list[str] = []
    for m in pattern.finditer(text):
        term = re.sub(r"\s+", " ", m.group(0).strip().lower())
        if term not in seen:
            seen.append(term)
    return seen


def _is_methodology_comparison(text: str) -> bool:
    return bool(
        _EUROPEAN_FOOTBALL_REF_RE.search(text)
        and _METHODOLOGY_COMPARISON_RE.search(text)
    )


def _strip_description_exclusions(text: str) -> str:
    return _DESC_EXAMPLE_OR_EXCLUSION_RE.sub(" ", text)


def _has_tabular_injury_schema(field_map: dict[str, str]) -> bool:
    # A tabular dataset row has a dedicated `injury` field. Note that `name`
    # maps to both `player` and `title`, so we check `injury` specifically.
    return "injury" in field_map


def classify_record(
    raw: dict[str, Any],
    field_map: dict[str, str],
    options: FilterOptions,
) -> EvaluatedRecord:
    """Evaluate a single tabular row or metadata record against all rules."""
    is_tabular = _has_tabular_injury_schema(field_map)

    injury = _extract_field(raw, field_map, "injury")
    league_raw = _extract_field(raw, field_map, "league")
    season_raw = _extract_field(raw, field_map, "season")
    club = _extract_field(raw, field_map, "club")
    position = _extract_field(raw, field_map, "position")
    player = _extract_field(raw, field_map, "player")
    sport_raw = _extract_field(raw, field_map, "sport")
    title = "" if is_tabular else _extract_field(raw, field_map, "title")
    description = "" if is_tabular else _extract_field(raw, field_map, "description")

    norm_league = normalize_league(league_raw)
    norm_season = normalize_season(season_raw)
    parsed_days = parse_number(_extract_field(raw, field_map, "days"))
    games_raw = parse_number(_extract_field(raw, field_map, "games_missed"))
    parsed_games = int(round(games_raw)) if games_raw is not None else None
    parsed_age = parse_age(_extract_field(raw, field_map, "age"))
    parsed_from = parse_date(_extract_field(raw, field_map, "from_date"), options.date_order)
    parsed_until = parse_date(_extract_field(raw, field_map, "until_date"), options.date_order)

    ev = EvaluatedRecord(
        raw=raw,
        status="kept",
        category="football_injury",
        reason="retained_injury_record",
        normalized_league=norm_league,
        normalized_season=norm_season,
        parsed_days=parsed_days,
        parsed_games_missed=parsed_games,
        parsed_age=parsed_age,
        parsed_from_date=parsed_from,
        parsed_until_date=parsed_until,
        injury_value=injury,
        player_value=player,
        club_value=club,
        position_value=position,
    )

    def _exclude(category: str, reason: str, terms: list[str] | None = None) -> EvaluatedRecord:
        ev.status = "excluded"
        ev.category = category
        ev.reason = reason
        ev.matched_terms = terms or []
        return ev

    # 1. Check unrelated sports / NFL (with methodology-comparison exception)
    if is_tabular:
        sport_context = " | ".join(x for x in (sport_raw, league_raw, club) if x)
        sport_hits = _find_terms(_UNRELATED_SPORT_RE, sport_context)
        if sport_hits:
            return _exclude(
                "unrelated_sport",
                f"unrelated sport/league ({', '.join(sport_hits)})",
                sport_hits,
            )
    else:
        clean_title = _strip_description_exclusions(title)
        clean_desc = _strip_description_exclusions(description)
        full_text = f"{title} {description} {sport_raw} {league_raw}".strip()
        primary_text = f"{clean_title} {sport_raw} {league_raw}".strip()
        title_sport_hits = _find_terms(_UNRELATED_SPORT_RE, primary_text)
        desc_sport_hits = _find_terms(_UNRELATED_SPORT_RE, clean_desc)
        sport_hits = title_sport_hits or desc_sport_hits
        if sport_hits:
            if _is_methodology_comparison(full_text):
                ev.methodology_comparison = True
                ev.review_flags.append("methodology_comparison_retained")
            elif title_sport_hits or not _FOOTBALL_INJURY_CONTEXT_RE.search(primary_text):
                return _exclude(
                    "unrelated_sport",
                    f"unrelated sport without methodology comparison ({', '.join(sport_hits)})",
                    sport_hits,
                )

    # 2. Tabular injury-label classification
    if is_tabular:
        if _is_empty(injury):
            return _exclude("missing_injury_label", "empty or placeholder injury label")

        # 2a. COVID-19 / coronavirus / quarantine
        covid_hits = _find_terms(_COVID_QUARANTINE_RE, injury)
        if covid_hits:
            return _exclude(
                "non_injury_covid_quarantine",
                f"non-injury COVID/quarantine absence ({', '.join(covid_hits)})",
                covid_hits,
            )

        # 2b. Suspensions / cards / disciplinary bans
        susp_hits = _find_terms(_SUSPENSION_RE, injury)
        if susp_hits:
            return _exclude(
                "non_injury_suspension",
                f"non-injury suspension/ban ({', '.join(susp_hits)})",
                susp_hits,
            )

        # 2c. General fitness / rest / rotation / load management
        fitness_hits = _find_terms(_FITNESS_REST_RE, injury)
        if fitness_hits:
            return _exclude(
                "non_injury_fitness_rest",
                f"non-injury fitness/rest absence ({', '.join(fitness_hits)})",
                fitness_hits,
            )

        muscle_fatigue_hits = _find_terms(_MUSCLE_FATIGUE_RE, injury)
        if muscle_fatigue_hits:
            if options.exclude_muscle_fatigue:
                return _exclude(
                    "non_injury_fitness_rest",
                    f"muscle fatigue excluded by flag ({', '.join(muscle_fatigue_hits)})",
                    muscle_fatigue_hits,
                )
            ev.review_flags.append("muscle_fatigue")

        # 2d. Administrative / international duty / personal absences
        admin_hits = _find_terms(_ADMIN_PERSONAL_RE, injury)
        if admin_hits:
            return _exclude(
                "non_injury_admin_personal",
                f"non-injury administrative/personal absence ({', '.join(admin_hits)})",
                admin_hits,
            )

        # 2e. Clinical diseases / non-athletic medical cases
        # Check before generic illness so specific diseases get their own bucket.
        ortho_guard = bool(_ORTHOPEDIC_INJURY_GUARD_RE.search(injury))
        clinical_hits = _find_terms(_CLINICAL_DISEASE_RE, injury)
        if clinical_hits and not (ortho_guard and set(clinical_hits) <= {"heart", "stroke"}):
            return _exclude(
                "clinical_disease_non_athletic",
                f"unrelated clinical disease/non-athletic medical case ({', '.join(clinical_hits)})",
                clinical_hits,
            )

        # 2f. Illness / infection / general sickness
        ill_hits = _find_terms(_ILLNESS_RE, injury)
        if ill_hits and not (ortho_guard and set(ill_hits) <= {"headache", "headaches", "dizziness"}):
            return _exclude(
                "non_injury_illness",
                f"non-injury illness/infection ({', '.join(ill_hits)})",
                ill_hits,
            )

        # 2g. Unknown / unspecified injury label
        if _UNKNOWN_INJURY_RE.match(injury):
            if options.exclude_unknown:
                return _exclude(
                    "unknown_injury_label",
                    "unspecified/unknown injury label excluded by flag",
                    [injury.lower()],
                )
            ev.review_flags.append("unknown_injury_label")

        if re.search(r"\binguinal\s+hernia\b", injury, re.IGNORECASE):
            ev.review_flags.append("inguinal_hernia")

        # 2h. Scope checks: league & season (when present in the record)
        if not options.all_leagues and norm_league and norm_league not in TARGET_LEAGUES:
            return _exclude(
                "out_of_scope_league",
                f"league outside Top 5 European leagues ({norm_league})",
                [norm_league.lower()],
            )

        if not options.all_seasons and norm_season and not _season_in_scope(norm_season):
            return _exclude(
                "out_of_scope_season",
                f"season outside 2020-2025 window ({norm_season})",
                [norm_season.lower()],
            )

        return ev

    # 3. Metadata / text-rich record classification (no `injury` column)
    clean_title = _strip_description_exclusions(title).strip()
    clean_desc = _strip_description_exclusions(description)
    primary_title = title.strip()
    title_has_football_injury = bool(
        _EUROPEAN_FOOTBALL_REF_RE.search(primary_title)
        and _FOOTBALL_INJURY_CONTEXT_RE.search(primary_title)
    )

    for category, pattern, label in (
        ("non_injury_covid_quarantine", _COVID_QUARANTINE_RE, "COVID-19/quarantine"),
        ("non_injury_suspension", _SUSPENSION_RE, "suspension/disciplinary"),
        ("non_injury_fitness_rest", _FITNESS_REST_RE, "general fitness/rest"),
        ("non_injury_admin_personal", _ADMIN_PERSONAL_RE, "administrative/personal absence"),
        ("clinical_disease_non_athletic", _CLINICAL_DISEASE_RE, "unrelated clinical disease/non-athletic case"),
        ("non_injury_illness", _ILLNESS_RE, "illness/infection"),
    ):
        t_hits = _find_terms(pattern, clean_title)
        if t_hits and not (
            category == "non_injury_illness"
            and _ORTHOPEDIC_INJURY_GUARD_RE.search(primary_title)
            and set(t_hits) <= {"headache", "headaches", "dizziness"}
        ):
            return _exclude(
                category,
                f"primarily {label} ({', '.join(t_hits)})",
                t_hits,
            )

        if not title_has_football_injury:
            d_hits = _find_terms(pattern, clean_desc)
            if d_hits and not _FOOTBALL_INJURY_CONTEXT_RE.search(f"{primary_title} {clean_desc}"):
                return _exclude(
                    category,
                    f"primarily {label} ({', '.join(d_hits)})",
                    d_hits,
                )

    if not options.all_leagues and norm_league and norm_league not in TARGET_LEAGUES:
        return _exclude(
            "out_of_scope_league",
            f"league outside Top 5 European leagues ({norm_league})",
            [norm_league.lower()],
        )

    if not options.all_seasons and norm_season and not _season_in_scope(norm_season):
        return _exclude(
            "out_of_scope_season",
            f"season outside 2020-2025 window ({norm_season})",
            [norm_season.lower()],
        )

    if ev.methodology_comparison:
        ev.category = "football_injury_methodology_comparison"
        ev.reason = "retained_methodology_comparison"

    return ev


def _interval_key(ev: EvaluatedRecord) -> tuple[str, str, str, str] | None:
    player = re.sub(r"\s+", " ", ev.player_value.strip().lower())
    injury = re.sub(r"\s+", " ", ev.injury_value.strip().lower())
    if not (player and injury and ev.parsed_from_date):
        return None
    return (player, injury, ev.parsed_from_date, ev.parsed_until_date)


def _sort_value(ev: EvaluatedRecord, sort_by: str, descending: bool) -> Any:
    def _opt_num(val: float | int | None) -> tuple[int, float]:
        if val is None:
            return (1, 0.0)
        return (0, -float(val) if descending else float(val))

    def _opt_str(val: str) -> tuple[int, str]:
        s = val.strip().lower()
        if not s:
            return (1, "")
        return (0, s)

    if sort_by == "default":
        league_rank = (
            TARGET_LEAGUES.index(ev.normalized_league)
            if ev.normalized_league in TARGET_LEAGUES
            else len(TARGET_LEAGUES)
        )
        days_key = (1, 0.0) if ev.parsed_days is None else (0, -float(ev.parsed_days))
        games_key = (
            (1, 0) if ev.parsed_games_missed is None else (0, -ev.parsed_games_missed)
        )
        return (
            league_rank,
            _opt_str(ev.normalized_league),
            _opt_str(ev.normalized_season),
            days_key,
            games_key,
            _opt_str(ev.injury_value),
            _opt_str(ev.player_value),
        )
    if sort_by == "days":
        return _opt_num(ev.parsed_days)
    if sort_by == "games_missed":
        return _opt_num(ev.parsed_games_missed)
    if sort_by == "age":
        return _opt_num(ev.parsed_age)
    if sort_by == "season":
        return _opt_str(ev.normalized_season)
    if sort_by == "league":
        return _opt_str(ev.normalized_league)
    if sort_by == "club":
        return _opt_str(ev.club_value)
    if sort_by == "position":
        return _opt_str(ev.position_value)
    if sort_by == "injury":
        return _opt_str(ev.injury_value)
    if sort_by == "player":
        return _opt_str(ev.player_value)
    if sort_by == "date":
        return _opt_str(ev.parsed_from_date)
    raise ValueError(f"unsupported sort key: {sort_by}")


def filter_and_sort(
    records: list[dict[str, Any]],
    fieldnames: list[str],
    options: FilterOptions | None = None,
    *,
    sort_by: str = "default",
    descending: bool | None = None,
) -> tuple[list[EvaluatedRecord], list[EvaluatedRecord], dict[str, Any]]:
    """Filter, annotate, optionally dedupe intervals, and sort records."""
    opts = options or FilterOptions()
    field_map = resolve_field_map(fieldnames)

    kept: list[EvaluatedRecord] = []
    excluded: list[EvaluatedRecord] = []
    seen_intervals: dict[tuple[str, str, str, str], int] = {}
    repeat_groups: Counter[tuple[str, str, str, str]] = Counter()

    for raw in records:
        ev = classify_record(raw, field_map, opts)
        if ev.status == "excluded":
            excluded.append(ev)
            continue

        ikey = _interval_key(ev)
        if ikey is not None:
            repeat_groups[ikey] += 1
            if ikey in seen_intervals:
                ev.repeat_interval_flag = "duplicate_candidate"
                if opts.dedupe_intervals:
                    ev.status = "excluded"
                    ev.category = "duplicate_interval"
                    ev.reason = (
                        f"repeated player/injury/date interval "
                        f"({ev.player_value} | {ev.injury_value} | {ev.parsed_from_date})"
                    )
                    excluded.append(ev)
                    continue
            else:
                seen_intervals[ikey] = 1
        kept.append(ev)

    if sort_by == "default":
        kept.sort(key=lambda ev: _sort_value(ev, "default", False))
    else:
        is_numeric = sort_by in {"days", "games_missed", "age"}
        use_desc = is_numeric if descending is None else descending
        if is_numeric:
            kept.sort(key=lambda ev: _sort_value(ev, sort_by, use_desc))
        else:
            # Keep missing text/date values at the end even when reversing.
            present = [ev for ev in kept if _sort_value(ev, sort_by, False)[0] == 0]
            missing = [ev for ev in kept if _sort_value(ev, sort_by, False)[0] == 1]
            present.sort(key=lambda ev: _sort_value(ev, sort_by, False)[1], reverse=use_desc)
            kept = present + missing

    excluded_by_category = Counter(ev.category for ev in excluded)
    kept_by_league = Counter(ev.normalized_league or "(unspecified)" for ev in kept)
    kept_by_season = Counter(ev.normalized_season or "(unspecified)" for ev in kept)
    top_kept_injuries = Counter(ev.injury_value for ev in kept if ev.injury_value).most_common(15)
    top_excluded_labels = Counter(
        ev.injury_value or _extract_field(ev.raw, field_map, "title")
        for ev in excluded
        if ev.injury_value or _extract_field(ev.raw, field_map, "title")
    ).most_common(15)

    days_vals = [float(ev.parsed_days) for ev in kept if ev.parsed_days is not None]
    games_vals = [ev.parsed_games_missed for ev in kept if ev.parsed_games_missed is not None]
    dup_group_count = sum(1 for c in repeat_groups.values() if c > 1)
    dup_extra_rows = sum(c - 1 for c in repeat_groups.values() if c > 1)

    total = len(records)
    summary: dict[str, Any] = {
        "total_records": total,
        "kept_records": len(kept),
        "excluded_records": len(excluded),
        "kept_pct": round((len(kept) / total) * 100, 2) if total else 0.0,
        "excluded_pct": round((len(excluded) / total) * 100, 2) if total else 0.0,
        "detected_fields": field_map,
        "options": {
            "date_order": opts.date_order,
            "all_leagues": opts.all_leagues,
            "all_seasons": opts.all_seasons,
            "exclude_unknown": opts.exclude_unknown,
            "exclude_muscle_fatigue": opts.exclude_muscle_fatigue,
            "dedupe_intervals": opts.dedupe_intervals,
            "sort_by": sort_by,
        },
        "excluded_by_category": dict(excluded_by_category.most_common()),
        "kept_by_league": dict(kept_by_league.most_common()),
        "kept_by_season": dict(sorted(kept_by_season.items())),
        "methodology_comparison_retained": sum(1 for ev in kept if ev.methodology_comparison),
        "review_flagged_kept": sum(1 for ev in kept if ev.review_flags),
        "repeat_interval_groups": dup_group_count,
        "repeat_interval_extra_rows": dup_extra_rows,
        "days_stats": {
            "count": len(days_vals),
            "total": round(sum(days_vals), 2) if days_vals else 0,
            "median": round(statistics.median(days_vals), 2) if days_vals else 0,
            "max": max(days_vals) if days_vals else 0,
        },
        "games_missed_stats": {
            "count": len(games_vals),
            "total": sum(games_vals) if games_vals else 0,
            "median": round(statistics.median(games_vals), 2) if games_vals else 0,
            "max": max(games_vals) if games_vals else 0,
        },
        "top_kept_injuries": [{"label": k, "count": v} for k, v in top_kept_injuries],
        "top_excluded_labels": [{"label": k, "count": v} for k, v in top_excluded_labels],
    }
    return kept, excluded, summary


# ---------------------------------------------------------------------------
# I/O helpers
# ---------------------------------------------------------------------------

AUDIT_COLUMNS: tuple[str, ...] = (
    "filter_status",
    "filter_category",
    "filter_reason",
    "matched_terms",
    "methodology_comparison",
    "review_flags",
    "repeat_interval_flag",
    "normalized_league",
    "normalized_season",
    "parsed_days",
    "parsed_games_missed",
    "parsed_age",
    "parsed_from_date",
    "parsed_until_date",
)


def load_records(path: Path) -> tuple[list[dict[str, Any]], list[str]]:
    suffix = path.suffix.lower()
    if suffix in {".csv", ".tsv"}:
        delim = "\t" if suffix == ".tsv" else ","
        with path.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f, delimiter=delim)
            fieldnames = list(reader.fieldnames or [])
            rows = [dict(r) for r in reader]
        return rows, fieldnames

    if suffix == ".jsonl":
        rows = []
        fieldnames: list[str] = []
        seen: set[str] = set()
        with path.open("r", encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                obj = json.loads(line)
                if not isinstance(obj, dict):
                    raise ValueError(f"expected JSON object per line in {path}")
                rows.append(obj)
                for k in obj.keys():
                    if k not in seen:
                        seen.add(k)
                        fieldnames.append(k)
        return rows, fieldnames

    if suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(data, dict):
            for key in ("records", "data", "papers", "results", "datasets", "rows"):
                if isinstance(data.get(key), list):
                    data = data[key]
                    break
            else:
                raise ValueError(
                    f"JSON object in {path} does not contain a list under records/data/papers/results/datasets/rows"
                )
        if not isinstance(data, list):
            raise ValueError(f"expected a JSON list of records in {path}")
        rows = []
        fieldnames = []
        seen = set()
        for obj in data:
            if not isinstance(obj, dict):
                raise ValueError(f"expected dict records in {path}")
            rows.append(obj)
            for k in obj.keys():
                if k not in seen:
                    seen.add(k)
                    fieldnames.append(k)
        return rows, fieldnames

    raise ValueError(f"unsupported file extension '{suffix}' (use .csv, .tsv, .json, or .jsonl)")


def _serialize_row(ev: EvaluatedRecord, include_audit: bool) -> dict[str, Any]:
    out = dict(ev.raw)
    if not include_audit:
        return out
    out["filter_status"] = ev.status
    out["filter_category"] = ev.category
    out["filter_reason"] = ev.reason
    out["matched_terms"] = "; ".join(ev.matched_terms)
    out["methodology_comparison"] = ev.methodology_comparison
    out["review_flags"] = "; ".join(ev.review_flags)
    out["repeat_interval_flag"] = ev.repeat_interval_flag
    out["normalized_league"] = ev.normalized_league
    out["normalized_season"] = ev.normalized_season
    out["parsed_days"] = "" if ev.parsed_days is None else ev.parsed_days
    out["parsed_games_missed"] = "" if ev.parsed_games_missed is None else ev.parsed_games_missed
    out["parsed_age"] = "" if ev.parsed_age is None else ev.parsed_age
    out["parsed_from_date"] = ev.parsed_from_date
    out["parsed_until_date"] = ev.parsed_until_date
    return out


def write_records(
    path: Path,
    evaluated: list[EvaluatedRecord],
    base_fieldnames: list[str],
    *,
    include_audit: bool,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    suffix = path.suffix.lower()
    rows = [_serialize_row(ev, include_audit) for ev in evaluated]

    if suffix == ".json":
        path.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return

    if suffix == ".jsonl":
        with path.open("w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return

    delim = "\t" if suffix == ".tsv" else ","
    cols = list(base_fieldnames)
    if include_audit:
        for col in AUDIT_COLUMNS:
            if col not in cols:
                cols.append(col)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=cols, delimiter=delim, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            flat = {
                k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v)
                for k, v in row.items()
            }
            writer.writerow(flat)


def format_summary(summary: dict[str, Any], kept_path: Path, excluded_path: Path) -> str:
    lines = [
        f"Total records:    {summary['total_records']:,}",
        f"Kept records:     {summary['kept_records']:,} ({summary['kept_pct']:.2f}%)",
        f"Excluded records: {summary['excluded_records']:,} ({summary['excluded_pct']:.2f}%)",
        f"Kept output:      {kept_path}",
        f"Excluded output:  {excluded_path}",
    ]
    if summary["excluded_by_category"]:
        lines.append("\nExcluded by category:")
        for cat, count in summary["excluded_by_category"].items():
            lines.append(f"  - {cat}: {count:,}")
    if summary["kept_by_league"]:
        lines.append("\nKept by league:")
        for lg, count in summary["kept_by_league"].items():
            lines.append(f"  - {lg}: {count:,}")
    if summary["kept_by_season"]:
        lines.append("\nKept by season:")
        for s, count in summary["kept_by_season"].items():
            lines.append(f"  - {s}: {count:,}")
    if summary["methodology_comparison_retained"]:
        lines.append(
            f"\nMethodology-comparison exceptions retained: {summary['methodology_comparison_retained']:,}"
        )
    if summary["review_flagged_kept"]:
        lines.append(f"Review-flagged kept records: {summary['review_flagged_kept']:,}")
    if summary["repeat_interval_groups"]:
        lines.append(
            f"Repeat player/injury/date intervals: {summary['repeat_interval_groups']:,} groups "
            f"({summary['repeat_interval_extra_rows']:,} extra rows)"
        )
    if summary["days_stats"]["count"]:
        ds = summary["days_stats"]
        lines.append(
            f"Days missed (kept): total={ds['total']:,.0f}, median={ds['median']}, max={ds['max']:,.0f}"
        )
    if summary["games_missed_stats"]["count"]:
        gs = summary["games_missed_stats"]
        lines.append(
            f"Games missed (kept): total={gs['total']:,}, median={gs['median']}, max={gs['max']:,}"
        )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Filter and sort Kaggle European Football Injuries (2020-2025) records."
    )
    p.add_argument("input", type=Path, help="Input CSV, TSV, JSON, or JSONL file.")
    p.add_argument("--output-kept", type=Path, help="Path for kept records output.")
    p.add_argument("--output-excluded", type=Path, help="Path for excluded audit records output.")
    p.add_argument("--report", type=Path, help="Optional JSON summary report path.")
    p.add_argument(
        "--sort-by",
        choices=(
            "default",
            "season",
            "league",
            "club",
            "position",
            "injury",
            "player",
            "days",
            "games_missed",
            "age",
            "date",
        ),
        default="default",
        help="Sort order for kept records (default: league, season, days desc, games missed desc).",
    )
    direction = p.add_mutually_exclusive_group()
    direction.add_argument("--asc", action="store_true", help="Sort single-key ascending.")
    direction.add_argument("--desc", action="store_true", help="Sort single-key descending.")
    p.add_argument(
        "--date-order",
        choices=("mdy", "dmy"),
        default="mdy",
        help="Ambiguous numeric date order for XX/YY/YYYY dates (ISO YYYY-MM-DD always auto-parses).",
    )
    p.add_argument(
        "--all-leagues",
        action="store_true",
        help="Keep leagues outside the Top 5 European leagues (unrelated sports still excluded).",
    )
    p.add_argument(
        "--all-seasons",
        action="store_true",
        help="Keep seasons outside 20/21-24/25.",
    )
    p.add_argument(
        "--exclude-unknown",
        action="store_true",
        help="Also exclude generic 'Unknown injury' labels.",
    )
    p.add_argument(
        "--exclude-muscle-fatigue",
        action="store_true",
        help="Also exclude 'Muscle fatigue' / 'Muscular fatigue' labels.",
    )
    p.add_argument(
        "--dedupe-intervals",
        action="store_true",
        help="Collapse repeated (player, injury, from_date, until_date) rows into excluded output.",
    )
    p.add_argument(
        "--original-columns-only",
        action="store_true",
        help="Omit added filter/audit columns from the kept output file.",
    )
    p.add_argument("--quiet", action="store_true", help="Suppress summary output on stdout.")
    return p


def _default_output_path(input_path: Path, suffix_label: str) -> Path:
    ext = input_path.suffix if input_path.suffix.lower() in {".csv", ".tsv", ".json", ".jsonl"} else ".csv"
    return input_path.with_name(f"{input_path.stem}_{suffix_label}{ext}")


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    input_path: Path = args.input
    if not input_path.is_file():
        print(f"error: input file not found: {input_path}", file=sys.stderr)
        return 2

    try:
        records, fieldnames = load_records(input_path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: failed to load {input_path}: {exc}", file=sys.stderr)
        return 2

    options = FilterOptions(
        date_order=args.date_order,
        all_leagues=args.all_leagues,
        all_seasons=args.all_seasons,
        exclude_unknown=args.exclude_unknown,
        exclude_muscle_fatigue=args.exclude_muscle_fatigue,
        dedupe_intervals=args.dedupe_intervals,
    )
    descending = True if args.desc else (False if args.asc else None)
    kept, excluded, summary = filter_and_sort(
        records,
        fieldnames,
        options,
        sort_by=args.sort_by,
        descending=descending,
    )

    kept_path = args.output_kept or _default_output_path(input_path, "kept")
    excluded_path = args.output_excluded or _default_output_path(input_path, "excluded")

    write_records(kept_path, kept, fieldnames, include_audit=not args.original_columns_only)
    write_records(excluded_path, excluded, fieldnames, include_audit=True)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if not args.quiet:
        print(format_summary(summary, kept_path, excluded_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
