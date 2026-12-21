"""Vectorized Poisson Monte Carlo season simulation."""
from __future__ import annotations
from datetime import datetime, timezone
import numpy as np
import pandas as pd
from sqlalchemy import text

from src.config import DEFAULT_SIMULATIONS
from src.analytics.standings import calculate_standings, matchday_cutoff, matches_as_of_matchday


def expected_goals_from_elo(rating_diff: float, league_total_goals: float) -> tuple[float, float]:
    """Split league-average total goals using Elo-derived expected goal share."""
    if not np.isfinite(float(rating_diff)):
        raise ValueError("rating_diff must be finite")
    if not np.isfinite(float(league_total_goals)) or float(league_total_goals) <= 0:
        raise ValueError("league_total_goals must be finite and positive")
    total = float(league_total_goals)
    share_home = 1.0 / (1.0 + np.exp(-np.clip(float(rating_diff) / 400.0, -8, 8)))
    # A small floor avoids a zero-goal distribution for a very large Elo gap,
    # then rescale so the expected total remains exactly the observed league mean.
    floor = min(0.05, total / 2.0)
    home_mean = max(floor, total * share_home)
    away_mean = max(floor, total * (1.0 - share_home))
    normalizer = total / (home_mean + away_mean)
    return home_mean * normalizer, away_mean * normalizer


def _fractional_rank_shares(points: np.ndarray, goals_for: np.ndarray, goals_against: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return title/top-four/bottom-three shares without inventing random tie-breaks.

    Inputs are simulations x teams. Teams tied on points, goal difference and
    goals scored split any affected title/top-four/relegation slots fractionally.
    This preserves probability mass (1, 4 and 3 slots respectively).
    """
    if points.ndim != 2 or goals_for.shape != points.shape or goals_against.shape != points.shape:
        raise ValueError("Simulation standings arrays must have the same 2-D shape")
    n_sims, n_teams = points.shape
    if n_teams == 0:
        raise ValueError("At least one team is required for ranking")

    goal_difference = goals_for - goals_against
    order = np.lexsort((-goals_for, -goal_difference, -points), axis=1)
    sorted_points = np.take_along_axis(points, order, axis=1)
    sorted_gd = np.take_along_axis(goal_difference, order, axis=1)
    sorted_gf = np.take_along_axis(goals_for, order, axis=1)

    positions = np.broadcast_to(np.arange(n_teams, dtype=np.int32), (n_sims, n_teams))
    starts = np.ones((n_sims, n_teams), dtype=bool)
    starts[:, 1:] = (
        (sorted_points[:, 1:] != sorted_points[:, :-1])
        | (sorted_gd[:, 1:] != sorted_gd[:, :-1])
        | (sorted_gf[:, 1:] != sorted_gf[:, :-1])
    )
    group_start = np.maximum.accumulate(np.where(starts, positions, 0), axis=1)

    ends = np.ones((n_sims, n_teams), dtype=bool)
    ends[:, :-1] = starts[:, 1:]
    end_markers = np.where(ends, positions + 1, n_teams)
    group_end = np.flip(
        np.minimum.accumulate(np.flip(end_markers, axis=1), axis=1),
        axis=1,
    )
    group_size = np.maximum(group_end - group_start, 1)

    title_slots = np.clip(np.minimum(group_end, 1) - group_start, 0, group_size)
    top4_slots = np.clip(np.minimum(group_end, min(4, n_teams)) - group_start, 0, group_size)
    bottom_start = max(0, n_teams - 3)
    relegation_slots = np.clip(group_end - np.maximum(group_start, bottom_start), 0, group_size)

    sorted_title = title_slots / group_size
    sorted_top4 = top4_slots / group_size
    sorted_relegation = relegation_slots / group_size

    title = np.zeros((n_sims, n_teams), dtype=float)
    top4 = np.zeros_like(title)
    relegation = np.zeros_like(title)
    np.put_along_axis(title, order, sorted_title, axis=1)
    np.put_along_axis(top4, order, sorted_top4, axis=1)
    np.put_along_axis(relegation, order, sorted_relegation, axis=1)
    return title, top4, relegation


def simulate_season(matches: pd.DataFrame, ratings: dict[int, float], league_shortcut: str,
                    season_start_year: int, as_of_matchday: int, n_sims: int = DEFAULT_SIMULATIONS,
                    seed: int = 42, home_advantage: float = 60.0,
                    prior_total_goals: float | None = None,
                    forced_results: dict[int, tuple[int, int]] | None = None) -> pd.DataFrame:
    """Simulate remaining fixtures; optional forced results support in-memory what-if play.

    ``forced_results`` maps a remaining ``match_id`` to a fixed (home_goals,
    away_goals) scoreline. It never changes the source DataFrame or persists any
    result to PostgreSQL. Random draws are still consumed for a forced fixture
    so all later fixtures retain common random numbers versus the baseline.
    """
    if n_sims <= 0:
        raise ValueError("n_sims must be positive")
    if as_of_matchday < 0:
        raise ValueError("as_of_matchday must be zero or greater")
    if not np.isfinite(float(home_advantage)):
        raise ValueError("home_advantage must be finite")
    season = matches.loc[(matches.league_shortcut == league_shortcut) & (matches.season_start_year == season_start_year)].copy()
    if season.empty:
        raise ValueError("No fixtures found for the selected league and season")
    teams = sorted(set(season.home_team_id.astype(int)) | set(season.away_team_id.astype(int)))
    team_index = {team: i for i, team in enumerate(teams)}
    # Use one cutoff definition for both dashboard tables and simulations. It
    # includes all completed fixtures that had actually kicked off by the end
    # of the selected matchday, but excludes later-played postponed fixtures.
    snapshot_cutoff = matchday_cutoff(season, as_of_matchday)
    played = matches_as_of_matchday(season, as_of_matchday)
    played_ids = set(played.match_id.astype(int))
    remaining = season.loc[~season.match_id.astype(int).isin(played_ids)].sort_values(["kickoff_utc", "match_id"])
    base_table = calculate_standings(played)
    n_teams = len(teams)
    base_points = np.zeros(n_teams, dtype=float)
    base_gf = np.zeros(n_teams, dtype=float)
    base_ga = np.zeros(n_teams, dtype=float)
    for row in base_table.itertuples(index=False):
        i = team_index[int(row.team_id)]
        base_points[i], base_gf[i], base_ga[i] = row.points, row.gf, row.ga

    completed_as_of = played
    prior_goals = float(prior_total_goals) if prior_total_goals is not None else 2.7
    if not np.isfinite(prior_goals) or prior_goals <= 0:
        prior_goals = 2.7
    observed_count = int(len(completed_as_of))
    observed_total = float((completed_as_of.home_goals_ft + completed_as_of.away_goals_ft).sum()) if observed_count else 0.0
    # Twenty-match prior stabilizes matchday 0/1 estimates without using future results.
    prior_strength = 20.0
    total_goals = (observed_total + prior_goals * prior_strength) / (observed_count + prior_strength)
    rng = np.random.default_rng(seed)
    forced = {}
    for raw_match_id, raw_score in (forced_results or {}).items():
        if len(raw_score) != 2:
            raise ValueError("Each forced result must contain home and away goals")
        home_score, away_score = int(raw_score[0]), int(raw_score[1])
        if home_score < 0 or away_score < 0:
            raise ValueError("Forced scenario scores cannot be negative")
        forced[int(raw_match_id)] = (home_score, away_score)
    applied_forced: set[int] = set()
    points = np.repeat(base_points[None, :], n_sims, axis=0)
    gf = np.repeat(base_gf[None, :], n_sims, axis=0)
    ga = np.repeat(base_ga[None, :], n_sims, axis=0)

    league_average_rating = float(np.mean(list(ratings.values()))) if ratings else 1500.0
    for fixture in remaining.itertuples(index=False):
        home_id, away_id = int(fixture.home_team_id), int(fixture.away_team_id)
        hi, ai = team_index[home_id], team_index[away_id]
        rating_diff = float(ratings.get(home_id, league_average_rating)) + home_advantage - float(ratings.get(away_id, league_average_rating))
        lambda_home, lambda_away = expected_goals_from_elo(rating_diff, total_goals)
        # Always draw first, even for a forced fixture, to keep random streams
        # aligned with the baseline simulation for all subsequent fixtures.
        home_goals = rng.poisson(lambda_home, size=n_sims)
        away_goals = rng.poisson(lambda_away, size=n_sims)
        match_id = int(fixture.match_id)
        if match_id in forced:
            forced_home, forced_away = forced[match_id]
            home_goals = np.full(n_sims, forced_home, dtype=np.int16)
            away_goals = np.full(n_sims, forced_away, dtype=np.int16)
            applied_forced.add(match_id)
        gf[:, hi] += home_goals; ga[:, hi] += away_goals
        gf[:, ai] += away_goals; ga[:, ai] += home_goals
        points[:, hi] += np.where(home_goals > away_goals, 3, np.where(home_goals == away_goals, 1, 0))
        points[:, ai] += np.where(away_goals > home_goals, 3, np.where(home_goals == away_goals, 1, 0))

    missing_forced = set(forced) - applied_forced
    if missing_forced:
        raise ValueError(
            "Scenario fixture is not among the remaining fixtures for this snapshot: "
            + ", ".join(str(match_id) for match_id in sorted(missing_forced))
        )

    title_share, top4_share, relegation_share = _fractional_rank_shares(points, gf, ga)
    return pd.DataFrame({
        "league_shortcut": league_shortcut,
        "season_start_year": season_start_year,
        "as_of_matchday": as_of_matchday,
        "team_id": teams,
        "expected_points": points.mean(axis=0).round(2),
        "p_title": title_share.mean(axis=0),
        "p_top4": top4_share.mean(axis=0),
        "p_relegation": relegation_share.mean(axis=0),
        "n_sims": n_sims,
        "run_at": datetime.now(timezone.utc),
    })


def simulate_from_database(engine, league: str, season: int, as_of_matchday: int,
                            n_sims: int = DEFAULT_SIMULATIONS, seed: int = 42,
                            home_advantage: float | None = None,
                            forced_results: dict[int, tuple[int, int]] | None = None) -> pd.DataFrame:
    """Calculate one snapshot from PostgreSQL without writing any rows."""
    import json
    from src.config import ROOT

    matches = pd.read_sql(
        text("SELECT * FROM fact_match WHERE league_shortcut=:league AND season_start_year=:season"),
        engine, params={"league": league, "season": season},
    )
    snapshot_cutoff = matchday_cutoff(matches, as_of_matchday)
    rating_frame = pd.read_sql(text("""
        SELECT DISTINCT ON (e.team_id) e.team_id,e.rating_after
        FROM elo_rating e JOIN fact_match m ON m.match_id=e.match_id
        WHERE m.league_shortcut=:league
          AND (m.season_start_year<:season OR
               (m.season_start_year=:season AND :snapshot_cutoff IS NOT NULL
                AND m.kickoff_utc<=:snapshot_cutoff))
        ORDER BY e.team_id,m.kickoff_utc DESC,m.match_id DESC
    """), engine, params={"league": league, "season": season, "snapshot_cutoff": snapshot_cutoff})
    ratings = dict(zip(rating_frame.team_id.astype(int), rating_frame.rating_after.astype(float)))
    prior_row = pd.read_sql(text("""
        SELECT AVG(home_goals_ft+away_goals_ft) AS prior_total_goals
        FROM fact_match
        WHERE league_shortcut=:league AND season_start_year BETWEEN :first_year AND :last_year
          AND is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL
    """), engine, params={"league": league, "first_year": max(2010, season-5), "last_year": season-1}).iloc[0]
    prior_total_goals = float(prior_row.prior_total_goals) if pd.notna(prior_row.prior_total_goals) else 2.7
    if home_advantage is None:
        config_path = ROOT / "reports" / "model_config.json"
        try:
            home_advantage = float(json.loads(config_path.read_text(encoding="utf-8")).get("home_advantage", 60.0))
        except (OSError, ValueError, TypeError):
            home_advantage = 60.0
    return simulate_season(
        matches, ratings, league, season, as_of_matchday, n_sims, seed,
        home_advantage=float(home_advantage), prior_total_goals=prior_total_goals,
        forced_results=forced_results,
    )


def run_and_persist(engine, league: str, season: int, as_of_matchday: int,
                    n_sims: int = DEFAULT_SIMULATIONS, seed: int = 42,
                    home_advantage: float | None = None) -> pd.DataFrame:
    """Calculate and transactionally replace one saved historical snapshot."""
    result = simulate_from_database(
        engine, league, season, as_of_matchday, n_sims=n_sims,
        seed=seed, home_advantage=home_advantage,
    )
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM sim_results WHERE league_shortcut=:l AND season_start_year=:s AND as_of_matchday=:d"),
                     {"l": league, "s": season, "d": as_of_matchday})
        result.to_sql("sim_results", conn, if_exists="append", index=False, method="multi")
    return result
