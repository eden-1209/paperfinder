"""Tests for scripts/filter_kaggle_injuries.py."""
from __future__ import annotations

import csv
import importlib.util
import json
import sys
from pathlib import Path

import pytest

SCRIPT_PATH = Path(__file__).resolve().parent.parent / "scripts" / "filter_kaggle_injuries.py"
SPEC = importlib.util.spec_from_file_location("filter_kaggle_injuries", SCRIPT_PATH)
assert SPEC and SPEC.loader
MOD = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MOD
SPEC.loader.exec_module(MOD)

KAGGLE_HEADERS = [
    "Season",
    "Injury",
    "Days",
    "Games missed",
    "injury_from_parsed",
    "injury_until_parsed",
    "Name",
    "Age",
    "Position",
    "Club",
    "League",
]


def _row(
    injury: str,
    *,
    season: str = "23/24",
    days: str = "14",
    games: str = "2",
    from_date: str = "2023-10-01",
    until_date: str = "2023-10-15",
    name: str = "Player A",
    age: str = "25",
    position: str = "Centre-Back",
    club: str = "Arsenal",
    league: str = "Premier League",
) -> dict[str, str]:
    return {
        "Season": season,
        "Injury": injury,
        "Days": days,
        "Games missed": games,
        "injury_from_parsed": from_date,
        "injury_until_parsed": until_date,
        "Name": name,
        "Age": age,
        "Position": position,
        "Club": club,
        "League": league,
    }


@pytest.mark.parametrize(
    "label",
    [
        "Hamstring injury",
        "Cruciate ligament tear",
        "Knee injury",
        "Muscle injury",
        "muscular problems",
        "Ankle sprain",
        "Calf injury",
        "Adductor injury",
        "Groin injury",
        "Achilles tendon rupture",
        "Concussion",
        "Metatarsal fracture",
        "Pubic bone inflammation",
        "Sports hernia",
        "Knee surgery",
        "Meniscus tear",
        "ACL tear",
        "Overstretching",
        "Dead leg",
        "Fluid retention in knee",
        "Concussion with headache",
    ],
)
def test_keeps_real_football_injuries_and_avoids_substring_false_positives(label: str):
    kept, excluded, _ = MOD.filter_and_sort([_row(label)], KAGGLE_HEADERS)
    assert len(kept) == 1, f"Expected '{label}' to be kept, excluded as {excluded}"
    assert excluded == []


def test_club_names_containing_excluded_substrings_are_not_dropped():
    rows = [
        _row("Hamstring injury", club="Sevilla FC", league="La Liga"),
        _row("Knee injury", club="LOSC Lille", league="Ligue 1"),
        _row("Ankle sprain", club="Aston Villa", league="Premier League"),
        _row("Calf injury", club="CA Banfield", league="Premier League"),
    ]
    kept, excluded, _ = MOD.filter_and_sort(rows, KAGGLE_HEADERS)
    assert len(kept) == 4
    assert excluded == []


@pytest.mark.parametrize(
    ("label", "expected_category"),
    [
        ("Corona virus", "non_injury_covid_quarantine"),
        ("COVID-19", "non_injury_covid_quarantine"),
        ("Coronavirus", "non_injury_covid_quarantine"),
        ("Post-COVID", "non_injury_covid_quarantine"),
        ("Quarantine", "non_injury_covid_quarantine"),
        ("Self-isolation", "non_injury_covid_quarantine"),
        ("Close contact", "non_injury_covid_quarantine"),
        ("Ill", "non_injury_illness"),
        ("Illness", "non_injury_illness"),
        ("Flu", "non_injury_illness"),
        ("Influenza", "non_injury_illness"),
        ("Fever", "non_injury_illness"),
        ("Cold", "non_injury_illness"),
        ("Gastroenteritis", "non_injury_illness"),
        ("Food poisoning", "non_injury_illness"),
        ("Tonsillitis", "non_injury_illness"),
        ("Bronchitis", "non_injury_illness"),
        ("Pneumonia", "non_injury_illness"),
        ("Viral infection", "non_injury_illness"),
        ("Migraine", "non_injury_illness"),
        ("Toothache", "non_injury_illness"),
        ("Health problems", "non_injury_illness"),
        ("Stomach bug", "non_injury_illness"),
        ("Mononucleosis", "non_injury_illness"),
        ("Suspension", "non_injury_suspension"),
        ("Red card suspension", "non_injury_suspension"),
        ("Yellow card suspension", "non_injury_suspension"),
        ("Indirect card suspension", "non_injury_suspension"),
        ("Doping ban", "non_injury_suspension"),
        ("Disciplinary", "non_injury_suspension"),
        ("Rest", "non_injury_fitness_rest"),
        ("Squad rotation", "non_injury_fitness_rest"),
        ("Load management", "non_injury_fitness_rest"),
        ("Fitness", "non_injury_fitness_rest"),
        ("Lack of fitness", "non_injury_fitness_rest"),
        ("Match fitness", "non_injury_fitness_rest"),
        ("Training deficit", "non_injury_fitness_rest"),
        ("Tiredness", "non_injury_fitness_rest"),
        ("Fatigue", "non_injury_fitness_rest"),
        ("International duty", "non_injury_admin_personal"),
        ("Personal reasons", "non_injury_admin_personal"),
        ("Family reasons", "non_injury_admin_personal"),
        ("Paternity leave", "non_injury_admin_personal"),
        ("Not eligible", "non_injury_admin_personal"),
        ("Coach's decision", "non_injury_admin_personal"),
        ("Absence", "non_injury_admin_personal"),
        ("Unknown", "non_injury_admin_personal"),
        ("Heart problems", "clinical_disease_non_athletic"),
        ("Myocarditis", "clinical_disease_non_athletic"),
        ("Cardiac arrhythmia", "clinical_disease_non_athletic"),
        ("Testicular cancer", "clinical_disease_non_athletic"),
        ("Appendicitis", "clinical_disease_non_athletic"),
        ("Deep vein thrombosis", "clinical_disease_non_athletic"),
        ("Diabetes", "clinical_disease_non_athletic"),
        ("Depression", "clinical_disease_non_athletic"),
        ("Burnout", "clinical_disease_non_athletic"),
        ("Pneumothorax", "clinical_disease_non_athletic"),
        ("Hiatal hernia", "clinical_disease_non_athletic"),
        ("Car accident", "clinical_disease_non_athletic"),
        ("-", "missing_injury_label"),
        ("N/A", "missing_injury_label"),
    ],
)
def test_excludes_non_injury_and_clinical_labels(label: str, expected_category: str):
    kept, excluded, _ = MOD.filter_and_sort([_row(label)], KAGGLE_HEADERS)
    assert kept == []
    assert len(excluded) == 1
    assert excluded[0].category == expected_category


def test_league_and_season_scope_and_unrelated_sports():
    rows = [
        _row("Hamstring injury", league="NFL", club="Chiefs"),
        _row("Knee injury", league="NBA", club="Lakers"),
        _row("Ankle sprain", league="MLS", club="Inter Miami"),
        _row("Calf injury", league="Premier League", season="19/20"),
        _row("Groin injury", league="Serie A TIM", season="2021-2022"),
    ]
    kept, excluded, _ = MOD.filter_and_sort(rows, KAGGLE_HEADERS)
    assert len(kept) == 1
    assert kept[0].normalized_league == "Serie A"
    assert kept[0].normalized_season == "21/22"
    cats = [e.category for e in excluded]
    assert cats == [
        "unrelated_sport",
        "unrelated_sport",
        "out_of_scope_league",
        "out_of_scope_season",
    ]

    kept_all, excluded_all, _ = MOD.filter_and_sort(
        rows,
        KAGGLE_HEADERS,
        MOD.FilterOptions(all_leagues=True, all_seasons=True),
    )
    # NFL and NBA remain excluded even with --all-leagues.
    assert len(kept_all) == 3
    assert [e.category for e in excluded_all] == ["unrelated_sport", "unrelated_sport"]


def test_review_flags_and_strict_optional_exclusions():
    rows = [
        _row("Unknown injury", name="P1"),
        _row("Muscle fatigue", name="P2"),
        _row("Inguinal hernia", name="P3"),
    ]
    kept, excluded, summary = MOD.filter_and_sort(rows, KAGGLE_HEADERS)
    assert len(kept) == 3
    assert excluded == []
    assert summary["review_flagged_kept"] == 3
    flags = {k.player_value: k.review_flags for k in kept}
    assert flags["P1"] == ["unknown_injury_label"]
    assert flags["P2"] == ["muscle_fatigue"]
    assert flags["P3"] == ["inguinal_hernia"]

    kept_strict, excluded_strict, _ = MOD.filter_and_sort(
        rows,
        KAGGLE_HEADERS,
        MOD.FilterOptions(exclude_unknown=True, exclude_muscle_fatigue=True),
    )
    assert [k.player_value for k in kept_strict] == ["P3"]
    assert {e.category for e in excluded_strict} == {
        "unknown_injury_label",
        "non_injury_fitness_rest",
    }


def test_numeric_and_date_parsing_variants():
    assert MOD.parse_number("8 days") == 8
    assert MOD.parse_number("1,013") == 1013
    assert MOD.parse_number("242.0") == 242
    assert MOD.parse_number("-") is None
    assert MOD.parse_number("-5") is None
    assert MOD.parse_age("24.0") == 24
    assert MOD.parse_age("99") is None
    assert MOD.parse_date("2024-03-09") == "2024-03-09"
    assert MOD.parse_date("03-09-2024", "mdy") == "2024-03-09"
    assert MOD.parse_date("03-09-2024", "dmy") == "2024-09-03"
    assert MOD.parse_date("25-09-2024", "mdy") == "2024-09-25"
    assert MOD.normalize_season("2020-2021") == "20/21"
    assert MOD.normalize_league("Ligue 1 Uber Eats") == "Ligue 1"


def test_metadata_records_and_methodology_comparison_exception():
    records = [
        {
            "title": "European Football Injuries (2020-2025)",
            "description": (
                "15,603 records across Premier League, La Liga, Bundesliga, Serie A, Ligue 1. "
                "Injury: The specific diagnosis or reason for absence (e.g., Hamstring injury, "
                "Corona virus, Cruciate ligament tear)."
            ),
            "season": "2024",
        },
        {
            "title": "Hamstring injury trends in the Premier League (excluding illness and COVID-19)",
            "description": "Longitudinal analysis across five seasons.",
        },
        {
            "title": "COVID-19 quarantine effects on squad absence",
            "description": "Pandemic isolation windows during 2020.",
        },
        {
            "title": "ACL tears in NFL linebackers",
            "description": "American football lower-limb injury rates across ten seasons.",
        },
        {
            "title": "Comparing ACL injury surveillance methodology between NFL and Premier League football",
            "description": "Cross-sport benchmark of UEFA and NFL injury definition frameworks.",
        },
        {
            "title": "Stroke patients and geriatric rehabilitation outcomes",
            "description": "Hospitalized elderly cohort after cerebrovascular events.",
        },
        {
            "title": "Transfer window injuries in European football",
            "description": "Hamstring and ankle sprain incidence after club transfers.",
        },
        {
            "title": "NFL vs rugby injury burden (excluding European football)",
            "description": "Comparison of collision sports.",
        },
    ]
    fieldnames = ["title", "description", "season"]
    kept, excluded, summary = MOD.filter_and_sort(records, fieldnames)
    kept_titles = [r.raw["title"] for r in kept]
    assert "European Football Injuries (2020-2025)" in kept_titles
    assert "Hamstring injury trends in the Premier League (excluding illness and COVID-19)" in kept_titles
    assert "Comparing ACL injury surveillance methodology between NFL and Premier League football" in kept_titles
    assert "Transfer window injuries in European football" in kept_titles
    assert len(kept) == 4
    assert summary["methodology_comparison_retained"] == 1

    excl_map = {e.raw["title"]: e.category for e in excluded}
    assert excl_map["COVID-19 quarantine effects on squad absence"] == "non_injury_covid_quarantine"
    assert excl_map["ACL tears in NFL linebackers"] == "unrelated_sport"
    assert excl_map["Stroke patients and geriatric rehabilitation outcomes"] == "clinical_disease_non_athletic"
    assert excl_map["NFL vs rugby injury burden (excluding European football)"] == "unrelated_sport"


def test_sorting_and_repeat_interval_dedupe():
    rows = [
        _row("Hamstring injury", league="Ligue 1", season="21/22", days="10", name="Dup Player", from_date="2022-01-01", until_date="2022-01-11", club="Club A"),
        _row("Hamstring injury", league="Ligue 1", season="21/22", days="10", name="Dup Player", from_date="2022-01-01", until_date="2022-01-11", club="Club B"),
        _row("Knee injury", league="Premier League", season="20/21", days="100", games="12", name="P1"),
        _row("Calf injury", league="Premier League", season="20/21", days="?", games="1", name="P2"),
        _row("Ankle sprain", league="La Liga", season="22/23", days="30", games="4", name="P3"),
    ]
    kept, excluded, summary = MOD.filter_and_sort(rows, KAGGLE_HEADERS, sort_by="default")
    assert excluded == []
    assert summary["repeat_interval_groups"] == 1
    assert summary["repeat_interval_extra_rows"] == 1
    assert [k.player_value for k in kept] == ["P1", "P2", "P3", "Dup Player", "Dup Player"]

    kept_asc, _, _ = MOD.filter_and_sort(rows, KAGGLE_HEADERS, sort_by="days", descending=False)
    assert [k.parsed_days for k in kept_asc] == [10, 10, 30, 100, None]

    kept_dedup, excl_dedup, _ = MOD.filter_and_sort(
        rows,
        KAGGLE_HEADERS,
        MOD.FilterOptions(dedupe_intervals=True),
        sort_by="days",
        descending=True,
    )
    assert len(kept_dedup) == 4
    assert len(excl_dedup) == 1
    assert excl_dedup[0].category == "duplicate_interval"


def test_cli_csv_bom_and_report(tmp_path: Path, capsys):
    src = tmp_path / "full_dataset_thesis - 1.csv"
    with src.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=KAGGLE_HEADERS)
        writer.writeheader()
        writer.writerow(_row("Hamstring injury", days="21 days", games="3", name="Player One"))
        writer.writerow(_row("Corona virus", days="10", games="2", name="Player Two"))
        writer.writerow(_row("Ill", days="5", games="1", name="Player Three"))
        writer.writerow(_row("Cruciate ligament tear", days="220", games="30", name="Player Four", league="Bundesliga"))

    kept_out = tmp_path / "kept.csv"
    excl_out = tmp_path / "excl.csv"
    report_out = tmp_path / "report.json"

    rc = MOD.main(
        [
            str(src),
            "--output-kept",
            str(kept_out),
            "--output-excluded",
            str(excl_out),
            "--report",
            str(report_out),
            "--sort-by",
            "days",
            "--desc",
        ]
    )
    assert rc == 0
    stdout = capsys.readouterr().out
    assert "Total records:    4" in stdout
    assert "Kept records:     2" in stdout

    with kept_out.open("r", encoding="utf-8") as f:
        kept_rows = list(csv.DictReader(f))
    assert [r["Name"] for r in kept_rows] == ["Player Four", "Player One"]
    assert kept_rows[1]["parsed_days"] == "21"

    with excl_out.open("r", encoding="utf-8") as f:
        excl_rows = list(csv.DictReader(f))
    assert {r["filter_category"] for r in excl_rows} == {
        "non_injury_covid_quarantine",
        "non_injury_illness",
    }

    report = json.loads(report_out.read_text(encoding="utf-8"))
    assert report["kept_records"] == 2
    assert report["excluded_records"] == 2
    assert report["days_stats"]["total"] == 241


def test_cli_original_columns_only_and_jsonl_and_missing_file(tmp_path: Path):
    src = tmp_path / "records.jsonl"
    src.write_text(
        "\n".join(
            [
                json.dumps({"injury_type_raw": "Hamstring injury", "days_out": 15, "league": "EPL", "season": "2023/24"}),
                json.dumps({"injury_type_raw": "Rest", "days_out": 2, "league": "EPL", "season": "2023/24"}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    kept_out = tmp_path / "kept.jsonl"
    excl_out = tmp_path / "excl.jsonl"
    rc = MOD.main(
        [
            str(src),
            "--output-kept",
            str(kept_out),
            "--output-excluded",
            str(excl_out),
            "--original-columns-only",
            "--quiet",
        ]
    )
    assert rc == 0
    kept_lines = [json.loads(line) for line in kept_out.read_text(encoding="utf-8").splitlines() if line]
    assert len(kept_lines) == 1
    assert "filter_status" not in kept_lines[0]

    assert MOD.main([str(tmp_path / "does_not_exist.csv")]) == 2
