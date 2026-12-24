-- Current BL1/BL2 player portrait metadata. Images themselves live in Cloudflare R2.
-- This file is applied by scripts/sync_player_images_r2.py in the cloud workflow.
CREATE TABLE IF NOT EXISTS player_portrait (
    player_id BIGINT PRIMARY KEY,
    player_name VARCHAR(200) NOT NULL,
    object_key VARCHAR(500) NOT NULL,
    provider VARCHAR(80) NOT NULL DEFAULT 'API-Football',
    source_url TEXT,
    terms_url TEXT,
    is_current BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS player_portrait_alias (
    player_id BIGINT NOT NULL REFERENCES player_portrait(player_id) ON DELETE CASCADE,
    player_name VARCHAR(200) NOT NULL,
    team_name VARCHAR(200) NOT NULL,
    team_id BIGINT,
    league_shortcut VARCHAR(10) NOT NULL CHECK (league_shortcut IN ('bl1', 'bl2')),
    season_start_year SMALLINT NOT NULL,
    roster_source VARCHAR(100) NOT NULL DEFAULT 'API-Football players/squads',
    PRIMARY KEY (player_id, player_name, team_name, league_shortcut, season_start_year)
);

CREATE INDEX IF NOT EXISTS ix_player_portrait_current
    ON player_portrait(is_current, player_id);
CREATE INDEX IF NOT EXISTS ix_player_portrait_alias_team
    ON player_portrait_alias(league_shortcut, season_start_year, team_name);
