import pandas as pd
import pytest

from src.models.service import evaluate_historical_splits


def _prediction(match_id: int, is_test: bool, outcome: str = "H") -> dict:
    return {
        "match_id": match_id,
        "is_test": is_test,
        "actual_outcome": outcome,
        "p_home": 0.60,
        "p_draw": 0.25,
        "p_away": 0.15,
        "baseline_home": 0.45,
        "baseline_draw": 0.27,
        "baseline_away": 0.28,
        "rating_diff": 75.0,
    }


def test_live_2026_results_do_not_leak_into_historical_train_or_test_metrics():
    predictions = pd.DataFrame([
        _prediction(100, False, "H"),   # 2018 training season
        _prediction(200, True, "D"),    # 2024 holdout season
        _prediction(300, True, "A"),    # 2026 current season; not part of fixed test window
    ])
    train = pd.DataFrame({"match_id": [100]})
    test = pd.DataFrame({"match_id": [200]})

    train_metrics, test_metrics, calibration = evaluate_historical_splits(
        predictions, train, test
    )

    assert train_metrics["sample_size"] == 1
    assert test_metrics["sample_size"] == 1
    assert not calibration.empty


def test_historical_split_evaluation_rejects_missing_predictions():
    predictions = pd.DataFrame([_prediction(100, False)])
    train = pd.DataFrame({"match_id": [100]})
    test = pd.DataFrame({"match_id": [200]})

    with pytest.raises(RuntimeError, match="coverage is incomplete"):
        evaluate_historical_splits(predictions, train, test)


def test_historical_split_evaluation_rejects_overlapping_ids():
    predictions = pd.DataFrame([
        _prediction(100, False),
        _prediction(200, True),
    ])
    train = pd.DataFrame({"match_id": [100]})
    test = pd.DataFrame({"match_id": [100]})

    with pytest.raises(ValueError, match="overlap"):
        evaluate_historical_splits(predictions, train, test)


def test_live_current_season_rows_are_not_needed_for_historical_metrics():
    predictions = pd.DataFrame([
        _prediction(100, False, "H"),
        _prediction(200, True, "A"),
        _prediction(300, True, "D"),
        _prediction(400, True, "H"),
    ])
    train = pd.DataFrame({"match_id": [100]})
    test = pd.DataFrame({"match_id": [200]})

    train_metrics, test_metrics, _ = evaluate_historical_splits(
        predictions, train, test
    )

    assert train_metrics["sample_size"] == 1
    assert test_metrics["sample_size"] == 1
