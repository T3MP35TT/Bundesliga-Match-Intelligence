"""Transactional refresh for dashboard-facing analytical marts."""
from __future__ import annotations
from sqlalchemy import text


def refresh_marts(engine) -> dict[str, int]:
    """Upsert season/team-season aggregates and remove stale aggregate keys."""
    with engine.begin() as conn:
        season_sql = text("""
            INSERT INTO mart_season_summary (
                league_shortcut,season_start_year,total_matches,finished_matches,scored_matches,
                total_goals,goals_per_match,home_win_pct,draw_pct,away_win_pct,
                zero_attendance_matches,missing_attendance_matches,refreshed_at
            )
            SELECT league_shortcut,season_start_year,COUNT(*)::int,
                COUNT(*) FILTER(WHERE is_finished)::int,
                COUNT(*) FILTER(WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL)::int,
                SUM(home_goals_ft+away_goals_ft) FILTER(WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL)::int,
                AVG(home_goals_ft+away_goals_ft) FILTER(WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL),
                100.0*COUNT(*) FILTER(WHERE is_finished AND home_goals_ft>away_goals_ft)::numeric /
                    NULLIF(COUNT(*) FILTER(WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL),0),
                100.0*COUNT(*) FILTER(WHERE is_finished AND home_goals_ft=away_goals_ft)::numeric /
                    NULLIF(COUNT(*) FILTER(WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL),0),
                100.0*COUNT(*) FILTER(WHERE is_finished AND home_goals_ft<away_goals_ft)::numeric /
                    NULLIF(COUNT(*) FILTER(WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL),0),
                COUNT(*) FILTER(WHERE attendance=0)::int,
                COUNT(*) FILTER(WHERE attendance IS NULL)::int,now()
            FROM fact_match GROUP BY league_shortcut,season_start_year
            ON CONFLICT(league_shortcut,season_start_year) DO UPDATE SET
                total_matches=EXCLUDED.total_matches,finished_matches=EXCLUDED.finished_matches,
                scored_matches=EXCLUDED.scored_matches,total_goals=EXCLUDED.total_goals,
                goals_per_match=EXCLUDED.goals_per_match,home_win_pct=EXCLUDED.home_win_pct,
                draw_pct=EXCLUDED.draw_pct,away_win_pct=EXCLUDED.away_win_pct,
                zero_attendance_matches=EXCLUDED.zero_attendance_matches,
                missing_attendance_matches=EXCLUDED.missing_attendance_matches,refreshed_at=now()
        """)
        conn.execute(season_sql)

        team_sql = text("""
            INSERT INTO mart_team_season (
                league_shortcut,season_start_year,team_id,played,wins,draws,losses,
                goals_for,goals_against,goal_difference,points,home_points,away_points,position,refreshed_at
            )
            WITH totals AS (
                SELECT league_shortcut,season_start_year,team_id,COUNT(*)::int played,
                    COUNT(*) FILTER(WHERE result='W')::int wins,
                    COUNT(*) FILTER(WHERE result='D')::int draws,
                    COUNT(*) FILTER(WHERE result='L')::int losses,
                    SUM(goals_for)::int goals_for,SUM(goals_against)::int goals_against,
                    SUM(points)::int points,
                    SUM(points) FILTER(WHERE is_home)::int home_points,
                    SUM(points) FILTER(WHERE NOT is_home)::int away_points
                FROM fact_team_match GROUP BY league_shortcut,season_start_year,team_id
            ), ranked AS (
                SELECT *,goals_for-goals_against goal_difference,
                    RANK() OVER(PARTITION BY league_shortcut,season_start_year
                        ORDER BY points DESC,goals_for-goals_against DESC,goals_for DESC) position
                FROM totals
            )
            SELECT league_shortcut,season_start_year,team_id,played,wins,draws,losses,
                goals_for,goals_against,goal_difference,points,COALESCE(home_points,0),
                COALESCE(away_points,0),position,now() FROM ranked
            ON CONFLICT(league_shortcut,season_start_year,team_id) DO UPDATE SET
                played=EXCLUDED.played,wins=EXCLUDED.wins,draws=EXCLUDED.draws,losses=EXCLUDED.losses,
                goals_for=EXCLUDED.goals_for,goals_against=EXCLUDED.goals_against,
                goal_difference=EXCLUDED.goal_difference,points=EXCLUDED.points,
                home_points=EXCLUDED.home_points,away_points=EXCLUDED.away_points,
                position=EXCLUDED.position,refreshed_at=now()
        """)
        conn.execute(team_sql)

        # Keep each mart aligned to the current fact/view keyspace after source corrections.
        conn.execute(text("""DELETE FROM mart_season_summary m WHERE NOT EXISTS (
            SELECT 1 FROM fact_match f WHERE f.league_shortcut=m.league_shortcut AND f.season_start_year=m.season_start_year)"""))
        conn.execute(text("""DELETE FROM mart_team_season m WHERE NOT EXISTS (
            SELECT 1 FROM fact_team_match f WHERE f.league_shortcut=m.league_shortcut
              AND f.season_start_year=m.season_start_year AND f.team_id=m.team_id)"""))
        season_rows = int(conn.execute(text("SELECT COUNT(*) FROM mart_season_summary")).scalar_one())
        team_rows = int(conn.execute(text("SELECT COUNT(*) FROM mart_team_season")).scalar_one())
    return {"season_mart_rows": season_rows, "team_season_mart_rows": team_rows,
            "rows_loaded": season_rows + team_rows}
