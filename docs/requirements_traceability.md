# Assignment requirements traceability

This matrix maps the supplied 16-page *Bundesliga Match Intelligence* brief to the project implementation. A `runtime evidence` item must be generated from the populated database on the target machine; source-code presence alone is not proof that live data exists.

| Brief requirement | Project location / evidence | Acceptance method |
|---|---|---|
| 1. and 2. Bundesliga, seasons 2010–2025 | `src/config.py`, `src/extract/historical.py`, `data/raw/` | 32 league-season combinations present; 306 matches and 18 clubs when complete |
| Raw responses saved before transformation | `src/extract/`, `data/raw/` | Raw JSON exists and `--from-raw` rebuild succeeds without API calls |
| OpenLigaDB match and official table data | `getmatchdata`, `getbltable` in `src/extract/client.py` | Raw manifests and `table_validation` rows |
| Available teams and season goal-getters | `getavailableteams`, `getgoalgetters` client methods and `--include-reference-endpoints` | Raw reference endpoint files loaded into `ref_available_team` and `ref_goal_getter`; use only the fields the API supplies |
| PostgreSQL dimensions and facts | `sql/01_schema.sql` | Primary keys, foreign keys, check constraints and row-count validation |
| Official table reconciliation | `table_validation`, SQL exercise 11 | All discrepancies listed; unusable provider snapshots distinguished from points deductions |
| 18 SQL analysis exercises | `sql/03_analysis_queries.sql`, `docs/SQL_Analysis_Queries.md`, Streamlit SQL Lab | Execute exercises 01–17; exercise 18 via EXPLAIN benchmark |
| Elo ratings and no future leakage | `src/models/elo.py`, `tests/test_elo.py`, `tests/test_end_to_end_guardrails.py` | Pre-match ratings and chronological tests; train 2010–2018, test 2019–2025 |
| Three-way probabilities and historical baseline | `src/models/evaluation.py`, `model_prediction`, `model_evaluation` | Brier score, log loss, accuracy and calibration diagnostics |
| 10,000-run Poisson season simulation | `src/models/simulation.py`, `sim_results` | 10,000 simulations for each stored season/matchday snapshot |
| Idempotent and incremental ETL | `src/database/loader.py`, `src/extract/historical.py`, `src/pipeline.py` | Repeat full/from-raw and incremental mode; no duplicate fact rows |
| ETL logs and at least 12 DQ checks | `etl_run_log`, `dq_results`, `src/quality/checks.py` | Export with `scripts/export_submission_evidence.py` |
| One-command operation and retries | `src/pipeline.py`, `scripts/run_pipeline.ps1` | Run pipeline and inspect step logs |
| At least 10 automated tests | `tests/` | `pytest -q -ra` |
| Docker PostgreSQL and app container | Root `docker-compose.yml`, `Dockerfile`, `.dockerignore` | `docker compose config`; `docker compose up -d --build`; verify both services healthy |
| Required Streamlit pages | `pages/` | AppTest / `scripts/validate_dashboard.py`; manually confirm filters and interactions |
| ER diagram, data dictionary, workflow and insights | `docs/`, `reports/insights_report.md` | Review all documentation and include measured outputs |
| EXPLAIN ANALYZE before/after | `scripts/performance_benchmark.py`, `reports/performance_benchmark.md` | Report actual plans and timings; do not claim a speedup unless measured |
| Notebook checkpoint | `notebooks/01_openligadb_api_exploration.ipynb` | Run against local raw JSON; inspect a full match and three match result types |
| Presentation / 10-minute demo | `docs/demo_script.md` | Deliver the live demo using actual results |

## Important scope boundary: player rosters

The brief asks for top scorers per season and penalty share. It mentions OpenLigaDB's `getgoalgetters` endpoint, which provides season goal-getter rows, and `getavailableteams`, which provides clubs. The brief does not define a full player-roster source or require appearances, assists, squad membership or playing positions. The Player Statistics page therefore reports recorded scorer data only. A complete registered squad list requires a separate roster data provider and must not be inferred from goal events.

## Known source-data limitations

The API is community-maintained. Missing minutes, scorer identities, running scores, incomplete events and unusable official snapshots are preserved and reported. Analyses that require a trustworthy event order exclude affected matches. The project must not fabricate source values to make validation counts look complete.
