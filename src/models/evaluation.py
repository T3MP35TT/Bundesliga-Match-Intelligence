"""Out-of-time model evaluation, Brier score and calibration summaries."""
from __future__ import annotations
import numpy as np
import pandas as pd

OUTCOMES = ["H", "D", "A"]


def evaluate_predictions(predictions: pd.DataFrame, split: str = "test") -> tuple[dict[str, float], pd.DataFrame]:
    """Evaluate 3-class probabilities and report classification/favourite metrics separately.

    Accuracy is the most-probable class among home/draw/away. Favourite win share
    asks whether the team favoured by adjusted pre-match Elo actually won; draws
    count as not winning the favourite. The two can coincide when draw is never
    the single most probable outcome, but they are calculated independently.
    """
    frame = predictions.loc[predictions.actual_outcome.notna()].copy()
    if split == "test":
        frame = frame.loc[frame.is_test.astype(bool)]
    elif split == "train":
        frame = frame.loc[~frame.is_test.astype(bool)]
    else:
        raise ValueError("split must be 'train' or 'test'")
    if frame.empty:
        return {"sample_size": 0}, pd.DataFrame()

    actual_labels = frame.actual_outcome.to_numpy()
    if not set(actual_labels).issubset(set(OUTCOMES)):
        raise ValueError("actual_outcome contains an unknown class")
    actual = np.column_stack([(actual_labels == outcome).astype(float) for outcome in OUTCOMES])
    predicted = frame[["p_home", "p_draw", "p_away"]].to_numpy(dtype=float)
    baseline = frame[["baseline_home", "baseline_draw", "baseline_away"]].to_numpy(dtype=float)
    if not np.isfinite(predicted).all() or not np.isfinite(baseline).all():
        raise ValueError("Prediction and baseline probabilities must be finite")
    if (predicted < 0).any() or (predicted > 1).any() or (baseline < 0).any() or (baseline > 1).any():
        raise ValueError("Prediction and baseline probabilities must be between zero and one")
    if not np.allclose(predicted.sum(axis=1), 1.0, atol=0.002):
        raise ValueError("Each three-way prediction must sum to one")
    if not np.allclose(baseline.sum(axis=1), 1.0, atol=0.002):
        raise ValueError("Each baseline probability triplet must sum to one")

    predicted_class = np.array(OUTCOMES)[np.argmax(predicted, axis=1)]
    if "rating_diff" in frame.columns:
        favourite_side = np.where(frame.rating_diff.to_numpy(dtype=float) >= 0, "H", "A")
    else:
        favourite_side = np.where(frame.p_home.to_numpy() >= frame.p_away.to_numpy(), "H", "A")
    actual_index = np.argmax(actual, axis=1)
    chosen_probability = np.clip(predicted[np.arange(len(frame)), actual_index], 1e-15, 1.0)
    metrics = {
        "sample_size": int(len(frame)),
        "brier_score": float(np.mean(np.sum((predicted - actual) ** 2, axis=1))),
        "baseline_brier_score": float(np.mean(np.sum((baseline - actual) ** 2, axis=1))),
        "multiclass_log_loss": float(-np.mean(np.log(chosen_probability))),
        "accuracy": float(np.mean(predicted_class == actual_labels)),
        "elo_favourite_win_share": float(np.mean(favourite_side == actual_labels)),
        "predicted_draw_rate": float(np.mean(predicted_class == "D")),
        "actual_draw_rate": float(np.mean(actual_labels == "D")),
        "mean_predicted_draw_probability": float(np.mean(predicted[:, 1])),
        "draw_probability_gap": float(np.mean(predicted[:, 1]) - np.mean(actual_labels == "D")),
    }

    calibration_rows = []
    bins = np.linspace(0, 1, 11)
    for outcome, col in zip(OUTCOMES, ["p_home", "p_draw", "p_away"]):
        local = frame[[col, "actual_outcome"]].copy()
        local["bin"] = pd.cut(local[col], bins=bins, include_lowest=True, labels=False)
        for bin_id, group in local.groupby("bin", observed=True):
            if group.empty:
                continue
            calibration_rows.append({
                "outcome": outcome,
                "probability_bin": int(bin_id),
                "predicted_probability": float(group[col].mean()),
                "observed_frequency": float((group.actual_outcome == outcome).mean()),
                "sample_size": int(len(group)),
            })
    return metrics, pd.DataFrame(calibration_rows)
