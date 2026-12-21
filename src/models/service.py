"""Fit Elo on 2010-2018 and persist walk-forward predictions and diagnostics."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path

import pandas as pd
from sqlalchemy import MetaData, Table, text
from sqlalchemy.dialects.postgresql import insert as pg_insert

from src.config import TRAIN_END, TRAIN_START, ROOT
from src.models.elo import (
    build_ratings_and_predictions,
    fit_elo_parameters,
    fit_probability_model,
    training_outcome_rates_by_league,
)
from src.models.evaluation import evaluate_predictions


def load_matches(engine) -> pd.DataFrame:
    return pd.read_sql(text("SELECT * FROM fact_match ORDER BY kickoff_utc,match_id"), engine)



def evaluate_historical_splits(
    predictions: pd.DataFrame,
    train_matches: pd.DataFrame,
    test_matches: pd.DataFrame,
) -> tuple[dict[str, float], dict[str, float], pd.DataFrame]:
    """Evaluate only the declared historical train/test match IDs.

    Current-season matches are also emitted in ``model_prediction`` so the
    dashboard and future analysis can use them. They must not leak into the
    fixed 2010-2018 training metrics or 2019-2025 holdout metrics merely
    because their ``is_test`` flag is true.
    """
    required_predictions = {"match_id", "is_test", "actual_outcome"}
    required_matches = {"match_id"}
    if not required_predictions.issubset(predictions.columns):
        missing = sorted(required_predictions - set(predictions.columns))
        raise ValueError(f"Predictions are missing required columns: {missing}")
    if not required_matches.issubset(train_matches.columns) or not required_matches.issubset(test_matches.columns):
        raise ValueError("Train and test match frames must contain match_id")
    if predictions["match_id"].duplicated().any():
        raise ValueError("Predictions contain duplicate match IDs")

    train_ids = set(pd.to_numeric(train_matches["match_id"], errors="raise").astype(int))
    test_ids = set(pd.to_numeric(test_matches["match_id"], errors="raise").astype(int))
    if train_ids & test_ids:
        raise ValueError("Training and test match IDs overlap")
    if not train_ids or not test_ids:
        raise ValueError("Both historical training and test splits must contain matches")

    prediction_ids = set(pd.to_numeric(predictions["match_id"], errors="raise").astype(int))
    missing_train = train_ids - prediction_ids
    missing_test = test_ids - prediction_ids
    if missing_train or missing_test:
        raise RuntimeError(
            "Model prediction coverage is incomplete: "
            f"missing_train={len(missing_train)}, missing_test={len(missing_test)}"
        )

    train_frame = predictions.loc[
        pd.to_numeric(predictions["match_id"], errors="raise").astype(int).isin(train_ids)
    ].copy()
    test_frame = predictions.loc[
        pd.to_numeric(predictions["match_id"], errors="raise").astype(int).isin(test_ids)
    ].copy()

    # evaluate_predictions uses is_test to choose a split. Normalize that flag
    # only in these in-memory evaluation slices; persisted prediction rows keep
    # their original out-of-training indicator for all seasons.
    train_frame["is_test"] = False
    test_frame["is_test"] = True

    train_metrics, _ = evaluate_predictions(train_frame, "train")
    test_metrics, calibration = evaluate_predictions(test_frame, "test")

    if int(train_metrics.get("sample_size", 0)) != len(train_ids):
        raise RuntimeError(
            f"Training metric coverage mismatch: expected {len(train_ids)}, "
            f"got {train_metrics.get('sample_size')}"
        )
    if int(test_metrics.get("sample_size", 0)) != len(test_ids):
        raise RuntimeError(
            f"Test metric coverage mismatch: expected {len(test_ids)}, "
            f"got {test_metrics.get('sample_size')}"
        )
    return train_metrics, test_metrics, calibration


def _atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, default=str), encoding="utf-8")
    os.replace(temporary, path)


def fit_and_persist(engine) -> dict:
    """Train once on the historical training window and store a complete model run.

    All validation/calibration is computed before any prior model tables are cleared.
    Database writes for Elo, predictions, evaluation and calibration are then one
    transaction, so a failed run cannot leave a half-written model snapshot.
    """
    matches = load_matches(engine)
    complete = matches.loc[
        matches.is_finished.astype(bool)
        & matches.home_goals_ft.notna()
        & matches.away_goals_ft.notna()
    ].copy()
    train = complete.loc[complete.season_start_year.between(TRAIN_START, TRAIN_END)]
    test = complete.loc[complete.season_start_year.between(2019, 2025)]
    if train.empty:
        raise ValueError("No complete training matches from 2010 through 2018 are loaded")
    if test.empty:
        raise ValueError("No complete test matches from 2019 through 2025 are loaded")

    config, train_records = fit_elo_parameters(train)
    probability_params = fit_probability_model(train_records, train)
    rates = training_outcome_rates_by_league(train)
    ratings, predictions = build_ratings_and_predictions(matches, config, probability_params, rates)

    if ratings.empty or predictions.empty:
        raise RuntimeError("Elo build returned no ratings or predictions")
    if predictions.match_id.duplicated().any():
        raise RuntimeError("Model produced duplicate predictions for a match")

    train_metrics, test_metrics, calibration = evaluate_historical_splits(
        predictions, train, test
    )
    for split_name, metrics in (("train", train_metrics), ("test", test_metrics)):
        # A probabilistic forecaster is not required to make every class its
        # single most-likely prediction. Draw probability remains part of every
        # valid 1X2 distribution even when home/away are more likely in all rows.
        # Keep the modal-class draw rate as a diagnostic, not a pass/fail gate.
        for metric_name in ("brier_score", "baseline_brier_score", "multiclass_log_loss", "accuracy", "elo_favourite_win_share"):
            metric_value = metrics.get(metric_name)
            if metric_value is None or not pd.notna(metric_value):
                raise RuntimeError(f"{split_name} metric {metric_name} is missing or non-finite")

    metadata = MetaData()
    elo_table = Table("elo_rating", metadata, autoload_with=engine)
    pred_table = Table("model_prediction", metadata, autoload_with=engine)
    now = datetime.now(timezone.utc)
    evaluation_rows = []
    for split_name, metrics in (("train", train_metrics), ("test", test_metrics)):
        for metric_name, value in metrics.items():
            if metric_name == "sample_size":
                continue
            evaluation_rows.append({
                "split_name": split_name,
                "metric_name": metric_name,
                "metric_value": float(value),
                "sample_size": int(metrics.get("sample_size", 0)),
                "calculated_at": now,
            })
    calibration_rows = []
    if not calibration.empty:
        calibration_rows = calibration.assign(
            split_name="test", calculated_at=now
        ).to_dict("records")

    # One transaction for every model artifact. Existing rows survive a failed insert.
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM model_calibration"))
        conn.execute(text("DELETE FROM model_evaluation"))
        conn.execute(text("DELETE FROM model_prediction"))
        conn.execute(text("DELETE FROM elo_rating"))
        conn.execute(pg_insert(elo_table), ratings.to_dict("records"))
        conn.execute(pg_insert(pred_table), predictions.to_dict("records"))
        conn.execute(text("""
            INSERT INTO model_evaluation(split_name,metric_name,metric_value,sample_size,calculated_at)
            VALUES (:split_name,:metric_name,:metric_value,:sample_size,:calculated_at)
        """), evaluation_rows)
        if calibration_rows:
            conn.execute(text("""
                INSERT INTO model_calibration(
                    split_name,outcome,probability_bin,predicted_probability,
                    observed_frequency,sample_size,calculated_at
                ) VALUES (
                    :split_name,:outcome,:probability_bin,:predicted_probability,
                    :observed_frequency,:sample_size,:calculated_at
                )
            """), calibration_rows)

    config_json = {
        "model_name": "Elo 1X2 softmax",
        "k_factor": config.k_factor,
        "home_advantage": config.home_advantage,
        "goal_diff_multiplier": config.goal_diff_multiplier,
        "probability_scale": probability_params["scale"],
        "draw_intercept": probability_params["draw_intercept"],
        "training_start": TRAIN_START,
        "training_end": TRAIN_END,
        "test_start": 2019,
        "test_end": 2025,
        "training_matches": len(train),
        "test_matches": len(test),
        "historical_baseline_by_league": {
            league: {"home": values[0], "draw": values[1], "away": values[2]}
            for league, values in rates.items() if league != "_default"
        },
        "created_at": now.isoformat(),
        "metric_definition": {
            "accuracy": "argmax over home/draw/away probabilities",
            "elo_favourite_win_share": "adjusted pre-match Elo favourite wins; draws count as not a win",
            "baseline": "league-specific 2010-2018 home/draw/away outcome frequencies",
            "draw_model": "draw logit = draw_intercept - abs(rating_diff / probability_scale); this permits a draw to be the modal class near rating parity.",
            "note": "Accuracy and Elo-favourite win share are calculated independently and can differ when the model selects a draw.",
        },
    }
    _atomic_json(ROOT / "reports" / "model_config.json", config_json)

    return {
        "k_factor": config.k_factor,
        "home_advantage": config.home_advantage,
        "probability_scale": probability_params["scale"],
        "draw_intercept": probability_params["draw_intercept"],
        "elo_rows": len(ratings),
        "prediction_rows": len(predictions),
        "train_metrics": train_metrics,
        "test_metrics": test_metrics,
    }
