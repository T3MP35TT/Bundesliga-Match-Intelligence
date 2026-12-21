import numpy as np
import pandas as pd
from src.models.evaluation import evaluate_predictions
from src.models.simulation import simulate_season, expected_goals_from_elo, _fractional_rank_shares


def test_brier_score_matches_hand_calculation():
    p = pd.DataFrame([{
        "actual_outcome":"H","p_home":0.7,"p_draw":0.2,"p_away":0.1,
        "baseline_home":0.5,"baseline_draw":0.3,"baseline_away":0.2,"is_test":True,
    }])
    metrics, cal = evaluate_predictions(p)
    expected = (0.7-1)**2 + 0.2**2 + 0.1**2
    assert abs(metrics["brier_score"]-expected) < 1e-12
    assert metrics["sample_size"] == 1
    assert not cal.empty


def test_elo_goal_means_are_positive_and_sum_to_total():
    home, away = expected_goals_from_elo(60, 2.8)
    assert home > away
    assert abs(home+away-2.8) < 1e-10


def test_simulation_probabilities_and_run_count(sample_matches_df):
    matches = sample_matches_df.copy()
    matches["is_finished"] = matches["is_finished"].astype(bool)
    matches["matchday"] = [1,1,2,3]
    matches["kickoff_utc"] = pd.to_datetime(matches["kickoff_utc"], utc=True, errors="coerce")
    matches["league_shortcut"] = "bl1"
    matches["season_start_year"] = 2024
    result = simulate_season(matches, {1:1510,2:1490,3:1500}, "bl1", 2024, 1, n_sims=500, seed=7)
    assert result.n_sims.eq(500).all()
    assert abs(result.p_title.sum()-1) < 1e-12
    assert (result.p_top4 <= 1).all()
    assert (result.p_relegation >= 0).all()


def test_simulation_reproducible_with_seed(sample_matches_df):
    matches = sample_matches_df.copy()
    matches["is_finished"] = matches["is_finished"].astype(bool)
    matches["matchday"] = [1,1,2,3]
    matches["kickoff_utc"] = pd.to_datetime(matches["kickoff_utc"], utc=True, errors="coerce")
    matches["league_shortcut"] = "bl1"; matches["season_start_year"] = 2024
    a = simulate_season(matches, {}, "bl1", 2024, 1, n_sims=100, seed=22)
    b = simulate_season(matches, {}, "bl1", 2024, 1, n_sims=100, seed=22)
    pd.testing.assert_frame_equal(a.drop(columns="run_at"), b.drop(columns="run_at"))


def test_accuracy_and_favourite_win_share_are_independently_calculated():
    frame = pd.DataFrame([
        {"actual_outcome": "D", "p_home": 0.20, "p_draw": 0.60, "p_away": 0.20,
         "baseline_home": 0.40, "baseline_draw": 0.25, "baseline_away": 0.35,
         "rating_diff": -40.0, "is_test": True},
        {"actual_outcome": "H", "p_home": 0.55, "p_draw": 0.25, "p_away": 0.20,
         "baseline_home": 0.40, "baseline_draw": 0.25, "baseline_away": 0.35,
         "rating_diff": 30.0, "is_test": True},
    ])
    metrics, _ = evaluate_predictions(frame, "test")
    assert metrics["accuracy"] == 1.0
    assert metrics["elo_favourite_win_share"] == 0.5
    assert metrics["predicted_draw_rate"] == 0.5


def test_evaluation_rejects_probability_rows_that_do_not_sum_to_one():
    frame = pd.DataFrame([{
        "actual_outcome": "H", "p_home": 0.7, "p_draw": 0.2, "p_away": 0.2,
        "baseline_home": 0.5, "baseline_draw": 0.3, "baseline_away": 0.2,
        "is_test": True,
    }])
    import pytest
    with pytest.raises(ValueError, match="sum to one"):
        evaluate_predictions(frame, "test")


def test_postponed_earlier_matchday_result_cannot_leak_into_earlier_snapshot(sample_matches_df):
    matches = sample_matches_df.copy()
    matches["is_finished"] = True
    matches["matchday"] = [1, 2, 1, 3]
    matches["kickoff_utc"] = pd.to_datetime([
        "2024-08-01T15:30:00Z",
        "2024-08-02T15:30:00Z",
        "2024-08-10T15:30:00Z",  # postponed matchday 1 fixture, after matchday 2
        "2024-08-20T15:30:00Z",
    ], utc=True)
    matches["league_shortcut"] = "bl1"
    matches["season_start_year"] = 2024
    changed = matches.copy()
    changed.loc[changed.match_id == 3, ["home_goals_ft", "away_goals_ft"]] = [9, 0]
    first = simulate_season(matches, {1: 1510, 2: 1490, 3: 1500}, "bl1", 2024, 2, n_sims=200, seed=99)
    second = simulate_season(changed, {1: 1510, 2: 1490, 3: 1500}, "bl1", 2024, 2, n_sims=200, seed=99)
    pd.testing.assert_frame_equal(first.drop(columns="run_at"), second.drop(columns="run_at"))


def test_simulation_exact_ties_share_title_top4_and_relegation_slots():
    points = np.full((2, 4), 20.0)
    goals_for = np.full((2, 4), 10.0)
    goals_against = np.full((2, 4), 5.0)
    title, top4, relegation = _fractional_rank_shares(points, goals_for, goals_against)
    assert np.allclose(title, 0.25)
    assert np.allclose(top4, 1.0)
    assert np.allclose(relegation, 0.75)
    assert np.allclose(title.sum(axis=1), 1.0)
    assert np.allclose(top4.sum(axis=1), 4.0)
    assert np.allclose(relegation.sum(axis=1), 3.0)


def test_simulation_rank_slots_respect_points_and_goal_difference():
    points = np.array([[30.0, 27.0, 27.0, 20.0]])
    goals_for = np.array([[30.0, 25.0, 24.0, 15.0]])
    goals_against = np.array([[10.0, 15.0, 14.0, 16.0]])
    title, top4, relegation = _fractional_rank_shares(points, goals_for, goals_against)
    assert np.allclose(title, [[1.0, 0.0, 0.0, 0.0]])
    assert np.allclose(top4, [[1.0, 1.0, 1.0, 1.0]])
    assert np.allclose(relegation, [[0.0, 1.0, 1.0, 1.0]])


def test_accuracy_and_elo_favourite_share_can_differ_when_draw_is_predicted():
    frame = pd.DataFrame([
        {"actual_outcome": "D", "p_home": 0.20, "p_draw": 0.60, "p_away": 0.20,
         "baseline_home": 0.40, "baseline_draw": 0.25, "baseline_away": 0.35,
         "rating_diff": 35.0, "is_test": True},
        {"actual_outcome": "A", "p_home": 0.15, "p_draw": 0.20, "p_away": 0.65,
         "baseline_home": 0.40, "baseline_draw": 0.25, "baseline_away": 0.35,
         "rating_diff": -30.0, "is_test": True},
    ])
    metrics, _ = evaluate_predictions(frame, "test")
    assert metrics["accuracy"] == 1.0
    assert metrics["elo_favourite_win_share"] == 0.5
    assert metrics["predicted_draw_rate"] == 0.5


def test_draw_probability_diagnostics_compare_forecast_with_actual_frequency():
    frame = pd.DataFrame([
        {"actual_outcome": "D", "p_home": 0.30, "p_draw": 0.40, "p_away": 0.30,
         "baseline_home": 0.40, "baseline_draw": 0.25, "baseline_away": 0.35, "is_test": True},
        {"actual_outcome": "H", "p_home": 0.50, "p_draw": 0.25, "p_away": 0.25,
         "baseline_home": 0.40, "baseline_draw": 0.25, "baseline_away": 0.35, "is_test": True},
        {"actual_outcome": "A", "p_home": 0.25, "p_draw": 0.25, "p_away": 0.50,
         "baseline_home": 0.40, "baseline_draw": 0.25, "baseline_away": 0.35, "is_test": True},
        {"actual_outcome": "H", "p_home": 0.45, "p_draw": 0.30, "p_away": 0.25,
         "baseline_home": 0.40, "baseline_draw": 0.25, "baseline_away": 0.35, "is_test": True},
    ])
    metrics, _ = evaluate_predictions(frame, "test")
    assert metrics["actual_draw_rate"] == 0.25
    assert metrics["mean_predicted_draw_probability"] == 0.30
    assert abs(metrics["draw_probability_gap"] - 0.05) < 1e-12
