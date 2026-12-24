# Data model and analytical SQL

## 1. Warehouse design

The warehouse separates descriptive dimensions, match and goal facts, season-scoped source references, model outputs and analytical marts. The exact column types, constraints and indexes are defined by the SQL files under `../sql/`; those files are authoritative.

## 2. Core entity relationships

```mermaid
erDiagram
  DIM_LEAGUE ||--o{ FACT_MATCH : competition
  DIM_TEAM ||--o{ FACT_MATCH : home_team
  DIM_TEAM ||--o{ FACT_MATCH : away_team
  DIM_VENUE ||--o{ FACT_MATCH : venue
  FACT_MATCH ||--o{ FACT_GOAL : contains
  FACT_MATCH ||--o{ FACT_MATCH_RESULT : result_stages
  DIM_LEAGUE ||--o{ REF_AVAILABLE_TEAM : season_teams
  DIM_TEAM ||--o{ REF_AVAILABLE_TEAM : team_reference
  DIM_LEAGUE ||--o{ REF_GOAL_GETTER : season_scorers
  DIM_LEAGUE ||--o{ REF_AVAILABLE_GROUP : matchdays
  DIM_LEAGUE ||--o{ REF_COMPETITION_SEASON : season_metadata
  DIM_LEAGUE ||--o{ TABLE_VALIDATION : table_comparison
  DIM_TEAM ||--o{ TABLE_VALIDATION : team_comparison
  DIM_TEAM ||--o{ ELO_RATING : rated_team
  FACT_MATCH ||--o{ ELO_RATING : rating_update
  FACT_MATCH ||--o| MODEL_PREDICTION : pre_match_prediction
  DIM_LEAGUE ||--o{ SIM_RESULTS : simulation_competition
  DIM_TEAM ||--o{ SIM_RESULTS : simulated_team
  ETL_RUN_LOG ||--o{ DQ_RESULTS : quality_checks
```

## 3. Main tables and grain

| Table / view | Grain | Purpose |
|---|---|---|
| `dim_league` | One row per competition | Competition label and tier |
| `dim_team` | One row per source team ID | Club name, short name, badge and optional identity metadata |
| `dim_venue` | One row per venue ID | Stadium and city |
| `ref_competition_season` | One row per league-season | Source competition identifiers and season metadata |
| `ref_available_team` | One team per league-season | Season-specific team names, crest URL and source payload |
| `ref_goal_getter` | One scorer per league-season | Source season goal-getter snapshot |
| `ref_available_group` | One group per league-season | Matchday/round ID and label |
| `ref_result_type` | One global result type | Stable result-stage catalogue |
| `fact_match` | One row per match | Fixture, kickoff, status, teams, venue, score, attendance and source metadata |
| `fact_match_result` | One result stage per match/order | Half-time, 90-minute, extra-time and penalty result stages |
| `fact_goal` | One row per recorded goal event | Scorer, minute, scoring team, running score and event flags |
| `table_validation` | One team per league-season | Reconstructed versus provider standings and source usability |
| `fact_team_match_base` | Two team perspectives per finished match | Indexed materialized backing relation for team form analysis |
| `fact_team_match` | Two team perspectives per finished match | Public view over `fact_team_match_base` |
| `elo_rating` | One team per match | Pre/post-match rating and update information |
| `model_prediction` | One prediction per match | Home/draw/away probability, baseline, outcome and split |
| `model_evaluation` | One metric per split/run | Accuracy, Brier, log loss and baseline metrics |
| `model_calibration` | One outcome/probability bin/run | Predicted versus observed frequency |
| `sim_results` | One team per simulation snapshot | Expected points and title/top-four/bottom-three probabilities |
| `etl_run_log` | One pipeline-step attempt | Timing, status, row counts and errors |
| `dq_results` | One rule outcome per run | Severity, pass/fail, failed rows and details |
| `mart_season_summary` | One row per league-season | Coverage, scoring, outcome and attendance summaries |
| `mart_team_season` | One team per league-season | Appearances, W/D/L, goals, points, home/away splits and reconstructed rank |

All timestamps are stored in UTC (`TIMESTAMPTZ`). Source values that are unavailable remain NULL unless a deterministic reconstruction is supported and audited.

## 4. Relationship and interpretation notes

- `fact_match` references `dim_league`, `dim_team` for both home and away teams, and optionally `dim_venue`.
- `fact_goal` and `fact_match_result` belong to a match. Goal scorer and scoring-team IDs are retained as source identifiers; they are not necessarily enforced foreign keys.
- Season reference tables are keyed by league and season, and where relevant by team/scorer/group.
- `fact_team_match` is a read-only analytical view over the indexed `fact_team_match_base` relation. It is not a physical base table.
- `table_validation.official_data_status='VALID'` means the source snapshot contains usable standings statistics. `SOURCE_UNUSABLE_ALL_ZERO` means the provider returned team rows with all-zero standings values; this is not evidence of a points deduction.

## 5. Analytical SQL catalogue

The 18 numbered assignment exercises are implemented in `../sql/03_analysis_queries.sql`. The Streamlit SQL Lab is read-only. The exercise catalogue covers:

1. Reconstruct final league tables and identify champions.
2. Home-win, draw and away-win percentages by season.
3. Compare home advantage around 2020/21 and distinguish zero from missing attendance.
4. Goals per match and goal-minute buckets.
5. Half-time leaders, trailing-team wins and second-half reversals.
6. Largest verified two-goal comeback.
7. Late goals that changed the lead state.
8. Top scorers and penalty share using eligible event data.
9. Attendance by venue and attendance/home-points association.
10. Highest-scoring matchday.
11. Provider official-table reconciliation and unusable snapshots.
12. Goal-event count reconciliation against full-time scores.
13. Longest unbeaten streak by team.
14. Rolling five-match points by team.
15. Promoted-team performance and pre-promotion Elo.
16. Highest Elo ratings reached.
17. Share of test-set matches won by the Elo favourite.
18. `EXPLAIN (ANALYZE, BUFFERS)` performance comparison for the rolling-form query.

Some event-driven exercises deliberately exclude matches with incomplete or invalid event sequences. Their eligible sample is narrower than the full match table; see [Data quality and limitations](data_quality_and_limitations.md).

## 6. Useful SQL files

| File | Role |
|---|---|
| `sql/01_schema.sql` | Base tables, keys and constraints |
| `sql/02_indexes.sql` | Supporting indexes |
| `sql/03_analysis_queries.sql` | Numbered analytical exercise source |
| `sql/04_api_enrichment.sql` | Additive API metadata enrichment |
| `sql/api_football_goal_recovery_import.sql` | Optional, separately audited goal-event supplement import |

Do not maintain a second independently edited copy of the SQL exercises in documentation. Update the executable SQL source and this guide together when an exercise changes.
