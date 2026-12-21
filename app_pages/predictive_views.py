"""Small pure helpers for the interactive predictive-analytics pages."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import poisson


def scoreline_matrix(home_mean: float, away_mean: float, max_goals: int = 7) -> tuple[pd.DataFrame, float, float]:
    """Return an independent-Poisson exact-score matrix and unshown marginal tails."""
    home_mean = float(home_mean)
    away_mean = float(away_mean)
    if not np.isfinite(home_mean) or not np.isfinite(away_mean) or home_mean < 0 or away_mean < 0:
        raise ValueError("Expected goals must be finite and non-negative")
    if not isinstance(max_goals, int) or max_goals < 1 or max_goals > 15:
        raise ValueError("max_goals must be an integer between 1 and 15")
    goals = np.arange(max_goals + 1)
    matrix = np.outer(poisson.pmf(goals, home_mean), poisson.pmf(goals, away_mean))
    return (
        pd.DataFrame(matrix, index=goals, columns=goals),
        max(0.0, 1.0 - float(poisson.cdf(max_goals, home_mean))),
        max(0.0, 1.0 - float(poisson.cdf(max_goals, away_mean))),
    )


def poisson_goal_markets(home_mean: float, away_mean: float) -> dict[str, float]:
    """Probabilities derived from the two independent Poisson goal distributions."""
    home_mean = float(home_mean)
    away_mean = float(away_mean)
    if not np.isfinite(home_mean) or not np.isfinite(away_mean) or home_mean < 0 or away_mean < 0:
        raise ValueError("Expected goals must be finite and non-negative")
    total = home_mean + away_mean
    return {
        "Over 1.5 goals": float(1.0 - poisson.cdf(1, total)),
        "Over 2.5 goals": float(1.0 - poisson.cdf(2, total)),
        "Over 3.5 goals": float(1.0 - poisson.cdf(3, total)),
        "Both teams score": float((1.0 - np.exp(-home_mean)) * (1.0 - np.exp(-away_mean))),
    }


def cumulative_team_series(matches: pd.DataFrame, metric: str = "points") -> pd.DataFrame:
    """Build matchday-level cumulative totals for every club from fact_team_match rows."""
    required = {"team_id", "team_name", "matchday", metric}
    missing = required.difference(matches.columns)
    if missing:
        raise ValueError(f"Missing matchday series columns: {sorted(missing)}")
    clean = matches.dropna(subset=["team_id", "team_name", "matchday", metric]).copy()
    if clean.empty:
        return pd.DataFrame(columns=["team_id", "team_name", "matchday", "value"])
    clean[metric] = pd.to_numeric(clean[metric], errors="coerce")
    clean["matchday"] = pd.to_numeric(clean["matchday"], errors="coerce")
    clean = clean.dropna(subset=[metric, "matchday"])
    grouped = (
        clean.groupby(["team_id", "team_name", "matchday"], as_index=False)[metric]
        .sum()
        .sort_values(["team_id", "matchday"])
    )
    grouped["value"] = grouped.groupby("team_id")[metric].cumsum()
    return grouped[["team_id", "team_name", "matchday", "value"]]
