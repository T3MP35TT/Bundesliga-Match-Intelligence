# Data Dictionary

| Table/view | Grain | Primary key | Purpose |
|---|---|---|---|
| `dim_league` | One row per competition | `league_shortcut` | League label and tier |
| `dim_team` | One row per API team ID | `team_id` | Club name, icon, team group, TLA and Wikidata identity |
| `ref_available_team` | One team per league-season | league + season + team | Season-specific team labels, crest URL and raw API payload |
| `ref_goal_getter` | One goal-getter per league-season | league + season + goal-getter ID | OpenLigaDB season goal-getter count and raw API payload |
| `ref_result_type` | One global result type | `result_type_id` | Stable mapping to HalfTime, After90Minutes, AfterExtraTime, AfterPenalties or Unknown |
| `ref_available_group` | One group per league-season | league + season + group order | Matchday/round ID, official group name and raw API payload |
| `ref_competition_season` | One source competition-season | league + season | OpenLigaDB league ID/name/season metadata |
| `dim_venue` | One row per venue ID | `venue_id` | City and stadium |
| `fact_match` | One row per match | `match_id` | Fixture, kickoff, status, score, attendance, source league/timezone and matchday group metadata |
| `fact_match_result` | One source result stage per match/order | match + result order | Every half-time, 90-minute, extra-time and penalty result with source description and machine-readable kind |
| `fact_goal` | One row per goal event | `goal_id` | Scorer, minute, scoring team, running score, reconstruction flag, event comment and goal flags |
| `table_validation` | One team per league-season | league + season + team | Official versus computed points, source usability status and discrepancy notes |
| `elo_rating` | One team per match | team + match | Pre/post match rating and K-factor |
| `sim_results` | One team per simulation snapshot | league + season + matchday + team | Expected points and race probabilities |
| `etl_run_log` | One pipeline step attempt | `run_id` | Start/end/status/row counts/errors |
| `dq_results` | One rule result per run | `check_id` | Severity, pass/fail and failed-row count |
| `model_prediction` | One prediction per match | `match_id` | Three-way probabilities, baseline, outcome and split |
| `model_evaluation` | One metric per split/run | `evaluation_id` | Brier, accuracy and baseline results |
| `model_calibration` | One outcome/probability bin/run | composite key | Predicted versus observed frequency |
| `fact_team_match_base` | Two rows per finished match | Materialized view; unique team-match perspective | Indexed home/away perspective used to support rolling-form analysis; refreshed by the pipeline after source loading |
| `fact_team_match` | Two rows per finished match | View over `fact_team_match_base` | Public read-only home/away perspective for form and streak analysis; not a base table |

All timestamps are stored in UTC (`TIMESTAMPTZ`). Scores and attendance are nullable when the source does not provide them. Missing source values are not converted to fabricated zeros except for score-after-goal fields where the API event indicates the running 0–0 baseline.


## Analytical marts

### `mart_season_summary`
One row per league-season containing match coverage, scoring averages, outcome percentages, and attendance completeness. Refreshed with idempotent `ON CONFLICT` upserts after ERROR-level data-quality checks pass.

### `mart_team_season`
One row per team, league and season containing appearances, W/D/L, goals, goal difference, points, home/away points and reconstructed position. Refreshed from `fact_team_match` and ranked by points, goal difference and goals scored.


### Official table source status
`official_data_status='VALID'` means the API snapshot contains populated standings statistics and can be compared with reconstructed match facts. `SOURCE_UNUSABLE_ALL_ZERO` means the API returned a team list but all standings statistics were zero; the raw response is retained under `data/raw`, `points_diff` is NULL, and the rows must not be interpreted as points deductions. The documented OpenLigaDB `BlTableTeam` response does not include an official rank field, so `official_rank` remains NULL unless a response explicitly supplies one.


### Goal-event source fields
`scoring_team_id` records the source team credited with the goal. `score_is_reconstructed` is true only when a missing running score was deterministically rebuilt from the known scoring team and a complete prior score sequence. `score_home_after` and `score_away_after` remain nullable when the source cannot support a safe reconstruction. `minute` remains NULL when OpenLigaDB omits it; legacy injury-time encodings such as `901` are normalized to elapsed minute `91`.

### API metadata enrichment

`sql/04_api_enrichment.sql` adds source metadata without replacing historical facts. `fact_match_result` preserves every `matchResults` item rather than flattening the response to only half-time and full-time scores. The parser prefers `resultTypeKind` (`HalfTime`, `After90Minutes`, `AfterExtraTime`, `AfterPenalties`) and retains semantic-name fallbacks for older `Unknown` records. The global `ref_result_type` catalogue is populated only from `/getresulttypes`; global ID-to-kind mappings are not inferred from per-match legacy numeric IDs.

`fact_match.group_name` and `ref_available_group` support matchday navigation. `dim_team` stores optional TLA and Wikidata IDs, while `ref_available_team` retains their season-scoped source payload. `event_comment` stores the source comment for a goal event. The enrichment backfill reads existing `data/raw` JSON and updates only these added fields/new tables; it does not modify final scores, kickoff, match completion, goal counts, Elo, predictions or simulations.


## Relationship notes

- `fact_match` references `dim_league`, `dim_team` twice (home and away), and optionally `dim_venue`.
- `fact_goal` and `fact_match_result` reference `fact_match`. Goal scorer and scoring-team IDs are retained as source identifiers; they are not declared foreign keys.
- Season reference tables (`ref_available_team`, `ref_goal_getter`, `ref_available_group`, `ref_competition_season`) reference `dim_league`; `ref_available_team` also references `dim_team`.
- `table_validation`, `sim_results`, and the analytical marts reference their relevant league/team dimensions. `elo_rating` references both `dim_team` and `fact_match`.
- `model_prediction` references `fact_match`; `dq_results` references `etl_run_log`. Model metric tables are standalone records.
- See `docs/er_diagram.md` for the complete relationship diagram and the associations that are descriptive rather than enforced foreign keys.
