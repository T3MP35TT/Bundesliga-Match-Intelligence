"""Load optional OpenLigaDB team and season goal-getter references from raw JSON."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import MetaData, Table, func
from sqlalchemy.dialects.postgresql import insert as pg_insert

from src.config import LEAGUES, RAW_DIR, SEASONS
from src.transform.parser import parse_result_type_catalog


def _as_int(value: Any) -> int | None:
    try:
        return int(value) if value is not None and str(value).strip() != "" else None
    except (TypeError, ValueError):
        return None


def _read_list(path: Path) -> list[dict]:
    if not path.exists():
        return []
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError(f"Expected a JSON list in {path}")
    return [item for item in value if isinstance(item, dict)]


def _upsert(conn, table, rows: list[dict], key_cols: list[str]) -> int:
    if not rows:
        return 0
    statement = pg_insert(table).values(rows)
    update_columns = [column.name for column in table.columns if column.name not in key_cols]
    statement = statement.on_conflict_do_update(
        index_elements=key_cols,
        set_={column: getattr(statement.excluded, column) for column in update_columns},
    )
    conn.execute(statement)
    return len(rows)


def load_reference_data(engine, raw_dir: Path = RAW_DIR) -> dict[str, int | str]:
    """Upsert available teams and goal-getters without re-fetching match data."""
    metadata = MetaData()
    league_dim = Table("dim_league", metadata, autoload_with=engine)
    team_dim = Table("dim_team", metadata, autoload_with=engine)
    teams_table = Table("ref_available_team", metadata, autoload_with=engine)
    scorers_table = Table("ref_goal_getter", metadata, autoload_with=engine)
    teams_loaded = scorers_loaded = seasons_seen = 0
    missing_files = 0
    result_types_loaded = 0
    fetched_at = datetime.now(timezone.utc)

    for league in LEAGUES:
        for season in SEASONS:
            reference_dir = Path(raw_dir) / league / str(season)
            team_path = reference_dir / "available_teams.json"
            scorer_path = reference_dir / "goal_getters.json"
            if not team_path.exists():
                missing_files += 1
            if not scorer_path.exists():
                missing_files += 1
            if not team_path.exists() and not scorer_path.exists():
                continue
            seasons_seen += 1
            team_rows = []
            team_dim_rows = []
            for item in _read_list(team_path):
                team_id = _as_int(item.get("teamId"))
                team_name = item.get("teamName")
                if team_id is None:
                    continue
                if team_name and str(team_name).strip():
                    team_dim_rows.append({
                        "team_id": team_id,
                        "team_name": team_name,
                        "short_name": item.get("shortName"),
                        "icon_url": item.get("teamIconUrl"),
                        "team_group_name": item.get("teamGroupName"),
                        "tla": item.get("tla"),
                        "wikidata_id": item.get("wikidataId"),
                    })
                team_rows.append({
                    "league_shortcut": league,
                    "season_start_year": season,
                    "team_id": team_id,
                    "team_name": item.get("teamName"),
                    "short_name": item.get("shortName"),
                    "team_icon_url": item.get("teamIconUrl"),
                    "team_group_name": item.get("teamGroupName"),
                    "tla": item.get("tla"),
                    "wikidata_id": item.get("wikidataId"),
                    "raw_record": item,
                    "fetched_at": fetched_at,
                })
            scorer_rows = []
            for item in _read_list(scorer_path):
                scorer_id = _as_int(item.get("goalGetterID", item.get("goalGetterId")))
                goal_count = _as_int(item.get("goalCount"))
                if scorer_id is None or goal_count is None:
                    continue
                scorer_rows.append({
                    "league_shortcut": league,
                    "season_start_year": season,
                    "goal_getter_id": scorer_id,
                    "goal_getter_name": item.get("goalGetterName"),
                    "goal_count": max(goal_count, 0),
                    "raw_record": item,
                    "fetched_at": fetched_at,
                })
            with engine.begin() as conn:
                league_row = {"league_shortcut": league, "league_name": LEAGUES[league]["name"],
                              "tier": LEAGUES[league]["tier"]}
                _upsert(conn, league_dim, [league_row], ["league_shortcut"])
                if team_dim_rows:
                    statement = pg_insert(team_dim).values(team_dim_rows)
                    excluded = statement.excluded
                    conn.execute(statement.on_conflict_do_update(
                        index_elements=[team_dim.c.team_id],
                        set_={
                            "team_name": excluded.team_name,
                            "short_name": func.coalesce(excluded.short_name, team_dim.c.short_name),
                            "icon_url": func.coalesce(excluded.icon_url, team_dim.c.icon_url),
                            "team_group_name": func.coalesce(excluded.team_group_name, team_dim.c.team_group_name),
                            "tla": func.coalesce(excluded.tla, team_dim.c.tla),
                            "wikidata_id": func.coalesce(excluded.wikidata_id, team_dim.c.wikidata_id),
                        },
                    ))
                # Keep only rows whose team key exists in the shared dimension. This
                # avoids introducing synthetic team names when the provider omits one.
                known_team_ids = set(conn.execute(
                    team_dim.select().with_only_columns(team_dim.c.team_id).where(
                        team_dim.c.team_id.in_([row["team_id"] for row in team_rows] or [-1])
                    )
                ).scalars().all())
                team_rows = [row for row in team_rows if row["team_id"] in known_team_ids]
                teams_loaded += _upsert(conn, teams_table, team_rows,
                                        ["league_shortcut", "season_start_year", "team_id"])
                scorers_loaded += _upsert(conn, scorers_table, scorer_rows,
                                          ["league_shortcut", "season_start_year", "goal_getter_id"])

    # The global getresulttypes catalogue is one shared response, cached separately
    # from season-scoped team and scorer snapshots. Never infer global ID mappings from
    # per-match result instances, because legacy numeric IDs are not fully reliable.
    catalog_path = Path(raw_dir) / "_reference" / "result_types.json"
    if catalog_path.exists():
        catalog_rows = parse_result_type_catalog(_read_list(catalog_path))
        if catalog_rows:
            with engine.begin() as conn:
                result_types_table = Table("ref_result_type", metadata, autoload_with=engine)
                result_types_loaded += _upsert(
                    conn, result_types_table, catalog_rows, ["result_type_id"]
                )

    rows_loaded = teams_loaded + scorers_loaded + result_types_loaded
    return {
        "seasons_with_reference_files": seasons_seen,
        "available_team_rows_loaded": teams_loaded,
        "goal_getter_rows_loaded": scorers_loaded,
        "result_types_loaded": result_types_loaded,
        "reference_files_missing": missing_files,
        "rows_loaded": rows_loaded,
        "status": "LOADED" if rows_loaded else "NO_REFERENCE_FILES_FOUND",
    }
