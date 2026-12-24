# Pipeline and data guide

## Source scope

The required source is OpenLigaDB. `bl1` represents 1. Bundesliga and `bl2` represents 2. Bundesliga. The season argument is the start year: `2024` is 2024/25. The historical extraction covers 2010 through 2025 for both leagues: 32 league-season combinations.

The collection process stores raw endpoint responses before parsing. The main files are `data/raw/{league}_{season}.json` and `data/raw/{league}_{season}_official_table.json`. Reference endpoint responses are retained under the structured `data/raw/{league}/{season}/` folders and the `_reference` folder. The 2026/27 first-league raw files are an optional current-season extension.

## Pipeline stages

1. **Extract:** OpenLigaDB requests use request spacing, timeout, retry/backoff and cache-first behaviour. Full and incremental modes are available.
2. **Raw layer:** API responses are persisted as JSON so the historical warehouse can be rebuilt offline.
3. **Transform:** nested JSON is flattened into match, goal, team, venue and reference records. Missing provider fields stay NULL rather than being fabricated.
4. **Load:** PostgreSQL dimensions and facts are loaded with conflict-aware/idempotent operations. A match's goal events are replaced as a set in one transaction while separately audited recovery events are preserved.
5. **Validate:** source, table, goal-event, model and simulation rules are recorded in `dq_results`; every pipeline step is recorded in `etl_run_log`.
6. **Model:** Elo ratings and pre-match predictions are produced in kickoff order with a chronological train/test split.
7. **Simulate:** vectorised Poisson/Monte Carlo simulation creates 10,000-run season snapshots.
8. **Marts:** analytical views/tables are refreshed for the Streamlit app.

## Commands

Offline rebuild from the bundled raw files:

```powershell
python -m src.pipeline --mode full --from-raw --simulations 10000 --seed 42
```

Full API-backed extraction (only when new provider data is needed):

```powershell
python -m src.pipeline --mode full
```

Incremental API-backed refresh:

```powershell
python -m src.pipeline --mode incremental
```

Model-only recalculation using facts already in PostgreSQL:

```powershell
python -m src.pipeline --models-only --simulations 10000 --seed 42
```

`--from-raw` is the no-network path. `--mode incremental` checks unfinished or changed data and should be used when updating provider data, not as a dashboard start command.

## Data model

The core schema includes `dim_league`, `dim_team`, `dim_venue`, `fact_match`, `fact_goal`, `table_validation`, `elo_rating`, `model_prediction`, `model_evaluation`, `model_calibration`, `sim_results`, `etl_run_log` and `dq_results`. The `fact_team_match` view/materialized relation supplies one row per team per fixture for window-function and form analysis. SQL definitions are in `sql/01_schema.sql`, `sql/02_indexes.sql` and `sql/04_api_enrichment.sql`.

The numbered analytical queries are in `sql/03_analysis_queries.sql`. The optional, separately audited API-Football recovery import is defined in `sql/api_football_goal_recovery_import.sql` and can be staged from the retained provider responses with `scripts/stage_api_football_goal_recovery.py`; it is not needed for the standard OpenLigaDB-only historical rebuild. The Research Workbench SQL Lab restricts interactive execution to read-only SELECT/CTE statements.

## Request logs and local state

`data/processed/api_requests.jsonl` and `data/processed/api_request_state.json` retain request audit and pacing state for live extraction. They are not raw historical inputs. The hash-addressed `data/raw/_api_cache/` is a regenerable response cache; it is intentionally excluded from the clean submission tree. The required endpoint snapshots remain in the raw season/reference JSON files.

## Optional source supplements

A small, separately audited API-Football goal-event recovery supplement is retained under `data/raw/api_football_goal_events/`. Its staged import tool and SQL import are kept only to preserve provenance and reproducibility for the already-audited additions; they are not required to call during the standard OpenLigaDB-only historical rebuild. The dashboard itself makes no external API requests.
