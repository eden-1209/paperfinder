"""Tests for filter_football_injuries.py."""
from __future__ import annotations

import pandas as pd
import pytest

import filter_football_injuries as mod


def _make_df(rows: list[dict]) -> pd.DataFrame:
    defaults = {
        "Season": "23/24",
        "Injury": "Hamstring injury",
        "Days": "14 days",
        "Games missed": 2,
        "injury_from_parsed": "10/1/2023",
        "injury_until_parsed": "10/15/2023",
        "player_name": "Player A",
        "player_age": 25,
        "player_position": "Centre-Back",
        "club": "Arsenal",
        "league": "Premier League",
    }
    return pd.DataFrame([{**defaults, **r} for r in rows])


def test_map_columns_accepts_kaggle_v2_and_variant_headers():
    df = _make_df([{}])
    cols = mod.map_columns(df)
    assert cols["season"] == "Season"
    assert cols["injury"] == "Injury"
    assert cols["days"] == "Days"
    assert cols["games_missed"] == "Games missed"
    assert cols["age"] == "player_age"
    assert cols["position"] == "player_position"
    assert cols["club"] == "club"
    assert cols["league"] == "league"
    assert cols["player"] == "player_name"
    assert cols["start_date"] == "injury_from_parsed"
    assert cols["end_date"] == "injury_until_parsed"

    with pytest.raises(ValueError, match="Injury"):
        mod.map_columns(pd.DataFrame([{"Season": "23/24"}]))


@pytest.mark.parametrize(
    "label",
    [
        "Hamstring injury",
        "Achilles tendon rupture",
        "Pubalgia",
        "Knock",
        "Cruciate ligament tear",
        "fatigue fracture",
        "Knee surgery",
        "Ankle surgery",
        "Injury to abdominal muscles",
        "Abdominal muscle strain",
        "Muscle fatigue during match",
        "Inguinal hernia sustained in training",
        "Pneumothorax from collision",
        "Lung contusion in game",
        "Sports hernia",
    ],
)
def test_keeps_valid_athletic_injuries(label: str):
    df = _make_df([{"Injury": label}])
    cols = mod.map_columns(df)
    kept, excluded = mod.clean_and_sort(
        df, cols, ["season", "league", "days", "games_missed"], [True, True, False, False]
    )
    assert len(kept) == 1
    assert excluded.empty


@pytest.mark.parametrize(
    ("row", "expected_reason"),
    [
        ({"Injury": "Corona virus"}, "non_injury_absence"),
        ({"Injury": "Ill"}, "non_injury_absence"),
        ({"Injury": "Quarantine"}, "non_injury_absence"),
        ({"Injury": "Fitness"}, "non_injury_absence"),
        ({"Injury": "Rest"}, "non_injury_absence"),
        ({"Injury": "Red card suspension"}, "non_injury_absence"),
        ({"Injury": "Mononucleation"}, "non_injury_absence"),
        ({"Injury": "Unknown injury"}, "non_injury_absence"),
        ({"Injury": float("nan")}, "missing_injury_label"),
        ({"Injury": "-"}, "missing_injury_label"),
        ({"Injury": "heart problems"}, "unrelated_clinical_disease"),
        ({"Injury": "Appendectomy"}, "unrelated_clinical_disease"),
        ({"Injury": "Testicular cancer"}, "unrelated_clinical_disease"),
        ({"Injury": "depression"}, "unrelated_clinical_disease"),
        ({"Injury": "traffic accident"}, "unrelated_clinical_disease"),
        ({"Injury": "Blood poisoning"}, "unrelated_clinical_disease"),
        ({"Injury": "Cerebral hemorrhage"}, "unrelated_clinical_disease"),
        ({"Injury": "Balance disorder"}, "unrelated_clinical_disease"),
        ({"Injury": "Circulation problems"}, "unrelated_clinical_disease"),
        ({"Injury": "Intestinal surgery"}, "unrelated_clinical_disease"),
        ({"Injury": "Muscle fatigue"}, "ambiguous_without_active_play_cause"),
        ({"Injury": "surgery"}, "ambiguous_without_active_play_cause"),
        ({"Injury": "Inguinal hernia"}, "ambiguous_without_active_play_cause"),
        ({"Injury": "Abdominal problems"}, "ambiguous_without_active_play_cause"),
        ({"Injury": "Pneumothorax"}, "ambiguous_without_active_play_cause"),
        ({"Injury": "Lung contusion"}, "ambiguous_without_active_play_cause"),
        ({"league": "NFL", "club": "Chiefs"}, "unrelated_sport_or_nfl"),
        ({"league": "MLS", "club": "Inter Miami"}, "outside_big_five_european_leagues"),
    ],
)
def test_excludes_per_spec_rules(row: dict, expected_reason: str):
    df = _make_df([row])
    cols = mod.map_columns(df)
    kept, excluded = mod.clean_and_sort(
        df, cols, ["season", "league", "days", "games_missed"], [True, True, False, False]
    )
    assert kept.empty
    assert excluded["exclusion_reason"].tolist() == [expected_reason]


def test_cross_club_repeat_entries_collapsed_by_default():
    df = _make_df(
        [
            {
                "player_name": "Aaron Ramsdale",
                "Injury": "Finger injury",
                "injury_from_parsed": "11/11/2024",
                "injury_until_parsed": "12/20/2024",
                "Days": "40 days",
                "Games missed": 6,
                "club": "Southampton",
                "Season": "24/25",
            },
            {
                "player_name": "Aaron Ramsdale",
                "Injury": "Finger injury",
                "injury_from_parsed": "11/11/2024",
                "injury_until_parsed": "12/20/2024",
                "Days": "40 days",
                "Games missed": 6,
                "club": "Arsenal",
                "Season": "24/25",
            },
        ]
    )
    cols = mod.map_columns(df)
    kept, excluded = mod.clean_and_sort(
        df, cols, ["season", "league", "days", "games_missed"], [True, True, False, False]
    )
    assert len(kept) == 1
    assert kept.iloc[0]["club"] == "Arsenal"
    assert excluded["exclusion_reason"].tolist() == ["duplicate_cross_club_entry"]
    assert excluded.iloc[0]["club"] == "Southampton"

    kept_all, excl_all = mod.clean_and_sort(
        df,
        cols,
        ["season", "league", "days", "games_missed"],
        [True, True, False, False],
        dedupe_transfer_entries=False,
    )
    assert len(kept_all) == 2
    assert excl_all.empty


def test_methodology_comparison_exception_retains_cross_sport_row():
    df = _make_df(
        [
            {
                "league": "NFL",
                "club": "Cross-sport comparison benchmark",
                "Injury": "Cruciate ligament tear",
            },
            {
                "league": "NFL",
                "club": "Cross-sport comparison benchmark",
                "Injury": "COVID-19",
            },
        ]
    )
    cols = mod.map_columns(df)
    kept, excluded = mod.clean_and_sort(
        df, cols, ["season", "league", "days", "games_missed"], [True, True, False, False]
    )
    assert len(kept) == 1
    assert kept.iloc[0]["Injury"] == "Cruciate ligament tear"
    assert excluded["exclusion_reason"].tolist() == ["non_injury_absence"]


def test_days_string_coercion_mixed_dates_and_sort_order():
    df = _make_df(
        [
            {"Season": "24/25", "league": "Serie A", "Days": "8 days", "Games missed": 1, "injury_from_parsed": "2024-09-01"},
            {"Season": "20/21", "league": "Premier League", "Days": "1,013 days", "Games missed": 90, "injury_from_parsed": "10/1/2020"},
            {"Season": "20/21", "league": "Premier League", "Days": "10 days", "Games missed": 1, "injury_from_parsed": "11/1/2020"},
            {"Season": "20/21", "league": "Premier League", "Days": "10 days", "Games missed": 3, "injury_from_parsed": "12/1/2020"},
            {"Season": "20/21", "league": "Bundesliga", "Days": "5 days", "Games missed": 1, "injury_from_parsed": "1/5/2021"},
        ]
    )
    cols = mod.map_columns(df)
    kept, excluded = mod.clean_and_sort(
        df, cols, ["season", "league", "days", "games_missed"], [True, True, False, False]
    )
    assert excluded.empty
    assert kept["Days"].tolist() == [5, 1013, 10, 10, 8]
    assert kept["Games missed"].tolist() == [1, 90, 3, 1, 1]
    assert kept["injury_from_parsed"].isna().sum() == 0


def test_print_audit_report_handles_empty_df(capsys):
    df = _make_df([{"Injury": "Ill"}])
    cols = mod.map_columns(df)
    empty = df.iloc[0:0].copy()
    mod.print_audit_report(0, empty, empty.assign(exclusion_reason=[]), cols)
    assert "Total input rows : 0" in capsys.readouterr().out
