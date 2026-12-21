"""CLI for reproducible historical/selected-matchday simulations from PostgreSQL."""
from __future__ import annotations
import argparse
import json
from src.database.connection import get_engine
from src.models.simulation import run_and_persist


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--league", choices=["bl1", "bl2"], required=True)
    parser.add_argument("--season", type=int, required=True)
    parser.add_argument("--matchday", type=int, required=True)
    parser.add_argument("--simulations", type=int, default=10_000)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    result = run_and_persist(get_engine(), args.league, args.season, args.matchday, args.simulations, args.seed)
    print(result.to_json(orient="records", indent=2, date_format="iso"))


if __name__ == "__main__":
    main()
