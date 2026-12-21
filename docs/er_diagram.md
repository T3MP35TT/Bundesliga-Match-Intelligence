# PostgreSQL Entity Relationship Diagram

The diagrams below describe the tables and the relationships declared in `sql/01_schema.sql` and `sql/04_api_enrichment.sql`. The SQL files are authoritative for exact column types, constraints and indexes.

## Core match and reference data

```mermaid
erDiagram
    DIM_LEAGUE ||--o{ FACT_MATCH : competition
    DIM_TEAM ||--o{ FACT_MATCH : home_team
    DIM_TEAM ||--o{ FACT_MATCH : away_team
    DIM_VENUE ||--o{ FACT_MATCH : venue
    FACT_MATCH ||--o{ FACT_GOAL : contains
    FACT_MATCH ||--o{ FACT_MATCH_RESULT : has_result_stages

    DIM_LEAGUE ||--o{ REF_AVAILABLE_TEAM : season_teams
    DIM_TEAM ||--o{ REF_AVAILABLE_TEAM : team_reference
    DIM_LEAGUE ||--o{ REF_GOAL_GETTER : scorer_reference
    DIM_LEAGUE ||--o{ REF_AVAILABLE_GROUP : matchday_reference
    DIM_LEAGUE ||--o{ REF_COMPETITION_SEASON : season_metadata

    DIM_LEAGUE {
        varchar league_shortcut PK
        varchar league_name
        smallint tier
    }
    DIM_TEAM {
        integer team_id PK
        varchar team_name
        varchar short_name
        varchar icon_url
        varchar tla
        varchar wikidata_id
    }
    DIM_VENUE {
        integer venue_id PK
        varchar city
        varchar stadium
    }
    FACT_MATCH {
        integer match_id PK
        varchar league_shortcut FK
        smallint season_start_year
        integer home_team_id FK
        integer away_team_id FK
        integer venue_id FK
        timestamptz kickoff_utc
        smallint home_goals_ft
        smallint away_goals_ft
        boolean is_finished
    }
    FACT_GOAL {
        integer goal_id PK
        integer match_id FK
        smallint minute
        integer scorer_id
        integer scoring_team_id
        smallint score_home_after
        smallint score_away_after
    }
    FACT_MATCH_RESULT {
        integer match_id PK, FK
        integer result_order_id PK
        integer result_type_id
        varchar result_type_kind
        smallint home_points
        smallint away_points
    }
    REF_AVAILABLE_TEAM {
        varchar league_shortcut PK, FK
        smallint season_start_year PK
        integer team_id PK, FK
        varchar team_name
        jsonb raw_record
    }
    REF_GOAL_GETTER {
        varchar league_shortcut PK, FK
        smallint season_start_year PK
        integer goal_getter_id PK
        varchar goal_getter_name
        integer goal_count
    }
    REF_AVAILABLE_GROUP {
        varchar league_shortcut PK, FK
        smallint season_start_year PK
        smallint group_order_id PK
        integer group_id
        varchar group_name
    }
    REF_COMPETITION_SEASON {
        varchar league_shortcut PK, FK
        smallint season_start_year PK
        integer source_league_id
        varchar source_league_name
    }
}
```

## Validation, modelling and analytics

```mermaid
erDiagram
    DIM_LEAGUE ||--o{ TABLE_VALIDATION : competition
    DIM_TEAM ||--o{ TABLE_VALIDATION : team
    DIM_TEAM ||--o{ ELO_RATING : rated_team
    FACT_MATCH ||--o{ ELO_RATING : rating_update
    FACT_MATCH ||--o| MODEL_PREDICTION : prediction
    DIM_LEAGUE ||--o{ SIM_RESULTS : competition
    DIM_TEAM ||--o{ SIM_RESULTS : simulated_team
    DIM_LEAGUE ||--o{ MART_SEASON_SUMMARY : season_summary
    DIM_LEAGUE ||--o{ MART_TEAM_SEASON : competition
    DIM_TEAM ||--o{ MART_TEAM_SEASON : team
    ETL_RUN_LOG ||--o{ DQ_RESULTS : quality_checks

    TABLE_VALIDATION {
        varchar league_shortcut PK, FK
        smallint season_start_year PK
        integer team_id PK, FK
        integer official_points
        integer computed_points
        integer points_diff
        varchar official_data_status
    }
    ELO_RATING {
        integer team_id PK, FK
        integer match_id PK, FK
        numeric rating_before
        numeric rating_after
        numeric k_factor
    }
    MODEL_PREDICTION {
        integer match_id PK, FK
        numeric p_home
        numeric p_draw
        numeric p_away
        boolean is_test
    }
    MODEL_EVALUATION {
        bigint evaluation_id PK
        varchar split_name
        varchar metric_name
        numeric metric_value
    }
    MODEL_CALIBRATION {
        varchar split_name PK
        varchar outcome PK
        smallint probability_bin PK
        timestamptz calculated_at PK
        numeric predicted_probability
        numeric observed_frequency
    }
    SIM_RESULTS {
        varchar league_shortcut PK, FK
        smallint season_start_year PK
        smallint as_of_matchday PK
        integer team_id PK, FK
        numeric expected_points
        numeric p_title
        numeric p_top4
        numeric p_relegation
        integer n_sims
    }
    ETL_RUN_LOG {
        bigint run_id PK
        varchar pipeline_step
        varchar status
        integer rows_extracted
        integer rows_loaded
    }
    DQ_RESULTS {
        bigint check_id PK
        bigint run_id FK
        varchar rule_name
        varchar severity
        boolean passed
        integer failed_rows
    }
    MART_SEASON_SUMMARY {
        varchar league_shortcut PK, FK
        smallint season_start_year PK
        integer total_matches
        integer finished_matches
        numeric goals_per_match
    }
    MART_TEAM_SEASON {
        varchar league_shortcut PK, FK
        smallint season_start_year PK
        integer team_id PK, FK
        integer played
        integer points
        smallint position
    }
}
```

## Views and relationships that are not enforced by foreign keys

- `fact_team_match_base` is a materialized view built from the home and away perspectives of finished rows in `fact_match`. It is refreshed by the pipeline after source loading.
- `fact_team_match` is the public SQL view over `fact_team_match_base`; it produces two team-perspective rows per completed match. It is not a base table.
- `ref_result_type` is a lookup catalogue. `fact_match_result.result_type_id` is retained as source metadata, but the schema does not declare a foreign-key constraint between those two columns.
- `fact_goal.scorer_id` and `fact_goal.scoring_team_id` are source identifiers; the schema does not declare foreign keys to `dim_team` or `ref_goal_getter` for those values.
- `model_evaluation` and `model_calibration` store model metrics and calibration bins. They are not foreign-key-linked to a particular ETL run.
- `ref_available_group` and `ref_competition_season` are season-scoped source reference tables. The schema links them to `dim_league`; the match group ID is stored as source metadata on `fact_match` rather than as a declared foreign key.

## How to read the diagram

- `PK` means primary key: uniquely identifies a row.
- `FK` means foreign key: links a row to another table.
- A composite primary key uses more than one column.
- `||--o{` means one parent row can be linked to zero or many child rows.
- The diagrams show declared relationships. Semantic associations without database foreign-key constraints are documented separately above.

See `docs/data_dictionary.md` for each table's grain, key and purpose.
