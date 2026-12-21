"""Refresh and load one current Bundesliga season without rerunning the full pipeline.

Default target: 1. Bundesliga 2026/27 (season start year 2026).
This performs four paced OpenLigaDB reads and upserts only that league-season.
It does not rebuild Elo ratings, model predictions or season simulations.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import MetaData, Table
from sqlalchemy.dialects.postgresql import insert as pg_insert

from src.config import RAW_DIR, REPORTS_DIR
from src.database.connection import get_engine
from src.database.loader import load_season
from src.extract.client import OpenLigaDBClient
from src.transform.parser import parse_official_table, parse_season


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _load_references(engine, league: str, season: int, teams: list[dict], scorers: list[dict]) -> tuple[int, int]:
    metadata = MetaData()
    team_table = Table("ref_available_team", metadata, autoload_with=engine)
    scorer_table = Table("ref_goal_getter", metadata, autoload_with=engine)
    team_rows = []
    for item in teams:
        team_id = _int(item.get("teamId"))
        if team_id is None:
            continue
        team_rows.append({
            "league_shortcut": league, "season_start_year": season, "team_id": team_id,
            "team_name": item.get("teamName"), "short_name": item.get("shortName"),
            "team_icon_url": item.get("teamIconUrl"), "team_group_name": item.get("teamGroupName"),
            "tla": item.get("tla"), "wikidata_id": item.get("wikidataId"),
            "raw_record": item, "fetched_at": datetime.now(timezone.utc),
        })
    scorer_rows = []
    for item in scorers:
        player_id = _int(item.get("goalGetterID", item.get("goalGetterId")))
        count = _int(item.get("goalCount"))
        if player_id is None or count is None:
            continue
        scorer_rows.append({
            "league_shortcut": league, "season_start_year": season,
            "goal_getter_id": player_id, "goal_getter_name": item.get("goalGetterName"),
            "goal_count": max(0, count), "raw_record": item,
            "fetched_at": datetime.now(timezone.utc),
        })
    with engine.begin() as conn:
        if team_rows:
            stmt = pg_insert(team_table).values(team_rows)
            excluded = stmt.excluded
            conn.execute(stmt.on_conflict_do_update(
                index_elements=[team_table.c.league_shortcut, team_table.c.season_start_year, team_table.c.team_id],
                set_={key: getattr(excluded, key) for key in (
                    "team_name", "short_name", "team_icon_url", "team_group_name", "tla", "wikidata_id", "raw_record", "fetched_at"
                )},
            ))
        if scorer_rows:
            stmt = pg_insert(scorer_table).values(scorer_rows)
            excluded = stmt.excluded
            conn.execute(stmt.on_conflict_do_update(
                index_elements=[scorer_table.c.league_shortcut, scorer_table.c.season_start_year, scorer_table.c.goal_getter_id],
                set_={key: getattr(excluded, key) for key in ("goal_getter_name", "goal_count", "raw_record", "fetched_at")},
            ))
    return len(team_rows), len(scorer_rows)


def _int(value: Any) -> int | None:
    try:
        return int(value) if value is not None and str(value).strip() != "" else None
    except (TypeError, ValueError):
        return None


def validate_bl1_season_payload(match_count: int, team_count: int, official_row_count: int, allow_partial: bool = False) -> None:
    """Fail before writes unless the first-division season and table snapshot are complete."""
    if allow_partial:
        return
    problems = []
    if int(match_count) != 306:
        problems.append(f"fixtures={match_count} (expected 306)")
    if int(team_count) != 18:
        problems.append(f"clubs={team_count} (expected 18)")
    if int(official_row_count) != 18:
        problems.append(f"official_table_rows={official_row_count} (expected 18)")
    if problems:
        raise RuntimeError(
            "1. Bundesliga season refresh is incomplete: " + "; ".join(problems) + ". "
            "No raw files or database rows were changed. Check the provider response and retry. "
            "--allow-partial is available only for a deliberate manual partial import."
        )


def refresh_current_season(league: str = "bl1", season: int = 2026, allow_partial: bool = False) -> dict[str, Any]:
    client = OpenLigaDBClient()
    # The client enforces API_MIN_INTERVAL_SECONDS between network requests.
    matches = client.fetch_season(league, season, refresh=True)
    official = client.fetch_official_table(league, season, refresh=True)
    teams = client.fetch_available_teams(league, season, refresh=True)
    scorers = client.fetch_goal_getters(league, season, refresh=True)

    if not isinstance(matches, list) or not matches:
        raise RuntimeError("OpenLigaDB returned no season fixture list; no database rows were changed.")
    if not isinstance(official, list):
        official = []
    if not isinstance(teams, list):
        teams = []
    if not isinstance(scorers, list):
        scorers = []

    parsed = parse_season(matches, league, season)
    match_count = len(parsed["matches"])
    team_ids = {int(row["team_id"]) for row in parsed["teams"]}
    # First Bundesliga is an 18-club, 306-fixture competition. Refuse a partial season
    # payload by default; --allow-partial exists for exceptional in-season provider gaps.
    if league == "bl1" and (len(team_ids) != 18 or match_count != 306) and not allow_partial:
        raise RuntimeError(
            f"Season payload is incomplete (fixtures={match_count}, clubs={len(team_ids)}; expected 306/18). "
            "No database rows were changed. Re-run later or pass --allow-partial only after reviewing the source."
        )
    official_rows = parse_official_table(official, league, season) if official else None
    if league == "bl1":
        validate_bl1_season_payload(match_count, len(team_ids), len(official_rows or []), allow_partial)
        if official_rows and any(row.get("official_data_status") != "VALID" for row in official_rows):
            raise RuntimeError(
                "OpenLigaDB returned an unusable all-zero standings snapshot. "
                "No raw files or database rows were changed; retry after the provider updates its table."
            )
        if official_rows and {int(row["team_id"]) for row in official_rows} != team_ids:
            raise RuntimeError(
                "Official standings team IDs do not match the 18 teams in the fixture payload. "
                "No raw files or database rows were changed."
            )

    # Persist verified responses only after payload shape and completeness checks pass.
    _write_json(RAW_DIR / f"{league}_{season}.json", matches)
    if official:
        _write_json(RAW_DIR / f"{league}_{season}_official_table.json", official)
    ref_dir = RAW_DIR / league / str(season)
    _write_json(ref_dir / "available_teams.json", teams)
    _write_json(ref_dir / "goal_getters.json", scorers)

    engine = get_engine()
    load_counts = load_season(engine, parsed, league, season, official_rows if official_rows else None)
    ref_team_count, ref_scorer_count = _load_references(engine, league, season, teams, scorers)

    completed = sum(1 for row in parsed["matches"] if row["is_finished"] and row["home_goals_ft"] is not None and row["away_goals_ft"] is not None)
    max_matchday = max((int(row["matchday"]) for row in parsed["matches"] if row["matchday"] is not None), default=0)
    result = {
        "status": "SUCCESS", "league": league, "season_start_year": season,
        "season_label": f"{season}/{str(season + 1)[-2:]}", "fixtures_loaded": match_count,
        "clubs_loaded": len(team_ids), "completed_scored_matches": completed,
        "max_matchday": max_matchday, "official_table_rows": len(official_rows or []),
        "available_team_rows": ref_team_count, "goal_getter_rows": ref_scorer_count,
        "database_load_counts": load_counts, "refreshed_at_utc": datetime.now(timezone.utc).isoformat(),
        "note": "Only this league-season and its reference rows were upserted. Elo, model predictions and simulations were not rerun.",
    }
    _write_json(REPORTS_DIR / "current_season_refresh.json", result)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Refresh one current Bundesliga season from OpenLigaDB.")
    parser.add_argument("--league", default="bl1")
    parser.add_argument("--season", type=int, default=2026, help="Season start year; 2026 means 2026/27")
    parser.add_argument("--allow-partial", action="store_true", help="Allow fewer than 306 fixtures / 18 clubs after manual source review")
    args = parser.parse_args()
    print(json.dumps(refresh_current_season(args.league, args.season, args.allow_partial), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
