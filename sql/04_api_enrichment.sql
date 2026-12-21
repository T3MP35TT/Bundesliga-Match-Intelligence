-- Additive OpenLigaDB metadata enrichment. Safe to run repeatedly; no facts are dropped.
ALTER TABLE dim_team ADD COLUMN IF NOT EXISTS team_group_name VARCHAR(100);
ALTER TABLE dim_team ADD COLUMN IF NOT EXISTS tla VARCHAR(10);
ALTER TABLE dim_team ADD COLUMN IF NOT EXISTS wikidata_id VARCHAR(40);

ALTER TABLE fact_match ADD COLUMN IF NOT EXISTS group_name VARCHAR(120);
ALTER TABLE fact_match ADD COLUMN IF NOT EXISTS group_id INTEGER;
ALTER TABLE fact_match ADD COLUMN IF NOT EXISTS source_league_id INTEGER;
ALTER TABLE fact_match ADD COLUMN IF NOT EXISTS source_league_name VARCHAR(160);
ALTER TABLE fact_match ADD COLUMN IF NOT EXISTS timezone_id VARCHAR(100);

ALTER TABLE fact_goal ADD COLUMN IF NOT EXISTS event_comment TEXT;

CREATE TABLE IF NOT EXISTS fact_match_result (
    match_id INTEGER NOT NULL REFERENCES fact_match(match_id) ON DELETE CASCADE,
    result_order_id INTEGER NOT NULL,
    source_result_id INTEGER,
    result_name VARCHAR(100),
    home_points SMALLINT CHECK (home_points IS NULL OR home_points >= 0),
    away_points SMALLINT CHECK (away_points IS NULL OR away_points >= 0),
    result_type_id INTEGER,
    result_type_kind VARCHAR(40),
    result_description TEXT,
    raw_record JSONB NOT NULL DEFAULT '{}'::jsonb,
    PRIMARY KEY (match_id, result_order_id)
);

CREATE TABLE IF NOT EXISTS ref_result_type (
    result_type_id INTEGER PRIMARY KEY,
    result_type_name VARCHAR(120),
    result_type_kind VARCHAR(40),
    raw_record JSONB NOT NULL DEFAULT '{}'::jsonb,
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ref_available_group (
    league_shortcut VARCHAR(10) NOT NULL REFERENCES dim_league(league_shortcut) ON DELETE CASCADE,
    season_start_year SMALLINT NOT NULL,
    group_order_id SMALLINT NOT NULL,
    group_id INTEGER,
    group_name VARCHAR(120),
    raw_record JSONB NOT NULL DEFAULT '{}'::jsonb,
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (league_shortcut, season_start_year, group_order_id)
);

CREATE TABLE IF NOT EXISTS ref_competition_season (
    league_shortcut VARCHAR(10) NOT NULL REFERENCES dim_league(league_shortcut) ON DELETE CASCADE,
    season_start_year SMALLINT NOT NULL,
    source_league_id INTEGER,
    source_league_name VARCHAR(160),
    source_league_season SMALLINT,
    raw_record JSONB NOT NULL DEFAULT '{}'::jsonb,
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (league_shortcut, season_start_year)
);

CREATE INDEX IF NOT EXISTS ix_match_group_lookup
    ON fact_match(league_shortcut, season_start_year, matchday, kickoff_utc);
CREATE INDEX IF NOT EXISTS ix_match_result_type
    ON fact_match_result(result_type_kind, result_type_id);
