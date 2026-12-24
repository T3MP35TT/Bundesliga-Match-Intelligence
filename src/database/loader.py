"""Transactional PostgreSQL upserts for parsed OpenLigaDB data."""
from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import func, text
from sqlalchemy.dialects.postgresql import insert as pg_insert

from src.config import LEAGUES


def _upsert(conn, table, rows: list[dict], key_cols: list[str], update_cols: list[str] | None = None) -> int:
    if not rows:
        return 0
    stmt = pg_insert(table).values(rows)
    update_cols = update_cols or [c.name for c in table.columns if c.name not in key_cols]
    if update_cols:
        stmt = stmt.on_conflict_do_update(index_elements=key_cols, set_={c: getattr(stmt.excluded, c) for c in update_cols})
    else:
        stmt = stmt.on_conflict_do_nothing(index_elements=key_cols)
    conn.execute(stmt)
    return len(rows)


def classify_points_exception(official: dict, computed: dict | None) -> str:
    """Describe the evidence behind a points discrepancy without claiming an unverified cause."""
    if not computed:
        return ("REVIEW_REQUIRED: NO_COMPUTED_MATCH_ROWS; the team has no reconstructed match rows "
                "for this league-season. Check whether its fixtures or team mapping are missing.")

    computed_matches = int(computed.get("computed_matches") or 0)
    official_matches = official.get("official_matches")
    if official_matches is not None and computed_matches != int(official_matches):
        return (f"REVIEW_REQUIRED: MATCH_COUNT_MISMATCH; computed {computed_matches} matches versus "
                f"official {int(official_matches)}. Likely missing/extra fixture data; inspect source match IDs.")

    comparisons = (
        ("wins", "wins", "official_wins"),
        ("draws", "draws", "official_draws"),
        ("losses", "losses", "official_losses"),
    )
    mismatches = [
        f"{label} computed={int(computed.get(source_key) or 0)} official={int(official.get(official_key) or 0)}"
        for label, source_key, official_key in comparisons
        if official.get(official_key) is not None
        and int(computed.get(source_key) or 0) != int(official.get(official_key))
    ]
    if mismatches:
        return ("REVIEW_REQUIRED: RESULT_DATA_MISMATCH; " + "; ".join(mismatches) +
                ". Inspect final-result selection, corrected scores and missing match records.")

    return ("REVIEW_REQUIRED: POINTS_ONLY_MISMATCH; match count and available W/D/L totals reconcile, "
            "but points differ. Check a documented points deduction, official-table adjustment or source correction.")


def _delete_reloadable_goal_events(conn, match_ids: list[int]) -> int:
    """Replace OpenLigaDB goals without deleting audited API recovery events.

    The recovery import creates a restrictive FK from
    ``audit_api_football_goal_recovery_import.goal_id`` to ``fact_goal.goal_id``.
    Keep those audit-linked rows intact when a season is reloaded from raw JSON;
    delete only source rows that the parser will replace. The audit table is
    optional so an untouched/older database keeps the original loader behavior.

    Returns the number of audited recovery rows preserved for these matches.
    """
    if not match_ids:
        return 0

    has_recovery_audit = bool(conn.execute(text(
        "SELECT to_regclass('public.audit_api_football_goal_recovery_import') IS NOT NULL"
    )).scalar_one())

    if not has_recovery_audit:
        conn.execute(
            text("DELETE FROM public.fact_goal WHERE match_id = ANY(:ids)"),
            {"ids": match_ids},
        )
        return 0

    preserved_count = int(conn.execute(text("""
        SELECT COUNT(*)
        FROM public.fact_goal AS goal
        JOIN public.audit_api_football_goal_recovery_import AS recovery
          ON recovery.goal_id = goal.goal_id
        WHERE goal.match_id = ANY(:ids)
    """), {"ids": match_ids}).scalar_one() or 0)

    conn.execute(text("""
        DELETE FROM public.fact_goal AS goal
        WHERE goal.match_id = ANY(:ids)
          AND NOT EXISTS (
              SELECT 1
              FROM public.audit_api_football_goal_recovery_import AS recovery
              WHERE recovery.goal_id = goal.goal_id
          )
    """), {"ids": match_ids})

    return preserved_count


def load_season(engine, parsed: dict[str, list[dict]], league: str, season: int, official_rows: list[dict] | None = None) -> dict[str, int]:
    """Load a season. Goal events for changed matches are replaced atomically."""
    from sqlalchemy import MetaData, Table
    metadata = MetaData()
    table_names = [
        "dim_league", "dim_team", "dim_venue", "fact_match", "fact_goal",
        "fact_match_result", "ref_available_group", "ref_result_type",
        "ref_competition_season", "table_validation",
    ]
    tables = {name: Table(name, metadata, autoload_with=engine) for name in table_names}
    counts = {name: 0 for name in table_names}
    counts["fact_goal_recovery_preserved"] = 0
    with engine.begin() as conn:
        league_row = {"league_shortcut": league, "league_name": LEAGUES[league]["name"], "tier": LEAGUES[league]["tier"]}
        counts["dim_league"] += _upsert(conn, tables["dim_league"], [league_row], ["league_shortcut"])
        team_rows = parsed["teams"]
        if team_rows:
            team_stmt = pg_insert(tables["dim_team"]).values(team_rows)
            team_excluded = team_stmt.excluded
            conn.execute(team_stmt.on_conflict_do_update(
                index_elements=[tables["dim_team"].c.team_id],
                set_={
                    "team_name": team_excluded.team_name,
                    "short_name": func.coalesce(team_excluded.short_name, tables["dim_team"].c.short_name),
                    "icon_url": func.coalesce(team_excluded.icon_url, tables["dim_team"].c.icon_url),
                    "team_group_name": func.coalesce(team_excluded.team_group_name, tables["dim_team"].c.team_group_name),
                    "tla": func.coalesce(team_excluded.tla, tables["dim_team"].c.tla),
                    "wikidata_id": func.coalesce(team_excluded.wikidata_id, tables["dim_team"].c.wikidata_id),
                },
            ))
            counts["dim_team"] += len(team_rows)
        counts["dim_venue"] += _upsert(conn, tables["dim_venue"], parsed["venues"], ["venue_id"])
        counts["fact_match"] += _upsert(conn, tables["fact_match"], parsed["matches"], ["match_id"])
        counts["fact_match_result"] += _upsert(
            conn, tables["fact_match_result"], parsed.get("match_results", []),
            ["match_id", "result_order_id"],
        )
        counts["ref_available_group"] += _upsert(
            conn, tables["ref_available_group"], parsed.get("groups", []),
            ["league_shortcut", "season_start_year", "group_order_id"],
        )
        counts["ref_result_type"] += _upsert(
            conn, tables["ref_result_type"], parsed.get("result_types", []),
            ["result_type_id"],
        )
        counts["ref_competition_season"] += _upsert(
            conn, tables["ref_competition_season"], parsed.get("competition_season", []),
            ["league_shortcut", "season_start_year"],
        )
        match_ids = [row["match_id"] for row in parsed["matches"]]
        preserved_recovery_goals = _delete_reloadable_goal_events(conn, match_ids)
        counts["fact_goal_recovery_preserved"] += preserved_recovery_goals
        # Count both freshly reloaded OpenLigaDB rows and retained, audited API
        # recovery rows so the ETL load summary reflects the final fact set.
        counts["fact_goal"] += (
            _upsert(conn, tables["fact_goal"], parsed["goals"], ["goal_id"])
            + preserved_recovery_goals
        )
        if official_rows is not None:
            # Replace this league-season snapshot transactionally so removed/corrected teams
            # do not survive as stale validation rows after a source correction.
            conn.execute(text("DELETE FROM table_validation WHERE league_shortcut=:league AND season_start_year=:season"),
                         {"league": league, "season": season})
            # Official rows are reconciled after the fact_match records are loaded.
            # The dashboard-facing fact_team_match view is backed by a materialized
            # two-row relation refreshed once after the full batch. During this season
            # load, calculate the current reconciliation directly from fact_match so
            # no stale materialized rows can influence official-table comparison.
            computed = conn.execute(text("""
                WITH team_rows AS (
                    SELECT home_team_id AS team_id, home_goals_ft AS gf, away_goals_ft AS ga,
                           CASE WHEN home_goals_ft>away_goals_ft THEN 3
                                WHEN home_goals_ft=away_goals_ft THEN 1 ELSE 0 END AS points,
                           CASE WHEN home_goals_ft>away_goals_ft THEN 'W'
                                WHEN home_goals_ft=away_goals_ft THEN 'D' ELSE 'L' END AS result
                    FROM fact_match
                    WHERE league_shortcut=:league AND season_start_year=:season AND is_finished
                      AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL
                    UNION ALL
                    SELECT away_team_id AS team_id, away_goals_ft AS gf, home_goals_ft AS ga,
                           CASE WHEN away_goals_ft>home_goals_ft THEN 3
                                WHEN away_goals_ft=home_goals_ft THEN 1 ELSE 0 END AS points,
                           CASE WHEN away_goals_ft>home_goals_ft THEN 'W'
                                WHEN away_goals_ft=home_goals_ft THEN 'D' ELSE 'L' END AS result
                    FROM fact_match
                    WHERE league_shortcut=:league AND season_start_year=:season AND is_finished
                      AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL
                )
                SELECT team_id, SUM(points)::int AS computed_points, COUNT(*)::int AS computed_matches,
                       COUNT(*) FILTER (WHERE result='W')::int AS wins,
                       COUNT(*) FILTER (WHERE result='D')::int AS draws,
                       COUNT(*) FILTER (WHERE result='L')::int AS losses,
                       SUM(gf)::int AS gf, SUM(ga)::int AS ga
                FROM team_rows GROUP BY team_id
            """), {"league": league, "season": season}).mappings().all()
            computed_map = {r["team_id"]: r for r in computed}
            validation_rows = []
            ranked = sorted(computed, key=lambda r: (-r["computed_points"], -(r["gf"]-r["ga"]), -r["gf"], r["team_id"]))
            rank_map = {}
            previous_key = None
            previous_rank = 0
            for position, row in enumerate(ranked, start=1):
                current_key = (int(row["computed_points"]), int(row["gf"] - row["ga"]), int(row["gf"]))
                if current_key != previous_key:
                    previous_rank = position
                    previous_key = current_key
                rank_map[row["team_id"]] = previous_rank
            for official in official_rows:
                c = computed_map.get(official["team_id"], {})
                cp = int(c.get("computed_points") or 0)
                status = official.get("official_data_status", "VALID")
                if status != "VALID":
                    # Preserve the source's raw zero values, but do not compare them
                    # with reconstructed points or label them as deductions.
                    points_diff = None
                    reason = (
                        "SOURCE_UNUSABLE_ALL_ZERO: OpenLigaDB returned a team table "
                        "whose standings statistics are all zero. Official comparison "
                        "is unavailable; the original response is retained in data/raw."
                    )
                else:
                    op = int(official["official_points"])
                    points_diff = cp - op
                    reason = classify_points_exception(official, c) if points_diff != 0 else None
                validation_rows.append({
                    **official, "computed_points": cp, "points_diff": points_diff,
                    "computed_rank": rank_map.get(official["team_id"]),
                    "exception_reason": reason,
                    "validated_at": datetime.now(timezone.utc),
                })
            counts["table_validation"] += _upsert(conn, tables["table_validation"], validation_rows,
                ["league_shortcut", "season_start_year", "team_id"])
    return counts
