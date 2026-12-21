-- Additional indexes for the analytical workload. Base indexes are in 01_schema.sql.
-- Remove redundant indexes from the previous prototype before creating the final pair.
DROP INDEX IF EXISTS ix_team_match_rolling_home;
DROP INDEX IF EXISTS ix_team_match_rolling_away;

-- Partial covering indexes support both arms of fact_team_match and the rolling-form query.
CREATE INDEX IF NOT EXISTS ix_match_home_form
    ON fact_match(home_team_id, kickoff_utc, match_id)
    INCLUDE (league_shortcut, season_start_year, matchday, away_team_id, home_goals_ft, away_goals_ft)
    WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_match_away_form
    ON fact_match(away_team_id, kickoff_utc, match_id)
    INCLUDE (league_shortcut, season_start_year, matchday, home_team_id, home_goals_ft, away_goals_ft)
    WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL;

CREATE INDEX IF NOT EXISTS ix_match_finished_season
    ON fact_match(league_shortcut, season_start_year, matchday) WHERE is_finished;
ANALYZE fact_match;
