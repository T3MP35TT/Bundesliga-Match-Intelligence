"""Backfill 10,000-run snapshots for every selected-season matchday."""
from __future__ import annotations
import argparse
import json
from sqlalchemy import text
from src.database.connection import get_engine
from src.models.simulation import run_and_persist


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--league", choices=["bl1", "bl2"], required=True)
    parser.add_argument("--season", type=int, required=True)
    parser.add_argument("--simulations", type=int, default=10_000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--start-matchday", type=int, default=0)
    args = parser.parse_args()
    if args.simulations <= 0:
        parser.error("--simulations must be positive")
    engine = get_engine()
    with engine.connect() as conn:
        max_day = conn.execute(text("SELECT MAX(matchday) FROM fact_match WHERE league_shortcut=:league AND season_start_year=:season"),
                               {"league": args.league, "season": args.season}).scalar_one()
    if max_day is None:
        raise RuntimeError("No fixtures found for the requested season")
    max_day = int(max_day)
    if not 0 <= args.start_matchday <= max_day:
        parser.error(f"--start-matchday must be between 0 and {max_day}")
    written = {}
    for day in range(args.start_matchday, max_day + 1):
        result = run_and_persist(engine, args.league, args.season, day,
                                 n_sims=args.simulations, seed=args.seed + day)
        if len(result) != 18:
            raise RuntimeError(f"Matchday {day}: expected 18 teams, got {len(result)}")
        written[str(day)] = len(result)
    print(json.dumps(written, indent=2))


if __name__ == "__main__":
    main()
