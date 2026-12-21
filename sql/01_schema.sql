-- Bundesliga Match Intelligence: PostgreSQL schema
-- Source data: OpenLigaDB. All timestamps are stored in UTC.
CREATE TABLE IF NOT EXISTS dim_league (
    league_shortcut VARCHAR(10) PRIMARY KEY,
    league_name VARCHAR(100) NOT NULL,
    tier SMALLINT NOT NULL CHECK (tier IN (1, 2))
);

CREATE TABLE IF NOT EXISTS dim_team (
    team_id INTEGER PRIMARY KEY,
    team_name VARCHAR(100) NOT NULL,
    short_name VARCHAR(50),
    icon_url VARCHAR(300)
);

-- Supplementary OpenLigaDB reference endpoints. These are season-scoped because
-- club membership, team names and scorer totals can change from season to season.
CREATE TABLE IF NOT EXISTS ref_available_team (
    league_shortcut VARCHAR(10) NOT NULL REFERENCES dim_league(league_shortcut) ON DELETE CASCADE,
    season_start_year SMALLINT NOT NULL,
    team_id INTEGER NOT NULL REFERENCES dim_team(team_id),
    team_name VARCHAR(100),
    short_name VARCHAR(50),
    team_icon_url VARCHAR(500),
    team_group_name VARCHAR(100),
    tla VARCHAR(10),
    wikidata_id VARCHAR(40),
    raw_record JSONB NOT NULL DEFAULT '{}'::jsonb,
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (league_shortcut, season_start_year, team_id)
);

CREATE TABLE IF NOT EXISTS ref_goal_getter (
    league_shortcut VARCHAR(10) NOT NULL REFERENCES dim_league(league_shortcut) ON DELETE CASCADE,
    season_start_year SMALLINT NOT NULL,
    goal_getter_id INTEGER NOT NULL,
    goal_getter_name VARCHAR(100),
    goal_count INTEGER NOT NULL CHECK (goal_count >= 0),
    raw_record JSONB NOT NULL DEFAULT '{}'::jsonb,
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (league_shortcut, season_start_year, goal_getter_id)
);

CREATE TABLE IF NOT EXISTS dim_venue (
    venue_id INTEGER PRIMARY KEY,
    city VARCHAR(100),
    stadium VARCHAR(150)
);

CREATE TABLE IF NOT EXISTS fact_match (
    match_id INTEGER PRIMARY KEY,
    league_shortcut VARCHAR(10) NOT NULL REFERENCES dim_league(league_shortcut),
    season_start_year SMALLINT NOT NULL,
    matchday SMALLINT,
    kickoff_utc TIMESTAMPTZ NOT NULL,
    home_team_id INTEGER NOT NULL REFERENCES dim_team(team_id),
    away_team_id INTEGER NOT NULL REFERENCES dim_team(team_id),
    home_goals_ht SMALLINT CHECK (home_goals_ht IS NULL OR home_goals_ht >= 0),
    away_goals_ht SMALLINT CHECK (away_goals_ht IS NULL OR away_goals_ht >= 0),
    home_goals_ft SMALLINT CHECK (home_goals_ft IS NULL OR home_goals_ft >= 0),
    away_goals_ft SMALLINT CHECK (away_goals_ft IS NULL OR away_goals_ft >= 0),
    is_finished BOOLEAN NOT NULL DEFAULT FALSE,
    attendance INTEGER CHECK (attendance IS NULL OR attendance >= 0),
    venue_id INTEGER REFERENCES dim_venue(venue_id),
    last_update_utc TIMESTAMPTZ,
    CONSTRAINT ck_different_teams CHECK (home_team_id <> away_team_id),
    CONSTRAINT uq_season_fixture UNIQUE (league_shortcut, season_start_year, home_team_id, away_team_id)
);

CREATE TABLE IF NOT EXISTS fact_goal (
    goal_id INTEGER PRIMARY KEY,
    match_id INTEGER NOT NULL REFERENCES fact_match(match_id) ON DELETE CASCADE,
    minute SMALLINT CHECK (minute IS NULL OR minute >= 0),
    scorer_id INTEGER,
    scorer_name VARCHAR(100),
    scoring_team_id INTEGER,
    score_home_after SMALLINT CHECK (score_home_after IS NULL OR score_home_after >= 0),
    score_away_after SMALLINT CHECK (score_away_after IS NULL OR score_away_after >= 0),
    score_is_reconstructed BOOLEAN NOT NULL DEFAULT FALSE,
    is_penalty BOOLEAN NOT NULL DEFAULT FALSE,
    is_own_goal BOOLEAN NOT NULL DEFAULT FALSE,
    is_overtime BOOLEAN NOT NULL DEFAULT FALSE
);

-- OpenLigaDB can omit running-score fields even when a goal event exists.
-- Preserve those source values as NULL rather than manufacturing a score.
-- These ALTERs also migrate databases created by earlier project versions.
ALTER TABLE fact_goal ALTER COLUMN score_home_after DROP NOT NULL;
ALTER TABLE fact_goal ALTER COLUMN score_away_after DROP NOT NULL;
ALTER TABLE fact_goal ADD COLUMN IF NOT EXISTS scoring_team_id INTEGER;
ALTER TABLE fact_goal ADD COLUMN IF NOT EXISTS score_is_reconstructed BOOLEAN NOT NULL DEFAULT FALSE;

CREATE TABLE IF NOT EXISTS table_validation (
    league_shortcut VARCHAR(10) NOT NULL REFERENCES dim_league(league_shortcut),
    season_start_year SMALLINT NOT NULL,
    team_id INTEGER NOT NULL REFERENCES dim_team(team_id),
    official_points INTEGER NOT NULL,
    computed_points INTEGER NOT NULL,
    points_diff INTEGER NOT NULL,
    official_rank INTEGER,
    computed_rank INTEGER,
    official_matches INTEGER,
    official_goals_for INTEGER,
    official_goals_against INTEGER,
    official_wins INTEGER,
    official_draws INTEGER,
    official_losses INTEGER,
    official_data_status VARCHAR(40) NOT NULL DEFAULT 'VALID',
    exception_reason TEXT,
    validated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (league_shortcut, season_start_year, team_id)
);

-- Upgrade existing databases: a source-unusable official table has no valid
-- points_diff, so this field must permit NULL. Existing rows default to VALID
-- and are refreshed by the next raw-data rebuild.
ALTER TABLE table_validation
    ADD COLUMN IF NOT EXISTS official_data_status VARCHAR(40) NOT NULL DEFAULT 'VALID';
ALTER TABLE table_validation
    ALTER COLUMN points_diff DROP NOT NULL;

CREATE TABLE IF NOT EXISTS elo_rating (
    team_id INTEGER NOT NULL REFERENCES dim_team(team_id),
    match_id INTEGER NOT NULL REFERENCES fact_match(match_id) ON DELETE CASCADE,
    rating_before NUMERIC(8,2) NOT NULL CHECK (rating_before BETWEEN 500 AND 3000),
    rating_after NUMERIC(8,2) NOT NULL CHECK (rating_after BETWEEN 500 AND 3000),
    k_factor NUMERIC(6,2) NOT NULL,
    PRIMARY KEY (team_id, match_id)
);

CREATE TABLE IF NOT EXISTS sim_results (
    league_shortcut VARCHAR(10) NOT NULL REFERENCES dim_league(league_shortcut),
    season_start_year SMALLINT NOT NULL,
    as_of_matchday SMALLINT NOT NULL,
    team_id INTEGER NOT NULL REFERENCES dim_team(team_id),
    expected_points NUMERIC(7,2) NOT NULL,
    p_title NUMERIC(7,6) NOT NULL CHECK (p_title BETWEEN 0 AND 1),
    p_top4 NUMERIC(7,6) NOT NULL CHECK (p_top4 BETWEEN 0 AND 1),
    p_relegation NUMERIC(7,6) NOT NULL CHECK (p_relegation BETWEEN 0 AND 1),
    n_sims INTEGER NOT NULL CHECK (n_sims > 0),
    run_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (league_shortcut, season_start_year, as_of_matchday, team_id)
);

CREATE TABLE IF NOT EXISTS etl_run_log (
    run_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    pipeline_step VARCHAR(100) NOT NULL,
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ,
    status VARCHAR(20) NOT NULL CHECK (status IN ('RUNNING','SUCCESS','FAILED')),
    rows_extracted INTEGER,
    rows_loaded INTEGER,
    watermark TEXT,
    error_message TEXT
);

CREATE TABLE IF NOT EXISTS dq_results (
    check_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id BIGINT REFERENCES etl_run_log(run_id),
    rule_name VARCHAR(150) NOT NULL,
    table_name VARCHAR(100) NOT NULL,
    severity VARCHAR(10) NOT NULL CHECK (severity IN ('ERROR','WARN')),
    passed BOOLEAN NOT NULL,
    failed_rows INTEGER NOT NULL DEFAULT 0,
    checked_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    details TEXT
);

-- Supporting tables make model evaluation reproducible and auditable.
CREATE TABLE IF NOT EXISTS model_prediction (
    match_id INTEGER PRIMARY KEY REFERENCES fact_match(match_id) ON DELETE CASCADE,
    rating_diff NUMERIC(9,2) NOT NULL,
    p_home NUMERIC(8,6) NOT NULL CHECK (p_home BETWEEN 0 AND 1),
    p_draw NUMERIC(8,6) NOT NULL CHECK (p_draw BETWEEN 0 AND 1),
    p_away NUMERIC(8,6) NOT NULL CHECK (p_away BETWEEN 0 AND 1),
    baseline_home NUMERIC(8,6) NOT NULL,
    baseline_draw NUMERIC(8,6) NOT NULL,
    baseline_away NUMERIC(8,6) NOT NULL,
    predicted_outcome VARCHAR(10) NOT NULL,
    actual_outcome VARCHAR(10),
    is_test BOOLEAN NOT NULL,
    predicted_home_goals NUMERIC(7,4),
    predicted_away_goals NUMERIC(7,4),
    generated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_probability_sum CHECK (abs((p_home + p_draw + p_away) - 1.0) < 0.002)
);

CREATE TABLE IF NOT EXISTS model_evaluation (
    evaluation_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    split_name VARCHAR(20) NOT NULL,
    metric_name VARCHAR(100) NOT NULL,
    metric_value NUMERIC(12,7) NOT NULL,
    sample_size INTEGER NOT NULL,
    calculated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS model_calibration (
    split_name VARCHAR(20) NOT NULL,
    outcome VARCHAR(10) NOT NULL,
    probability_bin SMALLINT NOT NULL,
    predicted_probability NUMERIC(8,6) NOT NULL,
    observed_frequency NUMERIC(8,6) NOT NULL,
    sample_size INTEGER NOT NULL,
    calculated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (split_name, outcome, probability_bin, calculated_at)
);

CREATE TABLE IF NOT EXISTS mart_season_summary (
    league_shortcut VARCHAR(10) NOT NULL REFERENCES dim_league(league_shortcut),
    season_start_year SMALLINT NOT NULL,
    total_matches INTEGER NOT NULL,
    finished_matches INTEGER NOT NULL,
    scored_matches INTEGER NOT NULL,
    total_goals INTEGER,
    goals_per_match NUMERIC(7,3),
    home_win_pct NUMERIC(6,2),
    draw_pct NUMERIC(6,2),
    away_win_pct NUMERIC(6,2),
    zero_attendance_matches INTEGER NOT NULL,
    missing_attendance_matches INTEGER NOT NULL,
    refreshed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (league_shortcut, season_start_year)
);

CREATE TABLE IF NOT EXISTS mart_team_season (
    league_shortcut VARCHAR(10) NOT NULL REFERENCES dim_league(league_shortcut),
    season_start_year SMALLINT NOT NULL,
    team_id INTEGER NOT NULL REFERENCES dim_team(team_id),
    played INTEGER NOT NULL,
    wins INTEGER NOT NULL,
    draws INTEGER NOT NULL,
    losses INTEGER NOT NULL,
    goals_for INTEGER NOT NULL,
    goals_against INTEGER NOT NULL,
    goal_difference INTEGER NOT NULL,
    points INTEGER NOT NULL,
    home_points INTEGER NOT NULL,
    away_points INTEGER NOT NULL,
    position SMALLINT NOT NULL,
    refreshed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (league_shortcut, season_start_year, team_id)
);

CREATE INDEX IF NOT EXISTS ix_match_league_season_day ON fact_match(league_shortcut, season_start_year, matchday);
CREATE INDEX IF NOT EXISTS ix_match_kickoff ON fact_match(kickoff_utc);
CREATE INDEX IF NOT EXISTS ix_goal_match ON fact_goal(match_id);
CREATE INDEX IF NOT EXISTS ix_goal_scorer ON fact_goal(scorer_id, minute);
CREATE INDEX IF NOT EXISTS ix_elo_match ON elo_rating(match_id);
CREATE INDEX IF NOT EXISTS ix_elo_team ON elo_rating(team_id, match_id);
CREATE INDEX IF NOT EXISTS ix_dq_run ON dq_results(run_id, passed);
CREATE INDEX IF NOT EXISTS ix_prediction_test ON model_prediction(is_test, actual_outcome);
CREATE INDEX IF NOT EXISTS ix_mart_team_position ON mart_team_season(league_shortcut,season_start_year,position);

CREATE OR REPLACE VIEW fact_team_match AS
SELECT match_id, league_shortcut, season_start_year, matchday, kickoff_utc,
       home_team_id AS team_id, away_team_id AS opponent_team_id,
       TRUE AS is_home, home_goals_ft AS goals_for, away_goals_ft AS goals_against,
       CASE WHEN home_goals_ft > away_goals_ft THEN 3
            WHEN home_goals_ft = away_goals_ft THEN 1 ELSE 0 END AS points,
       CASE WHEN home_goals_ft > away_goals_ft THEN 'W'
            WHEN home_goals_ft = away_goals_ft THEN 'D' ELSE 'L' END AS result
FROM fact_match WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL
UNION ALL
SELECT match_id, league_shortcut, season_start_year, matchday, kickoff_utc,
       away_team_id AS team_id, home_team_id AS opponent_team_id,
       FALSE AS is_home, away_goals_ft AS goals_for, home_goals_ft AS goals_against,
       CASE WHEN away_goals_ft > home_goals_ft THEN 3
            WHEN away_goals_ft = home_goals_ft THEN 1 ELSE 0 END AS points,
       CASE WHEN away_goals_ft > home_goals_ft THEN 'W'
            WHEN away_goals_ft = home_goals_ft THEN 'D' ELSE 'L' END AS result
FROM fact_match WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL;

CREATE INDEX IF NOT EXISTS ix_ref_goal_getter_season ON ref_goal_getter(league_shortcut, season_start_year, goal_count DESC);
