# Data dictionary

This dictionary describes the PostgreSQL warehouse defined in `sql/01_schema.sql`. The SQL schema is authoritative for exact types, nullability, keys and constraints. All match timestamps are stored as `TIMESTAMPTZ` in UTC.

## Dimensions and source-reference tables

| Table | Column | Meaning |
|---|---|---|
| `dim_league` | `league_shortcut` | Primary key: `bl1` or `bl2`. |
|  | `league_name` | Human-readable competition name. |
|  | `tier` | League tier, 1 or 2. |
| `dim_team` | `team_id` | OpenLigaDB team identifier; primary key. |
|  | `team_name` | Current/source club name. |
|  | `short_name` | Optional short display name. |
|  | `icon_url` | Optional club badge URL. |
| `dim_venue` | `venue_id` | OpenLigaDB venue identifier; primary key. |
|  | `city` | Venue city. |
|  | `stadium` | Stadium name. |
| `ref_available_team` | `league_shortcut`, `season_start_year`, `team_id` | Composite key identifying a club in a league-season. |
|  | `team_name`, `short_name`, `team_icon_url`, `team_group_name`, `tla`, `wikidata_id` | Season-specific source metadata. |
|  | `raw_record`, `fetched_at` | Preserved source JSON and retrieval timestamp. |
| `ref_goal_getter` | `league_shortcut`, `season_start_year`, `goal_getter_id` | Composite key for a season scorer snapshot. |
|  | `goal_getter_name`, `goal_count` | Scorer name and source-reported goal total. |
|  | `raw_record`, `fetched_at` | Preserved source JSON and retrieval timestamp. |

## Match and goal facts

| Table | Column | Meaning |
|---|---|---|
| `fact_match` | `match_id` | OpenLigaDB match identifier; primary key. |
|  | `league_shortcut`, `season_start_year`, `matchday` | Competition, season start year and matchday. |
|  | `kickoff_utc`, `last_update_utc` | Kickoff and latest source-update timestamps. |
|  | `home_team_id`, `away_team_id`, `venue_id` | Foreign keys to the participating clubs and optional venue. |
|  | `home_goals_ht`, `away_goals_ht` | Nullable half-time score. |
|  | `home_goals_ft`, `away_goals_ft` | Nullable full-time score. |
|  | `is_finished` | Whether the source marks the match finished. |
|  | `attendance` | Nullable reported attendance. |
| `fact_goal` | `goal_id` | Source goal-event identifier; primary key. |
|  | `match_id` | Parent match foreign key. |
|  | `minute` | Nullable match minute. |
|  | `scorer_id`, `scorer_name` | Nullable scorer identity. |
|  | `scoring_team_id` | Team credited with the recorded goal. |
|  | `score_home_after`, `score_away_after` | Nullable running score after the event. |
|  | `score_is_reconstructed` | True when running score was reconstructed from ordered source events. |
|  | `is_penalty`, `is_own_goal`, `is_overtime` | Goal-event classification flags. |

## Validation and model tables

| Table | Main columns | Meaning |
|---|---|---|
| `table_validation` | `league_shortcut`, `season_start_year`, `team_id` | Composite key for a team-season comparison. |
|  | `official_points`, `computed_points`, `points_diff`, `official_rank`, `computed_rank` | Official and reconstructed standings measures. |
|  | `official_matches`, `official_goals_for`, `official_goals_against`, `official_wins`, `official_draws`, `official_losses` | Official-table source statistics where available. |
|  | `official_data_status`, `exception_reason`, `validated_at` | Source usability, documented exception and validation timestamp. |
| `elo_rating` | `team_id`, `match_id` | Composite key for a team's rating update at a match. |
|  | `rating_before`, `rating_after`, `k_factor` | Pre-match rating, post-match rating and update factor. |
| `model_prediction` | `match_id` | Match-level prediction key. |
|  | `rating_diff`, `p_home`, `p_draw`, `p_away` | Elo difference and three-way probabilities. |
|  | `baseline_home`, `baseline_draw`, `baseline_away` | Historical-rate baseline probabilities. |
|  | `predicted_outcome`, `actual_outcome`, `is_test` | Prediction, observed result and test-split flag. |
|  | `predicted_home_goals`, `predicted_away_goals`, `generated_at` | Expected goal means and creation time. |
| `model_evaluation` | `split_name`, `metric_name`, `metric_value`, `sample_size` | Model metric by training/test split and sample size. |
| `model_calibration` | `split_name`, `outcome`, `probability_bin` | Calibration group key. |
|  | `predicted_probability`, `observed_frequency`, `sample_size`, `calculated_at` | Predicted versus observed rate and support. |
| `sim_results` | `league_shortcut`, `season_start_year`, `as_of_matchday`, `team_id` | Composite key for one team in one simulation snapshot. |
|  | `expected_points`, `p_title`, `p_top4`, `p_relegation` | Mean points and simulated title/top-four/relegation probabilities. |
|  | `n_sims`, `run_at` | Number of trials and execution timestamp. |

## Operational and analytical tables

| Table | Column | Meaning |
|---|---|---|
| `etl_run_log` | `run_id` | Identity primary key for one pipeline-step attempt. |
|  | `pipeline_step`, `started_at`, `finished_at`, `status` | Step name, timestamps and `RUNNING`/`SUCCESS`/`FAILED` state. |
|  | `rows_extracted`, `rows_loaded`, `watermark`, `error_message` | Counts, incremental position and failure detail. |
| `dq_results` | `check_id` | Identity primary key for one quality result. |
|  | `run_id`, `rule_name`, `table_name` | Related ETL run, rule and checked table. |
|  | `severity`, `passed`, `failed_rows`, `checked_at`, `details` | Severity, result, affected-row count, timestamp and explanation. |
| `mart_season_summary` | `league_shortcut`, `season_start_year` | Composite key for season-level summary. |
|  | `total_matches`, `finished_matches`, `scored_matches`, `total_goals`, `goals_per_match` | Match and goal coverage measures. |
|  | `home_win_pct`, `draw_pct`, `away_win_pct` | Outcome percentages. |
|  | `zero_attendance_matches`, `missing_attendance_matches`, `refreshed_at` | Attendance-quality counts and refresh time. |
| `mart_team_season` | `league_shortcut`, `season_start_year`, `team_id` | Composite key for one club-season. |
|  | `played`, `wins`, `draws`, `losses` | Match record. |
|  | `goals_for`, `goals_against`, `goal_difference`, `points`, `position` | Table measures and final position. |
|  | `home_points`, `away_points`, `refreshed_at` | Home/away points and mart refresh time. |

## Views

| View | Grain | Meaning |
|---|---|---|
| `fact_team_match` | Two rows per finished match | One home-team perspective and one away-team perspective, used for form and streak analyses. |

Nullable source values are retained as nullable rather than replaced with invented values. Refer to `docs/data_quality_and_limitations.md` for source-coverage caveats and `docs/data_model_and_sql.md` for the ER diagram and analytical SQL catalogue.
