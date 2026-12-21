"""Backfill additional OpenLigaDB metadata from cached raw JSON without reloading facts.

This script updates only additive source-metadata columns and inserts the normalized
match-result/group/result-type reference rows. It does not alter full-time scores,
goal rows (except source comments), official tables, Elo, predictions or simulations.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import MetaData, Table, text  # noqa: E402
from sqlalchemy.dialects.postgresql import insert as pg_insert  # noqa: E402

from src.config import LEAGUES, RAW_DIR, SEASONS  # noqa: E402
from src.database.connection import get_engine, execute_schema  # noqa: E402
from src.transform.parser import (  # noqa: E402
    parse_available_group, parse_match_results, parse_result_type_catalog, _int,
)


def _read_json(path: Path) -> Any:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _upsert_many(conn, table: Table, rows: list[dict], key_columns: list[str]) -> int:
    if not rows:
        return 0
    # PostgreSQL cannot update the same ON CONFLICT target twice in one INSERT.
    # Keep the last source row for each natural key before batching.
    unique_rows: dict[tuple[Any, ...], dict] = {}
    for row in rows:
        unique_rows[tuple(row.get(column) for column in key_columns)] = row
    rows = list(unique_rows.values())
    total = 0
    # Keep statement sizes reasonable for psycopg2 and large history files.
    for offset in range(0, len(rows), 1500):
        batch = rows[offset:offset + 1500]
        statement = pg_insert(table).values(batch)
        update_columns = [column.name for column in table.columns if column.name not in key_columns]
        conn.execute(statement.on_conflict_do_update(
            index_elements=[table.c[name] for name in key_columns],
            set_={name: getattr(statement.excluded, name) for name in update_columns},
        ))
        total += len(batch)
    return total


def backfill(engine=None, raw_dir: Path = RAW_DIR) -> dict[str, int]:
    engine = engine or get_engine()
    # Safe for direct command-line use as well as installer use. The migration is additive/idempotent.
    execute_schema(engine)
    metadata = MetaData()
    table_names = [
        "fact_match", "fact_goal", "fact_match_result", "ref_available_group",
        "ref_result_type", "ref_competition_season", "dim_team", "ref_available_team",
    ]
    tables = {name: Table(name, metadata, autoload_with=engine) for name in table_names}
    counts = {
        "raw_season_files": 0, "matches_metadata_updated": 0,
        "match_result_rows_upserted": 0, "groups_upserted": 0,
        "result_types_upserted": 0, "competition_season_rows_upserted": 0,
        "goal_comments_updated": 0, "invalid_raw_matches_skipped": 0,
    }

    match_updates: list[dict] = []
    goal_updates: list[dict] = []
    match_result_rows: list[dict] = []
    group_rows: list[dict] = []
    result_type_rows: dict[int, dict] = {}
    competition_rows: dict[tuple[str, int], dict] = {}

    for league in LEAGUES:
        for season in SEASONS:
            path = Path(raw_dir) / f"{league}_{season}.json"
            raw_matches = _read_json(path)
            if not isinstance(raw_matches, list):
                continue
            counts["raw_season_files"] += 1
            for raw_match in raw_matches:
                if not isinstance(raw_match, dict):
                    continue
                match_id = _int(raw_match.get("matchID"))
                if match_id is None:
                    counts["invalid_raw_matches_skipped"] += 1
                    continue
                # Metadata update only: retain all existing score, status, kickoff and FK values.
                group = raw_match.get("group") or {}
                match_updates.append({
                    "match_id": match_id,
                    "group_name": group.get("groupName"),
                    "group_id": _int(group.get("groupID")),
                    "source_league_id": _int(raw_match.get("leagueId")),
                    "source_league_name": raw_match.get("leagueName"),
                    "timezone_id": raw_match.get("timeZoneID"),
                })
                match_result_rows.extend(parse_match_results(raw_match))
                group_row = parse_available_group(raw_match, league, season)
                if group_row:
                    group_rows.append(group_row)

                for goal in raw_match.get("goals") or []:
                    if isinstance(goal, dict) and _int(goal.get("goalID")) is not None:
                        goal_updates.append({
                            "goal_id": _int(goal.get("goalID")),
                            "event_comment": goal.get("comment"),
                        })

                league_id = _int(raw_match.get("leagueId"))
                if league_id is not None:
                    key = (league, int(season))
                    competition_rows[key] = {
                        "league_shortcut": league,
                        "season_start_year": int(season),
                        "source_league_id": league_id,
                        "source_league_name": raw_match.get("leagueName"),
                        "source_league_season": _int(raw_match.get("leagueSeason")),
                        "raw_record": {
                            "leagueId": raw_match.get("leagueId"),
                            "leagueName": raw_match.get("leagueName"),
                            "leagueSeason": raw_match.get("leagueSeason"),
                            "leagueShortcut": raw_match.get("leagueShortcut"),
                        },
                    }

    # Matchday endpoint snapshots can fill groups not represented by a fixture in the
    # season-level response (for example an empty or unusual competition group).
    for league in LEAGUES:
        for season in SEASONS:
            groups_path = Path(raw_dir) / league / str(season) / "available_groups.json"
            groups_payload = _read_json(groups_path)
            if not isinstance(groups_payload, list):
                continue
            for group in groups_payload:
                if not isinstance(group, dict):
                    continue
                order_id = _int(group.get("groupOrderID") or group.get("groupOrderId"))
                if order_id is None:
                    continue
                group_rows.append({
                    "league_shortcut": league,
                    "season_start_year": int(season),
                    "group_order_id": order_id,
                    "group_id": _int(group.get("groupID")),
                    "group_name": group.get("groupName"),
                    "raw_record": group,
                })

    # Optional global result-type catalogue. If it has not been downloaded yet,
    # the migration still uses resultTypeKind embedded in the original match JSON.
    global_types = _read_json(Path(raw_dir) / "_reference" / "result_types.json")
    if isinstance(global_types, list):
        result_type_rows = {
            row["result_type_id"]: row for row in parse_result_type_catalog(global_types)
        }

    with engine.begin() as conn:
        existing_match_ids = set(conn.execute(text("SELECT match_id FROM fact_match")).scalars().all())
        match_updates = [row for row in match_updates if row["match_id"] in existing_match_ids]
        match_result_rows = [row for row in match_result_rows if row["match_id"] in existing_match_ids]
        goal_ids = set(conn.execute(text("SELECT goal_id FROM fact_goal")).scalars().all())
        goal_updates = [row for row in goal_updates if row["goal_id"] in goal_ids]
        if match_updates:
            conn.execute(text("""
                UPDATE fact_match AS target SET
                    group_name = COALESCE(:group_name, target.group_name),
                    group_id = COALESCE(:group_id, target.group_id),
                    source_league_id = COALESCE(:source_league_id, target.source_league_id),
                    source_league_name = COALESCE(:source_league_name, target.source_league_name),
                    timezone_id = COALESCE(:timezone_id, target.timezone_id)
                WHERE target.match_id = :match_id
            """), match_updates)
            counts["matches_metadata_updated"] = len(match_updates)
        if goal_updates:
            conn.execute(text("""
                UPDATE fact_goal AS target SET event_comment = COALESCE(NULLIF(:event_comment, ''), target.event_comment)
                WHERE target.goal_id = :goal_id
            """), goal_updates)
            counts["goal_comments_updated"] = len(goal_updates)

        counts["match_result_rows_upserted"] = _upsert_many(
            conn, tables["fact_match_result"], match_result_rows, ["match_id", "result_order_id"]
        )
        # Deduplicate groups by league/season/order; the endpoint copy takes precedence
        # over match-embedded metadata when both are available.
        unique_groups: dict[tuple[str, int, int], dict] = {}
        for row in group_rows:
            key = (row["league_shortcut"], row["season_start_year"], row["group_order_id"])
            old = unique_groups.get(key)
            if old is None or (not old.get("group_id") and row.get("group_id")):
                unique_groups[key] = row
        counts["groups_upserted"] = _upsert_many(
            conn, tables["ref_available_group"], list(unique_groups.values()),
            ["league_shortcut", "season_start_year", "group_order_id"],
        )
        counts["result_types_upserted"] = _upsert_many(
            conn, tables["ref_result_type"], list(result_type_rows.values()), ["result_type_id"]
        )
        counts["competition_season_rows_upserted"] = _upsert_many(
            conn, tables["ref_competition_season"], list(competition_rows.values()),
            ["league_shortcut", "season_start_year"],
        )
        # Enrich the canonical team dimension from the latest season-scoped team reference.
        conn.execute(text("""
            UPDATE dim_team AS target SET
                team_group_name = COALESCE(NULLIF(source.team_group_name, ''), target.team_group_name),
                tla = COALESCE(NULLIF(source.tla, ''), target.tla),
                wikidata_id = COALESCE(NULLIF(source.wikidata_id, ''), target.wikidata_id)
            FROM (
                SELECT DISTINCT ON (team_id) team_id, team_group_name, tla, wikidata_id
                FROM ref_available_team
                ORDER BY team_id, season_start_year DESC
            ) AS source
            WHERE target.team_id = source.team_id
        """))

    return counts


def main() -> None:
    report = backfill()
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
