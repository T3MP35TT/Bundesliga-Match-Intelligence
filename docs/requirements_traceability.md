# Requirements traceability

This guide maps the supplied Bundesliga Match Intelligence project brief to the implementation areas and the evidence used for acceptance. Runtime evidence must come from the populated database; the presence of a source-code file alone is not proof that the feature was executed.

| Requirement area | Implementation | Acceptance evidence |
|---|---|---|
| 1. and 2. Bundesliga, 2010/11–2025/26 | `src/config.py`, `src/extract/`, `data/raw/` | 32 league-season combinations audited |
| Preserve raw responses before transformation | `src/extract/`, `data/raw/` | Raw audit and offline `--from-raw` rebuild |
| Match, official-table and reference API data | OpenLigaDB client methods | Raw snapshots and corresponding reference/validation rows |
| PostgreSQL schema and warehouse | `sql/01_schema.sql`, `src/database/` | Schema, keys, constraints and populated database |
| Reconstructed official tables | `table_validation`, analytics code | Discrepancies and unusable source snapshots explicitly reported |
| 18 analytical SQL exercises | `sql/03_analysis_queries.sql` | SQL validator and result outputs; exercise 18 benchmarked separately |
| Elo and no-future leakage | `src/models/elo.py`, tests | Chronological train/test split and leakage guardrails |
| Three-way probabilities and evaluation | `src/models/evaluation.py` | Brier, log loss, accuracy and calibration outputs |
| Season simulations | `src/models/simulation.py` | 10,000 seeded runs per stored matchday snapshot |
| Idempotent / incremental ETL | `src/database/loader.py`, `src/pipeline.py`, extraction code | Repeatable raw rebuild and incremental run logs |
| ETL and data-quality evidence | `etl_run_log`, `dq_results`, `src/quality/` | Exported CSVs and screenshots |
| Docker local environment | `docker-compose.yml`, `Dockerfile` | Compose configuration and working local stack |
| Streamlit application | `app.py`, `analysis_pages/`, `sections/`, `app_pages/` | Dashboard validation and interactive review |
| Database documentation | `docs/data_model_and_sql.md` | ERD, grain definitions and analytical SQL catalogue |
| Cloud deployment | `cloud-deploy`, Streamlit Community Cloud, Neon | Hosted dashboard configuration and secret boundaries |
| Performance benchmark | `scripts/performance_benchmark.py` | Actual before/after plans and timings |
| Automated tests | `tests/`, `pyproject.toml` | Recorded test output and repeatable command |
| Documentation and handoff | Root README and `docs/` | Consolidated guides and submission evidence |

## Scope boundary: player roster

The brief's player-related source endpoints provide season goal-getter records, not a complete registered squad, appearance list, position history or full captaincy feed. The Player Statistics page therefore reports recorded scorer data and verified role metadata only. It must not be described as a complete roster database.

## Source-data caveat

Missing goal minutes, scorer identities, event rows and unusable official-table snapshots are disclosed in the data-quality guide. They are provider limitations unless a safe, documented source correction is available; they must not be filled with invented values to make the dataset appear complete.
