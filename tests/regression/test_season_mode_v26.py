from __future__ import annotations

from pathlib import Path
import sys

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app_pages.season_mode import (  # noqa: E402
    fair_decimal_odds,
    manager_scenario_scoreline,
    visible_snapshot_days,
)
from src.models.simulation import simulate_season  # noqa: E402


def test_active_season_hides_future_duplicate_snapshots():
    assert visible_snapshot_days(
        range(35), season_complete=False, latest_completed_matchday=14
    ) == list(range(15))


def test_completed_season_keeps_all_historical_snapshots():
    assert visible_snapshot_days(
        range(35), season_complete=True, latest_completed_matchday=34
    ) == list(range(35))


def test_odds_are_reciprocal_probability_and_zero_is_undefined():
    assert fair_decimal_odds(0.5) == 2.0
    assert fair_decimal_odds(0.25) == 4.0
    assert fair_decimal_odds(0.0) is None


def test_manager_scenario_scoreline_is_club_perspective():
    assert manager_scenario_scoreline(True, "Win") == (2, 0)
    assert manager_scenario_scoreline(False, "Win") == (0, 2)
    assert manager_scenario_scoreline(True, "Draw") == (1, 1)
    assert manager_scenario_scoreline(False, "Loss") == (2, 0)
    with pytest.raises(ValueError):
        manager_scenario_scoreline(True, "maybe")


def test_forced_match_result_changes_simulation_without_mutating_source():
    matches = pd.DataFrame([{
        "match_id": 101,
        "league_shortcut": "bl1",
        "season_start_year": 2026,
        "matchday": 1,
        "kickoff_utc": pd.Timestamp("2026-08-15T13:30:00Z"),
        "home_team_id": 1,
        "away_team_id": 2,
        "is_finished": False,
        "home_goals_ft": None,
        "away_goals_ft": None,
    }])
    original = matches.copy(deep=True)
    result = simulate_season(
        matches=matches,
        ratings={1: 1500.0, 2: 1500.0},
        league_shortcut="bl1",
        season_start_year=2026,
        as_of_matchday=0,
        n_sims=250,
        seed=7,
        forced_results={101: (3, 0)},
    )
    points = dict(zip(result.team_id.astype(int), result.expected_points.astype(float)))
    assert points[1] == 3.0
    assert points[2] == 0.0
    pd.testing.assert_frame_equal(matches, original)


def test_forced_result_must_reference_a_remaining_fixture():
    matches = pd.DataFrame([{
        "match_id": 101,
        "league_shortcut": "bl1",
        "season_start_year": 2026,
        "matchday": 1,
        "kickoff_utc": pd.Timestamp("2026-08-15T13:30:00Z"),
        "home_team_id": 1,
        "away_team_id": 2,
        "is_finished": False,
        "home_goals_ft": None,
        "away_goals_ft": None,
    }])
    with pytest.raises(ValueError, match="not among the remaining fixtures"):
        simulate_season(
            matches, {1: 1500.0, 2: 1500.0}, "bl1", 2026, 0,
            n_sims=20, forced_results={999: (1, 0)},
        )


def test_season_page_has_live_matchday_cap_scouting_and_manager_mode():
    source = (ROOT / "analysis_pages" / "5_Title_Race.py").read_text(encoding="utf-8")
    assert "visible_snapshot_days(" in source
    assert "latest_completed_matchday" in source
    assert "Next matchday · scouting board" in source
    assert "Manager mode · change the next result" in source
    assert "Simulate this season scenario" in source
    assert "fair odds" in source.lower()
