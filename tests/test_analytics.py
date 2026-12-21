"""MAIN PROJECT TEST SUITE: standings and matchday analytics checks."""
from __future__ import annotations

import pandas as pd

from src.analytics.standings import calculate_standings, matches_as_of_matchday


def test_standings_use_final_results_and_count_zero_zero_draws():
    matches = pd.DataFrame([
        {"match_id": 1, "home_team_id": 1, "away_team_id": 2,
         "home_goals_ft": 0, "away_goals_ft": 0, "is_finished": True},
        {"match_id": 2, "home_team_id": 1, "away_team_id": 3,
         "home_goals_ft": 2, "away_goals_ft": 1, "is_finished": True},
        {"match_id": 3, "home_team_id": 2, "away_team_id": 3,
         "home_goals_ft": None, "away_goals_ft": None, "is_finished": False},
    ])
    table = calculate_standings(matches).set_index("team_id")
    assert table.loc[1, "points"] == 4
    assert table.loc[2, "points"] == 1
    assert table.loc[3, "points"] == 0
    assert table["played"].sum() == 4


def test_matchday_snapshot_excludes_unfinished_and_future_round_results():
    matches = pd.DataFrame({
        "match_id": [1, 2, 3],
        "matchday": [1, 2, 2],
        "kickoff_utc": pd.to_datetime([
            "2024-08-01T15:00:00Z", "2024-08-08T15:00:00Z", "2024-08-09T15:00:00Z"
        ], utc=True),
        "home_team_id": [1, 2, 3],
        "away_team_id": [2, 3, 1],
        "home_goals_ft": [1, None, None],
        "away_goals_ft": [0, None, None],
        "is_finished": [True, False, False],
    })
    result = matches_as_of_matchday(matches, 1)
    assert result["match_id"].tolist() == [1]
