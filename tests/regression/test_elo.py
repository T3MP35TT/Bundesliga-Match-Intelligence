import pandas as pd
from src.models.elo import (
    EloConfig, expected_home_score, goal_difference_multiplier,
    build_ratings_and_predictions, fit_elo_parameters, fit_probability_model, probabilities, training_outcome_rates_by_league,
)


def test_expected_score_home_advantage():
    assert expected_home_score(1500, 1500, 60) > 0.5
    assert expected_home_score(1500, 1600, 0) < 0.5


def test_goal_difference_multiplier_increases():
    assert goal_difference_multiplier(1) == 1.0
    assert goal_difference_multiplier(3) > goal_difference_multiplier(1)


def test_three_way_probabilities_sum_to_one():
    probs = probabilities(45, {"scale": 400, "draw_intercept": -0.2})
    assert len(probs) == 3
    assert abs(sum(probs) - 1) < 1e-12
    assert all(0 <= p <= 1 for p in probs)


def test_draw_can_be_the_most_likely_outcome_near_rating_parity():
    probs = probabilities(0, {"scale": 400, "draw_intercept": 0.5})
    assert probs[1] > probs[0]
    assert probs[1] > probs[2]


def test_elo_predictions_do_not_use_future_results():
    base = pd.DataFrame([
        {"match_id": 1, "league_shortcut": "bl1", "season_start_year": 2018, "kickoff_utc": "2018-01-01T00:00:00Z",
         "home_team_id": 1, "away_team_id": 2, "home_goals_ft": 1, "away_goals_ft": 0, "is_finished": True},
        {"match_id": 2, "league_shortcut": "bl1", "season_start_year": 2018, "kickoff_utc": "2018-01-02T00:00:00Z",
         "home_team_id": 1, "away_team_id": 2, "home_goals_ft": 0, "away_goals_ft": 5, "is_finished": True},
    ])
    changed = base.copy()
    changed.loc[changed.match_id == 2, ["home_goals_ft", "away_goals_ft"]] = [9, 0]
    params = {"scale": 400, "draw_intercept": -0.25}
    _, pred_a = build_ratings_and_predictions(base, EloConfig(24, 60), params, (0.45, 0.25, 0.30))
    _, pred_b = build_ratings_and_predictions(changed, EloConfig(24, 60), params, (0.45, 0.25, 0.30))
    first_a = pred_a.loc[pred_a.match_id == 1].iloc[0]
    first_b = pred_b.loc[pred_b.match_id == 1].iloc[0]
    assert first_a.rating_diff == first_b.rating_diff
    assert first_a.p_home == first_b.p_home


def test_rating_after_first_match_is_next_match_pre_rating():
    matches = pd.DataFrame([
        {"match_id": 1, "league_shortcut": "bl1", "season_start_year": 2018, "kickoff_utc": "2018-01-01T00:00:00Z",
         "home_team_id": 1, "away_team_id": 2, "home_goals_ft": 2, "away_goals_ft": 0, "is_finished": True},
        {"match_id": 2, "league_shortcut": "bl1", "season_start_year": 2018, "kickoff_utc": "2018-01-02T00:00:00Z",
         "home_team_id": 1, "away_team_id": 2, "home_goals_ft": 1, "away_goals_ft": 1, "is_finished": True},
    ])
    ratings, _ = build_ratings_and_predictions(matches, EloConfig(24, 60), {"scale":400,"draw_intercept":-0.2}, (0.4,0.3,0.3))
    first_home = ratings[(ratings.match_id==1)&(ratings.team_id==1)].iloc[0]
    second_home = ratings[(ratings.match_id==2)&(ratings.team_id==1)].iloc[0]
    assert second_home.rating_before == first_home.rating_after


def test_fit_elo_parameters_returns_search_result():
    matches = pd.DataFrame([
        {"match_id": 1, "league_shortcut": "bl1", "kickoff_utc": "2018-01-01", "home_team_id": 1, "away_team_id": 2, "home_goals_ft": 2, "away_goals_ft": 0},
        {"match_id": 2, "league_shortcut": "bl1", "kickoff_utc": "2018-01-02", "home_team_id": 2, "away_team_id": 1, "home_goals_ft": 1, "away_goals_ft": 1},
    ])
    config, records = fit_elo_parameters(matches, k_values=(16,24), home_advantages=(40,60))
    assert config.k_factor in (16,24)
    assert config.home_advantage in (40,60)
    assert len(records) == 2


def test_historical_baseline_is_separate_for_each_league():
    train = pd.DataFrame([
        {"match_id": 1, "league_shortcut": "bl1", "is_finished": True, "home_goals_ft": 2, "away_goals_ft": 0},
        {"match_id": 2, "league_shortcut": "bl1", "is_finished": True, "home_goals_ft": 1, "away_goals_ft": 1},
        {"match_id": 3, "league_shortcut": "bl2", "is_finished": True, "home_goals_ft": 0, "away_goals_ft": 1},
        {"match_id": 4, "league_shortcut": "bl2", "is_finished": True, "home_goals_ft": 0, "away_goals_ft": 2},
    ])
    rates = training_outcome_rates_by_league(train)
    assert rates["bl1"] == (0.5, 0.5, 0.0)
    assert rates["bl2"] == (0.0, 0.0, 1.0)


def test_predictions_use_the_matching_leagues_baseline():
    matches = pd.DataFrame([
        {"match_id": 10, "league_shortcut": "bl1", "season_start_year": 2020, "kickoff_utc": "2020-01-01T15:30:00Z", "home_team_id": 1, "away_team_id": 2, "home_goals_ft": 1, "away_goals_ft": 0, "is_finished": True},
        {"match_id": 20, "league_shortcut": "bl2", "season_start_year": 2020, "kickoff_utc": "2020-01-01T15:30:00Z", "home_team_id": 3, "away_team_id": 4, "home_goals_ft": 0, "away_goals_ft": 1, "is_finished": True},
    ])
    rates = {"bl1": (0.50, 0.25, 0.25), "bl2": (0.30, 0.30, 0.40), "_default": (1/3, 1/3, 1/3)}
    _, predictions = build_ratings_and_predictions(matches, EloConfig(24, 60), {"scale": 400, "draw_intercept": -0.2}, rates)
    bl1 = predictions.loc[predictions.match_id == 10].iloc[0]
    bl2 = predictions.loc[predictions.match_id == 20].iloc[0]
    assert (bl1.baseline_home, bl1.baseline_draw, bl1.baseline_away) == rates["bl1"]
    assert (bl2.baseline_home, bl2.baseline_draw, bl2.baseline_away) == rates["bl2"]


def test_training_calibration_can_learn_a_modal_draw_class():
    import numpy as np

    rng = np.random.default_rng(123)
    n = 1200
    diffs = rng.normal(0.0, 180.0, n)
    true_params = {"scale": 280.0, "draw_intercept": 0.55}
    labels = [rng.choice(["H", "D", "A"], p=probabilities(float(diff), true_params)) for diff in diffs]
    records = pd.DataFrame({"match_id": range(n), "rating_diff": diffs})
    outcomes = pd.DataFrame({
        "match_id": range(n),
        "home_goals_ft": [1 if label in ("H", "D") else 0 for label in labels],
        "away_goals_ft": [1 if label in ("A", "D") else 0 for label in labels],
    })
    fitted = fit_probability_model(records, outcomes)
    assert fitted["draw_intercept"] > 0
    assert np.mean([np.argmax(probabilities(float(diff), fitted)) == 1 for diff in diffs]) > 0.05
