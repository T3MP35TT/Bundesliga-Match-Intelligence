"""MAIN PROJECT TEST SUITE: Elo and season simulation checks."""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.models.elo import EloConfig, expected_home_score, probabilities
from src.models.simulation import simulate_season


def test_elo_three_way_probabilities_are_valid():
    home, draw, away = probabilities(85.0, {"scale": 320.0, "draw_intercept": -0.2})
    assert all(0.0 <= value <= 1.0 for value in (home, draw, away))
    assert np.isclose(home + draw + away, 1.0)
    assert expected_home_score(1600, 1450, 60) > 0.5
    assert EloConfig().k_factor > 0


def test_season_simulation_returns_normalized_race_probabilities():
    matches = pd.DataFrame({
        "match_id": [1, 2, 3, 4],
        "league_shortcut": ["bl1"] * 4,
        "season_start_year": [2024] * 4,
        "matchday": [1, 1, 2, 2],
        "kickoff_utc": pd.to_datetime([
            "2024-08-01T15:30:00Z", "2024-08-02T15:30:00Z",
            "2024-08-09T15:30:00Z", "2024-08-10T15:30:00Z",
        ], utc=True),
        "home_team_id": [1, 3, 1, 2],
        "away_team_id": [2, 4, 4, 3],
        "home_goals_ft": [2, 1, None, None],
        "away_goals_ft": [0, 1, None, None],
        "is_finished": [True, True, False, False],
    })
    result = simulate_season(
        matches,
        {1: 1600, 2: 1500, 3: 1480, 4: 1450},
        "bl1", 2024, as_of_matchday=1, n_sims=100, seed=7,
    )
    assert len(result) == 4
    assert set(result["n_sims"]) == {100}
    assert np.isclose(result["p_title"].sum(), 1.0)
    assert np.isclose(result["p_top4"].sum(), 4.0)
    assert np.isclose(result["p_relegation"].sum(), 3.0)
