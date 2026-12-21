"""Leakage-aware Elo ratings, training-only parameter fitting and 3-way predictions."""
from __future__ import annotations
from dataclasses import dataclass
from itertools import product
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import softmax


@dataclass(frozen=True)
class EloConfig:
    k_factor: float = 24.0
    home_advantage: float = 60.0
    goal_diff_multiplier: bool = True


def goal_difference_multiplier(goal_diff: int) -> float:
    """Conservative multiplier: one-goal wins=1; larger margins grow logarithmically."""
    return 1.0 if abs(goal_diff) <= 1 else float(np.log(abs(goal_diff) + 1.0))


def expected_home_score(home_rating: float, away_rating: float, home_advantage: float) -> float:
    exponent = np.clip((away_rating - home_rating - home_advantage) / 400.0, -12, 12)
    return float(1.0 / (1.0 + 10.0 ** exponent))


def _outcome(row) -> float:
    if row.home_goals_ft > row.away_goals_ft:
        return 1.0
    if row.home_goals_ft == row.away_goals_ft:
        return 0.5
    return 0.0


def _simulate_training(matches: pd.DataFrame, config: EloConfig) -> tuple[float, list[dict]]:
    """Fit chronological Elo updates without leaking results between simultaneous fixtures."""
    ratings: dict[tuple[str, int], float] = {}
    losses, records = [], []
    ordered = matches.sort_values(["kickoff_utc", "match_id"])

    # Every fixture sharing an exact kickoff timestamp is predicted from the same
    # pre-kickoff ratings. Rating changes are applied only after the whole batch.
    for _, batch in ordered.groupby("kickoff_utc", sort=True, dropna=False):
        league_defaults: dict[str, float] = {}
        pending: list[dict] = []
        deltas: dict[tuple[str, int], float] = {}
        for row in batch.itertuples(index=False):
            league = str(row.league_shortcut)
            if league not in league_defaults:
                values = [v for (lg, _), v in ratings.items() if lg == league]
                league_defaults[league] = float(np.mean(values)) if values else 1500.0
            home_key, away_key = (league, int(row.home_team_id)), (league, int(row.away_team_id))
            rh = ratings.setdefault(home_key, league_defaults[league])
            ra = ratings.setdefault(away_key, league_defaults[league])
            expected = expected_home_score(rh, ra, config.home_advantage)
            actual = _outcome(row)
            losses.append((expected - actual) ** 2)
            gd = int(row.home_goals_ft) - int(row.away_goals_ft)
            multiplier = goal_difference_multiplier(gd) if config.goal_diff_multiplier else 1.0
            change = config.k_factor * multiplier * (actual - expected)
            deltas[home_key] = deltas.get(home_key, 0.0) + change
            deltas[away_key] = deltas.get(away_key, 0.0) - change
            pending.append({
                "match_id": int(row.match_id), "league_shortcut": league,
                "home_key": home_key, "away_key": away_key,
                "home_rating_before": rh, "away_rating_before": ra,
                "rating_diff": rh + config.home_advantage - ra,
                "actual": actual,
            })
        for key, delta in deltas.items():
            ratings[key] += delta
        for item in pending:
            records.append({
                "match_id": item["match_id"], "league_shortcut": item["league_shortcut"],
                "home_rating_before": item["home_rating_before"],
                "away_rating_before": item["away_rating_before"],
                "home_rating_after": ratings[item["home_key"]],
                "away_rating_after": ratings[item["away_key"]],
                "rating_diff": item["rating_diff"], "actual": item["actual"],
            })
    return (float(np.mean(losses)) if losses else np.inf), records

def fit_elo_parameters(matches: pd.DataFrame,
                        k_values=(12, 16, 20, 24, 28, 32, 36),
                        home_advantages=(30, 40, 50, 60, 70, 80, 90)) -> tuple[EloConfig, pd.DataFrame]:
    """Fit K and home bonus using only training-season chronological predictions."""
    if matches.empty:
        raise ValueError("No training matches available")
    best = (np.inf, EloConfig())
    for k, home in product(k_values, home_advantages):
        config = EloConfig(float(k), float(home), True)
        score, _ = _simulate_training(matches, config)
        if score < best[0]:
            best = (score, config)
    _, records = _simulate_training(matches, best[1])
    return best[1], pd.DataFrame(records)


def fit_probability_model(training_records: pd.DataFrame, train_matches: pd.DataFrame) -> dict[str, float]:
    """Fit a bounded 3-class softmax on training-only pre-match rating differences."""
    if training_records.empty:
        raise ValueError("No training-only pre-match ratings are available for probability fitting")
    joined = training_records.merge(train_matches[["match_id", "home_goals_ft", "away_goals_ft"]], on="match_id")
    if joined.empty:
        raise ValueError("Training ratings could not be joined to training match outcomes")
    diff = joined["rating_diff"].to_numpy(dtype=float)
    if not np.isfinite(diff).all():
        raise ValueError("Training rating differences contain non-finite values")
    actual = np.where(joined.home_goals_ft > joined.away_goals_ft, 0,
                      np.where(joined.home_goals_ft == joined.away_goals_ft, 1, 2))

    def objective(params):
        scale = np.exp(params[0])
        draw_intercept = params[1]
        scaled_diff = diff / scale
        # Draw likelihood is highest near rating parity and declines as the
        # pre-match strength gap grows. This permits draws to be the modal class;
        # a constant negative draw logit would make that mathematically impossible.
        draw_logit = draw_intercept - np.abs(scaled_diff)
        logits = np.column_stack([scaled_diff, draw_logit, -scaled_diff])
        probs = softmax(logits, axis=1)
        return float(-np.mean(np.log(np.clip(probs[np.arange(len(actual)), actual], 1e-12, 1.0))))

    result = minimize(
        objective,
        np.array([np.log(400.0), -0.25]),
        method="L-BFGS-B",
        bounds=[(np.log(50.0), np.log(1000.0)), (-4.0, 3.0)],
        options={"maxiter": 2000, "ftol": 1e-12},
    )
    if not np.isfinite(result.fun) or not np.isfinite(result.x).all():
        raise RuntimeError("Training-only probability optimisation returned non-finite parameters")
    params = {"scale": float(np.exp(result.x[0])), "draw_intercept": float(result.x[1])}
    if not 50.0 <= params["scale"] <= 1000.0 or not -4.0 <= params["draw_intercept"] <= 3.0:
        raise RuntimeError("Probability calibration parameters exceeded their documented bounds")
    return params


def probabilities(rating_diff: float, params: dict[str, float]) -> tuple[float, float, float]:
    if not np.isfinite(float(rating_diff)):
        raise ValueError("rating_diff must be finite")
    scale = float(params.get("scale", 400))
    draw_intercept = float(params.get("draw_intercept", -0.25))
    if not np.isfinite(scale) or scale <= 0 or not np.isfinite(draw_intercept):
        raise ValueError("Probability calibration parameters must be finite and scale must be positive")
    scaled_diff = float(rating_diff) / scale
    draw_logit = draw_intercept - abs(scaled_diff)
    p = softmax(np.array([scaled_diff, draw_logit, -scaled_diff]))
    return float(p[0]), float(p[1]), float(p[2])


def build_ratings_and_predictions(matches: pd.DataFrame, config: EloConfig, probability_params: dict[str, float],
                                  training_rates: tuple[float, float, float] | dict[str, tuple[float, float, float]]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Predict simultaneous fixtures from shared pre-kickoff ratings, then update Elo.

    The historical baseline may be a single pooled tuple for backwards compatibility,
    or a per-league mapping. The production service always passes per-league rates.
    """
    ratings: dict[tuple[str, int], float] = {}
    rating_rows, prediction_rows = [], []
    ordered = matches.sort_values(["kickoff_utc", "match_id"])

    for _, batch in ordered.groupby("kickoff_utc", sort=True, dropna=False):
        league_defaults: dict[str, float] = {}
        pending_updates: list[dict] = []
        deltas: dict[tuple[str, int], float] = {}

        # First pass: every prediction is created from the same pre-kickoff state.
        for row in batch.itertuples(index=False):
            league = str(row.league_shortcut)
            if league not in league_defaults:
                league_values = [v for (lg, _), v in ratings.items() if lg == league]
                league_defaults[league] = float(np.mean(league_values)) if league_values else 1500.0
            home_key = (league, int(row.home_team_id))
            away_key = (league, int(row.away_team_id))
            rh = ratings.setdefault(home_key, league_defaults[league])
            ra = ratings.setdefault(away_key, league_defaults[league])
            diff = rh + config.home_advantage - ra
            ph, pd_, pa = probabilities(diff, probability_params)
            if isinstance(training_rates, dict):
                baseline = training_rates.get(league, training_rates.get("_default", (1 / 3, 1 / 3, 1 / 3)))
            else:
                baseline = training_rates
            if len(baseline) != 3 or not np.isfinite(np.asarray(baseline, dtype=float)).all() or not np.isclose(sum(baseline), 1.0, atol=1e-8):
                raise ValueError(f"Invalid historical baseline probabilities for {league}: {baseline}")
            finished = bool(row.is_finished) and pd.notna(row.home_goals_ft) and pd.notna(row.away_goals_ft)
            actual_outcome = None
            if finished:
                actual_outcome = "H" if row.home_goals_ft > row.away_goals_ft else "D" if row.home_goals_ft == row.away_goals_ft else "A"
            prediction_rows.append({
                "match_id": int(row.match_id), "rating_diff": diff, "p_home": ph, "p_draw": pd_, "p_away": pa,
                "baseline_home": baseline[0], "baseline_draw": baseline[1], "baseline_away": baseline[2],
                "predicted_outcome": ("H", "D", "A")[int(np.argmax([ph, pd_, pa]))],
                "actual_outcome": actual_outcome,
                "is_test": int(row.season_start_year) >= 2019,
                "predicted_home_goals": None, "predicted_away_goals": None,
            })
            if not finished:
                continue
            goal_diff = int(row.home_goals_ft) - int(row.away_goals_ft)
            actual = _outcome(row)
            multiplier = goal_difference_multiplier(goal_diff) if config.goal_diff_multiplier else 1.0
            change = config.k_factor * multiplier * (actual - expected_home_score(rh, ra, config.home_advantage))
            deltas[home_key] = deltas.get(home_key, 0.0) + change
            deltas[away_key] = deltas.get(away_key, 0.0) - change
            pending_updates.append({
                "match_id": int(row.match_id), "home_key": home_key, "away_key": away_key,
                "home_before": rh, "away_before": ra,
            })

        # Second pass: apply all results only after all same-kickoff predictions exist.
        for key, delta in deltas.items():
            ratings[key] += delta
        for item in pending_updates:
            rating_rows.extend([
                {"team_id": item["home_key"][1], "match_id": item["match_id"],
                 "rating_before": item["home_before"], "rating_after": ratings[item["home_key"]],
                 "k_factor": config.k_factor},
                {"team_id": item["away_key"][1], "match_id": item["match_id"],
                 "rating_before": item["away_before"], "rating_after": ratings[item["away_key"]],
                 "k_factor": config.k_factor},
            ])

    return pd.DataFrame(rating_rows), pd.DataFrame(prediction_rows)

def training_outcome_rates(train_matches: pd.DataFrame) -> tuple[float, float, float]:
    """Historical home/draw/away outcome proportions for the supplied sample."""
    complete = train_matches.loc[
        train_matches.is_finished.astype(bool)
        & train_matches.home_goals_ft.notna()
        & train_matches.away_goals_ft.notna()
    ]
    if complete.empty:
        return (1 / 3, 1 / 3, 1 / 3)
    h = int((complete.home_goals_ft > complete.away_goals_ft).sum())
    d = int((complete.home_goals_ft == complete.away_goals_ft).sum())
    a = int((complete.home_goals_ft < complete.away_goals_ft).sum())
    total = h + d + a
    return h / total, d / total, a / total


def training_outcome_rates_by_league(train_matches: pd.DataFrame) -> dict[str, tuple[float, float, float]]:
    """Fit independent historical baselines for BL1 and BL2 using training years only."""
    if "league_shortcut" not in train_matches.columns:
        raise ValueError("league_shortcut is required to compute league-specific baselines")
    if train_matches.empty:
        raise ValueError("Training matches are required to compute historical baselines")
    overall = training_outcome_rates(train_matches)
    rates = {"_default": overall}
    for league, group in train_matches.groupby("league_shortcut", sort=True):
        rates[str(league)] = training_outcome_rates(group)
    return rates
