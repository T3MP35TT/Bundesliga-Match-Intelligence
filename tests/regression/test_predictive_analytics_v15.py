from pathlib import Path
import ast

import numpy as np
import pandas as pd
import pytest

from app_pages.predictive_views import cumulative_team_series, poisson_goal_markets, scoreline_matrix

ROOT = Path(__file__).resolve().parents[2]


def page(name: str) -> str:
    return (ROOT / "analysis_pages" / name).read_text(encoding="utf-8")


def test_scoreline_matrix_has_correct_dimensions_and_probability_mass():
    matrix, home_tail, away_tail = scoreline_matrix(1.7, 1.2, max_goals=7)
    assert matrix.shape == (8, 8)
    assert (matrix.to_numpy() >= 0).all()
    assert 0 <= home_tail < 1
    assert 0 <= away_tail < 1
    expected_shown_mass = (1 - home_tail) * (1 - away_tail)
    assert matrix.to_numpy().sum() == pytest.approx(expected_shown_mass, abs=1e-9)


def test_scoreline_matrix_rejects_invalid_expected_goals():
    with pytest.raises(ValueError):
        scoreline_matrix(-0.2, 1.0)
    with pytest.raises(ValueError):
        scoreline_matrix(np.nan, 1.0)


def test_poisson_goal_market_probabilities_are_ordered_and_bounded():
    values = poisson_goal_markets(1.65, 1.2)
    assert set(values) == {"Over 1.5 goals", "Over 2.5 goals", "Over 3.5 goals", "Both teams score"}
    assert all(0 <= value <= 1 for value in values.values())
    assert values["Over 1.5 goals"] >= values["Over 2.5 goals"] >= values["Over 3.5 goals"]


def test_cumulative_team_series_resets_per_team_and_increases_by_matchday():
    matches = pd.DataFrame([
        {"team_id": 1, "team_name": "A", "matchday": 1, "points": 3},
        {"team_id": 2, "team_name": "B", "matchday": 1, "points": 0},
        {"team_id": 1, "team_name": "A", "matchday": 2, "points": 1},
        {"team_id": 2, "team_name": "B", "matchday": 2, "points": 3},
    ])
    result = cumulative_team_series(matches)
    a = result.loc[result.team_name == "A"].sort_values("matchday")
    b = result.loc[result.team_name == "B"].sort_values("matchday")
    assert a.value.tolist() == [3, 4]
    assert b.value.tolist() == [0, 3]


def test_match_predictor_has_form_goals_scoreline_and_scenario_interactions():
    source = page("4_Match_Predictor.py")
    ast.parse(source)
    for expected in [
        "Recent form & H2H", "Goals & scorelines", "What-if scenario",
        "Recent head-to-head record", "Scoreline probability matrix",
        "Both teams score", "pred_whatif_home_bonus", "Waterfall",
        "These are analytical estimates",
    ]:
        assert expected in source
    assert "app_pages.predictive_views" in source
    assert "Recent form" in source
    assert "not inputs to this probability calculation" in source


def test_home_advantage_has_season_and_club_drilldowns_without_attendance():
    source = page("6_Home_Advantage_Lab.py")
    ast.parse(source)
    for expected in [
        "Season focus", "Club home/away split", "Inspect club", "Home points / match",
        "Away points / match", "Compare every club", "League trends", "Season detail",
        "fact_team_match", "home_away_ppg_gap",
    ]:
        assert expected in source
    assert "attendance" not in source.lower()


def test_season_outlook_has_historical_replay_saved_probability_tracks_and_manager_mode():
    source = page("5_Title_Race.py")
    ast.parse(source)
    for expected in [
        "Historical replay", "Season in progress · model forecast",
        "Compare the race", "Follow one club through the season",
        "Choose a club", "Manager mode · change the next result",
        "Simulate this season scenario", "forced_results=",
        "temporary what-if calculation only",
    ]:
        assert expected in source
    assert "classify_race_view" in source
    assert "FROM sim_results" in source


def test_no_predictive_page_uses_attendance_as_a_model_input_or_claims_form_is_elo_input():
    predictor = page("4_Match_Predictor.py").lower()
    home = page("6_Home_Advantage_Lab.py").lower()
    assert "attendance" not in home
    assert "recent form and head-to-head are displayed as context; they are not inputs" in predictor
