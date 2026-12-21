from __future__ import annotations

import pandas as pd

from app_pages.player_event_log import build_player_match_log


def _goal_rows() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "kickoff_utc": ["2026-08-22T16:30:00Z", "2026-08-29T13:30:00Z"],
            "matchday": [1, 2],
            "home_team": ["FC Bayern München", "RB Leipzig"],
            "away_team": ["RB Leipzig", "FC Bayern München"],
            "home_team_id": [1, 2],
            "away_team_id": [2, 1],
            "home_goals_ft": [3, 1],
            "away_goals_ft": [0, 2],
            "minute": [12, 90],
            "is_penalty": [False, True],
            "scoring_team_id": [1, 1],
        }
    )


def test_lowercase_sql_matchday_column_renders_as_md():
    result = build_player_match_log(_goal_rows(), selected_team=1)
    assert result["MD"].tolist() == ["1", "2"]
    assert result.loc[0, "Venue"] == "Home"
    assert result.loc[0, "Opponent"] == "RB Leipzig"


def test_uppercase_matchday_column_is_supported():
    rows = _goal_rows().rename(columns={"matchday": "Matchday"})
    result = build_player_match_log(rows, selected_team=1)
    assert result["MD"].tolist() == ["1", "2"]


def test_missing_matchday_metadata_displays_dash_instead_of_crashing():
    rows = _goal_rows().drop(columns=["matchday"])
    result = build_player_match_log(rows, selected_team=1)
    assert result["MD"].tolist() == ["—", "—"]
    assert result["Score"].tolist() == ["3–0", "1–2"]


def test_penalty_and_minute_labels_are_formatted():
    result = build_player_match_log(_goal_rows(), selected_team=1)
    assert result["Minute"].tolist() == ["12'", "90'"]
    assert result["Penalty"].tolist() == ["—", "Yes"]


def test_selected_away_team_gets_home_opponent_and_away_venue():
    result = build_player_match_log(_goal_rows(), selected_team=2)
    assert result.loc[0, "Venue"] == "Away"
    assert result.loc[0, "Opponent"] == "FC Bayern München"


def test_empty_event_log_returns_stable_columns():
    result = build_player_match_log(pd.DataFrame(), selected_team=1)
    assert result.empty
    assert result.columns.tolist() == ["Date", "MD", "Venue", "Opponent", "Score", "Minute", "Penalty"]


def test_matchday_alias_is_not_required_by_page_implementation():
    from pathlib import Path

    page = (Path(__file__).resolve().parents[2] / "analysis_pages" / "11_Player_Statistics.py").read_text(encoding="utf-8")
    assert "build_player_match_log(goals, selected_team)" in page
    assert 'log[["Date", "Matchday"' not in page
