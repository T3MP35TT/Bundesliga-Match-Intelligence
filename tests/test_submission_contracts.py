"""Permanent tests for the assignment's essential parsing, quality and modelling contracts."""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from src.models.elo import EloConfig, build_ratings_and_predictions
from src.quality.checks import has_error_failures, quality_rules
from src.transform.parser import _parse_datetime, parse_match, parse_official_table, parse_season
from src.transform.schemas import validate_parsed_data

ROOT = Path(__file__).resolve().parents[1]


def test_parser_uses_result_type_and_preserves_zero_and_missing_attendance(sample_match_json):
    match, _, _, _ = parse_match(sample_match_json, "bl1", 2024)
    assert (match["home_goals_ht"], match["away_goals_ht"]) == (0, 0)
    assert (match["home_goals_ft"], match["away_goals_ft"]) == (2, 0)

    sample_match_json["numberOfViewers"] = 0
    assert parse_match(sample_match_json, "bl1", 2024)[0]["attendance"] == 0
    sample_match_json["numberOfViewers"] = None
    assert parse_match(sample_match_json, "bl1", 2024)[0]["attendance"] is None


def test_official_table_parser_flags_all_zero_placeholder_without_rewriting_source_values():
    rows = [
        {"teamInfoId": 80, "points": 0, "matches": 0, "won": 0, "draw": 0,
         "lost": 0, "goals": 0, "opponentGoals": 0, "goalDiff": 0},
        {"teamInfoId": 23, "points": 0, "matches": 0, "won": 0, "draw": 0,
         "lost": 0, "goals": 0, "opponentGoals": 0, "goalDiff": 0},
    ]
    parsed = parse_official_table(rows, "bl2", 2010)
    assert len(parsed) == 2
    assert all(row["official_data_status"] == "SOURCE_UNUSABLE_ALL_ZERO" for row in parsed)
    assert all(row["official_points"] == 0 for row in parsed)


def test_local_kickoff_conversion_respects_berlin_daylight_saving(sample_match_json):
    sample_match_json["matchDateTimeUTC"] = None
    sample_match_json["matchDateTime"] = "2024-08-16T20:30:00"
    sample_match_json["timeZoneID"] = "W. Europe Standard Time"
    match, _, _, _ = parse_match(sample_match_json, "bl1", 2024)
    assert match["kickoff_utc"].isoformat() == "2024-08-16T18:30:00+00:00"
    assert _parse_datetime("2024-08-16T20:30:00") is None


def test_transformed_match_schema_accepts_timezone_aware_utc(sample_match_json):
    parsed = parse_season([sample_match_json], "bl1", 2024)
    validate_parsed_data(parsed)
    assert str(parsed["matches"][0]["kickoff_utc"].tzinfo) == "UTC"


def test_elo_predictions_do_not_use_results_from_a_simultaneous_fixture():
    def fixture(first_home_score: int, first_away_score: int) -> pd.DataFrame:
        return pd.DataFrame([
            {"match_id": 1, "league_shortcut": "bl1", "season_start_year": 2018,
             "kickoff_utc": "2018-01-01T15:30:00Z", "home_team_id": 1, "away_team_id": 2,
             "home_goals_ft": first_home_score, "away_goals_ft": first_away_score, "is_finished": True},
            {"match_id": 2, "league_shortcut": "bl1", "season_start_year": 2018,
             "kickoff_utc": "2018-01-01T15:30:00Z", "home_team_id": 1, "away_team_id": 3,
             "home_goals_ft": 0, "away_goals_ft": 0, "is_finished": True},
            {"match_id": 3, "league_shortcut": "bl1", "season_start_year": 2018,
             "kickoff_utc": "2018-01-02T15:30:00Z", "home_team_id": 1, "away_team_id": 2,
             "home_goals_ft": 1, "away_goals_ft": 0, "is_finished": True},
        ])

    params = {"scale": 400.0, "draw_intercept": -0.25}
    _, pred_a = build_ratings_and_predictions(fixture(5, 0), EloConfig(24, 60), params, (0.45, 0.25, 0.30))
    _, pred_b = build_ratings_and_predictions(fixture(0, 5), EloConfig(24, 60), params, (0.45, 0.25, 0.30))
    same_kickoff_a = pred_a.loc[pred_a.match_id == 2, "rating_diff"].iloc[0]
    same_kickoff_b = pred_b.loc[pred_b.match_id == 2, "rating_diff"].iloc[0]
    later_a = pred_a.loc[pred_a.match_id == 3, "rating_diff"].iloc[0]
    later_b = pred_b.loc[pred_b.match_id == 3, "rating_diff"].iloc[0]
    assert same_kickoff_a == same_kickoff_b
    assert later_a != later_b


def test_quality_framework_exceeds_twelve_rules_and_gates_only_error_failures():
    rules = quality_rules()
    names = {rule[0] for rule in rules}
    assert len(rules) >= 12
    assert {"complete_season_306_matches", "match_goal_count_reconciliation"} <= names
    assert "elo_rating_not_null_and_in_range" in names
    assert "simulation_title_probabilities_sum_to_one" in names
    assert not has_error_failures([{"severity": "WARN", "passed": False}])
    assert has_error_failures([{"severity": "ERROR", "passed": False}])


def test_streamlit_uses_cached_sql_helpers_without_direct_http_calls():
    dashboard_roots = [ROOT / "app.py", ROOT / "analysis_pages", ROOT / "app_pages", ROOT / "sections"]
    python_files = []
    for item in dashboard_roots:
        if item.is_file():
            python_files.append(item)
        elif item.is_dir():
            python_files.extend(item.rglob("*.py"))

    network_call = re.compile(r"\brequests\.(get|post|put|delete)\s*\(|\bhttpx\.(get|post|put|delete)\s*\(|\burlopen\s*\(")
    for path in python_files:
        source = path.read_text(encoding="utf-8")
        assert not network_call.search(source), f"Direct HTTP call found in Streamlit code: {path.relative_to(ROOT)}"

    common = (ROOT / "app_pages" / "common.py").read_text(encoding="utf-8")
    assert "@st.cache_data" in common
