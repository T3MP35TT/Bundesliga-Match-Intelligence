import pandas as pd

from src.models.elo import EloConfig, build_ratings_and_predictions, _simulate_training
from src.quality.checks import quality_rules, has_error_failures


def _simultaneous_fixture(first_home_score: int, first_away_score: int) -> pd.DataFrame:
    return pd.DataFrame([
        {"match_id": 1, "league_shortcut": "bl1", "season_start_year": 2018,
         "kickoff_utc": "2018-01-01T15:30:00Z", "home_team_id": 1, "away_team_id": 2,
         "home_goals_ft": first_home_score, "away_goals_ft": first_away_score, "is_finished": True},
        # Synthetic same-kickoff repeat team intentionally exposes any sequential update leakage.
        {"match_id": 2, "league_shortcut": "bl1", "season_start_year": 2018,
         "kickoff_utc": "2018-01-01T15:30:00Z", "home_team_id": 1, "away_team_id": 3,
         "home_goals_ft": 0, "away_goals_ft": 0, "is_finished": True},
        {"match_id": 3, "league_shortcut": "bl1", "season_start_year": 2018,
         "kickoff_utc": "2018-01-02T15:30:00Z", "home_team_id": 1, "away_team_id": 2,
         "home_goals_ft": 1, "away_goals_ft": 0, "is_finished": True},
    ])


def test_same_kickoff_predictions_share_pre_kickoff_ratings():
    a = _simultaneous_fixture(5, 0)
    b = _simultaneous_fixture(0, 5)
    params = {"scale": 400.0, "draw_intercept": -0.25}
    _, pred_a = build_ratings_and_predictions(a, EloConfig(24, 60), params, (0.45, 0.25, 0.30))
    _, pred_b = build_ratings_and_predictions(b, EloConfig(24, 60), params, (0.45, 0.25, 0.30))
    # The second fixture at the exact same kickoff cannot see the first fixture's result.
    assert float(pred_a.loc[pred_a.match_id == 2, "rating_diff"].iloc[0]) == float(
        pred_b.loc[pred_b.match_id == 2, "rating_diff"].iloc[0]
    )
    # A later kickoff must see the completed earlier batch.
    assert float(pred_a.loc[pred_a.match_id == 3, "rating_diff"].iloc[0]) != float(
        pred_b.loc[pred_b.match_id == 3, "rating_diff"].iloc[0]
    )


def test_same_kickoff_training_records_are_leakage_safe():
    a = _simultaneous_fixture(5, 0)
    b = _simultaneous_fixture(0, 5)
    _, rec_a = _simulate_training(a, EloConfig(24, 60))
    _, rec_b = _simulate_training(b, EloConfig(24, 60))
    rating_a = next(x["rating_diff"] for x in rec_a if x["match_id"] == 2)
    rating_b = next(x["rating_diff"] for x in rec_b if x["match_id"] == 2)
    assert rating_a == rating_b


def test_skipped_model_checks_are_not_reported_as_passing_empty_tables():
    names = {r[0] for r in quality_rules(include_core_checks=True,
                                       include_model_checks=False,
                                       include_simulation_checks=False)}
    assert "elo_rating_not_null_and_in_range" not in names
    assert "simulation_title_probabilities_sum_to_one" not in names
    assert "goal_minute_missing" in names
    assert "goal_running_score_missing" in names
    assert "goal_scorer_missing" in names


def test_model_and_simulation_checks_include_coverage_guards():
    model_names = {r[0] for r in quality_rules(include_core_checks=False,
                                             include_model_checks=True,
                                             include_simulation_checks=False)}
    sim_names = {r[0] for r in quality_rules(include_core_checks=False,
                                           include_model_checks=False,
                                           include_simulation_checks=True)}
    assert {"elo_rating_coverage", "model_prediction_coverage", "model_test_brier_metric_present"} <= model_names
    assert {"simulation_18_teams_per_snapshot", "simulation_latest_season_matchday_coverage"} <= sim_names


def test_warning_failures_do_not_block_pipeline_but_errors_do():
    assert not has_error_failures([{"severity": "WARN", "passed": False}])
    assert has_error_failures([{"severity": "ERROR", "passed": False}])


def test_quality_rule_set_covers_source_model_and_simulation_contracts():
    rules = quality_rules()
    names = {rule[0] for rule in rules}
    assert len(rules) >= 30
    assert {"goal_minute_missing", "goal_scorer_missing", "goal_score_sequence_invalid", "match_goal_count_reconciliation"} <= names
    assert {"model_baseline_probabilities_sum_to_one", "model_prediction_label_matches_probabilities", "model_evaluation_required_metrics_present", "model_test_actual_outcome_class_coverage"} <= names
    assert "model_test_includes_draw_predictions" not in names
    assert "simulation_run_count_consistent" in names


def test_simulation_run_count_rule_accepts_any_consistent_positive_count():
    rule = next(r for r in quality_rules() if r[0] == "simulation_run_count_consistent")
    sql = rule[3]
    assert "MIN(n_sims)<=0" in sql
    assert "MIN(n_sims)<>MAX(n_sims)" in sql
    assert "10000" not in sql


def test_model_metric_contract_includes_observed_draw_frequency_and_calibration_gap():
    from src.quality.checks import quality_rules
    rule = next(r for r in quality_rules() if r[0] == "model_evaluation_required_metrics_present")
    sql = rule[3]
    assert "=18" in sql
    assert "actual_draw_rate" in sql
    assert "draw_probability_gap" in sql
