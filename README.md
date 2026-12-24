# Bundesliga Match Intelligence

**Elo Ratings, Season Simulations and the Truth About Home Advantage with OpenLigaDB**

An end-to-end sports analytics and data-engineering platform for the German 1. Bundesliga and 2. Bundesliga. It collects historical match and official-table data, stores the source records in PostgreSQL, reconstructs league standings, evaluates a chronological Elo model, simulates season outcomes with vectorised Monte Carlo, and exposes the results through a Streamlit intelligence workspace.

## Project scope and bundled data

The assignment's historical scope is 16 seasons (2010/11–2025/26) across two competitions: 32 league-season combinations and 9,792 matches. The complete reproducibility ZIP includes the raw OpenLigaDB JSON responses for all 32 historical match seasons and their official tables under `data/raw/`. The companion `Bundesliga_Match_Intelligence_Raw_Data.zip` is also in the project root for GitHub Releases and clean-clone restoration. A separate 2026/27 1. Bundesliga season file is included as a current-season extension; it is not counted as part of the 32-season historical scope. To follow the assignment's Git policy, raw JSON and the companion ZIP are git-ignored; the publisher uploads the bundle as a release asset.

Run the raw-data audit before rebuilding:

```powershell
python scripts/audit_raw_data.py
```

The audit is fully offline. In the bundled snapshot, all 32 historical match files contain 306 matches and all 306 are marked finished. The audit also checks the 32 official-table files and preserves the known BL2 2010/11 all-zero official-table response as an unusable source exception. It never changes or fabricates provider records.

OpenLigaDB is volunteer-maintained. The project retains missing score components, goal minutes, scorer identity, attendance and event-sequence discrepancies as source-quality limitations. In particular, missing attendance is not interpreted as proof of a closed-door match, and event-derived analyses exclude records that cannot be reconciled safely. See `docs/exception_resolution_guide.md` and the generated `reports/insights_report.md` for the recorded exceptions.

## Capabilities

- Cache-first OpenLigaDB extraction for `bl1` and `bl2`, including `getmatchdata` and `getbltable`.
- Raw-first rebuild: PostgreSQL can be rebuilt from local JSON with no network calls.
- PostgreSQL dimensional warehouse with keys, constraints and analytical indexes. The required two-row-per-match `fact_team_match` SQL view is backed by an indexed materialized relation refreshed after source loads.
- Idempotent upserts, transactional goal replacement and incremental refresh.
- Reconstructed standings and official-table reconciliation with documented exceptions.
- 18 numbered SQL analysis exercises; the validator executes 20 read-only SQL statements because several exercises are split into sub-queries. Exercise 18 is a separate EXPLAIN ANALYZE before/after index benchmark.
- Chronological Elo ratings; training seasons 2010–2018 and untouched test seasons 2019–2025. Operational predictions for newer current-season fixtures are retained but are not mislabeled as test observations.
- Home/draw/away probabilities, historical-rate baseline, Brier/log-loss/accuracy metrics and calibration outputs.
- NumPy-vectorised Poisson/Monte Carlo simulations using 10,000 runs per saved matchday snapshot.
- Streamlit workspace: Home project guide, League Executive Overview, League Explorer, Predictions & Scenarios, Players, and Research Workbench (including read-only SQL Lab).
- Automated parser, data-quality, model-leakage, SQL, dashboard, navigation and integration tests.

## Technology

- Python 3.11–3.13
- OpenLigaDB REST API (`requests`)
- PostgreSQL 16 with PostGIS image (`postgis/postgis:16-3.4`)
- SQLAlchemy, Pandas, NumPy, SciPy
- Streamlit and Plotly
- pytest
- Docker Compose

The pipeline uses a plain Python runner with retry handling and persisted ETL run logging; Prefect is not required.

## Windows setup

1. Install Python 3.11 or 3.12, Docker Desktop and Git.
2. Clone or extract the project, then create the environment:

```powershell
cd D:\Bundesliga_Match_Intelligence
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

3. Create the local environment file once and set a strong PostgreSQL password:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

Keep `POSTGRES_PASSWORD` in `.env` consistent with the password used by your existing Docker volume. `.env` is ignored by Git; `.env.example` is the committed template. Replace the OpenLigaDB User-Agent contact placeholder before making live API requests. `API_FOOTBALL_KEY` is optional and is used only by the separate player-portrait collector.

4. Start PostgreSQL:

```powershell
docker compose config
docker compose up -d db
docker compose ps
```

Wait until the `db` service is healthy before running the pipeline.

## Rebuild the project from bundled raw files (offline)

This is the recommended reproducibility path for a fresh checkout. It does not contact OpenLigaDB:

```powershell
python scripts/audit_raw_data.py
python -m src.pipeline --mode full --from-raw --simulations 10000 --seed 42
```

`--from-raw` transforms and loads the saved JSON only. It then rebuilds standings and validation facts, runs data-quality checks, fits and evaluates Elo, calculates the latest loaded season's matchday simulation curves, and refreshes analytical marts.

To perform a live extraction when new or changed API data is actually required:

```powershell
python -m src.pipeline --mode full
```

To refresh only unfinished or changed matchdays:

```powershell
python -m src.pipeline --mode incremental
```

The API client caches each response, waits at least one second between API calls, retries transient HTTP failures, imposes no artificial daily request quota, and does not call the API from Streamlit. OpenLigaDB recommends live polling no more frequently than every 30–60 seconds per league; outside live matches, requests should be considerably less frequent. `--mode full` rebuilds all loaded raw seasons; `--mode incremental` checks the active seasons and their matchday update watermarks. Historical raw files are never deleted by the pipeline.

## Validate the project

Run these steps after a successful raw rebuild:

```powershell
python scripts/validate_sql.py
python scripts/performance_benchmark.py
python scripts/validate_dashboard.py
python scripts/build_insights_report.py
python scripts/export_submission_evidence.py
pytest -q -ra
```

The PostgreSQL smoke test is normally skipped in a standalone `pytest` run. To include it, set `RUN_DB_INTEGRATION=1` after PostgreSQL is running. The one-command Windows verifier performs the complete sequence, including the integration test and dashboard rebuild:

```powershell
.\VERIFY_FINAL.ps1
```

`VERIFY_FINAL.ps1` runs the raw audit, a full offline database rebuild, all SQL checks, EXPLAIN benchmark, Streamlit AppTest checks, insights report, ETL/DQ evidence exports, the full pytest suite including the PostgreSQL smoke test, and the final acceptance gate. It exports a custom-format populated PostgreSQL dump after the evidence and test steps, rebuilds only the dashboard service at the end, and does not start the portrait collector or make API requests.

Key machine-readable reports:

- `reports/raw_data_audit.json`
- `reports/pipeline_latest.json`
- `reports/sql_validation/latest.json`
- `reports/performance_benchmark.json` and `.md`
- `reports/dashboard_validation.json`
- `reports/test_suite_latest.xml`
- `reports/final_validation_summary.json`
- `reports/submission_evidence/` (CSV exports and SVG table snapshots of `etl_run_log` and `dq_results`)

A successful final gate writes `status: PASS` to `reports/final_validation_summary.json`. Historical FAILED ETL attempts remain part of the audit history. An abandoned `RUNNING` record is changed to FAILED at pipeline/evidence-export startup; it is never silently marked successful.

## Launch the Streamlit application

Docker dashboard:

```powershell
docker compose up -d --build dashboard
docker compose ps
```

Open <http://localhost:8501>.

Or run Streamlit from the activated Windows virtual environment after PostgreSQL is healthy:

```powershell
streamlit run app.py
```

Streamlit reads from PostgreSQL only; the dashboard never calls OpenLigaDB. Repeated SQL reads use the shared cached query helpers. All workspace pages are routed through `app.py` and the four section wrappers under `sections/`.

## GitHub publication

After configuring Git identity and running `gh auth login`, publish the source repository and raw-data release asset with `PUBLISH_GITHUB.ps1`. It defaults to a private repository, excludes credentials/raw JSON/local state from commits, and uploads the raw-data ZIP as a GitHub Release asset. See `docs/github_release_runbook.md`.

## Application workspaces

| Workspace | Purpose |
|---|---|
| Home | Project introduction, environment setup, architecture, launch steps and reproducibility guide |
| Executive Overview | League-wide competition health, competitive balance, performance, match operations and data governance |
| League Explorer | Standings/time machine, club directory, team profile, historical match explorer and fixtures |
| Predictions & Scenarios | Match predictor, season outlook/Monte Carlo race and home-advantage analysis |
| Players | Player event profiles, scorer data and verified available portraits |
| Research Workbench | Model report card, data health, pipeline evidence and read-only SQL Lab |

## Project structure

```text
Bundesliga_Match_Intelligence/
├── app.py                       # controlled Streamlit workspace navigation
├── analysis_pages/               # 14 concrete analytical and guide pages
├── sections/                     # 4 grouped workspace renderers
├── app_pages/                    # shared UI, sidebar, cache, and page helpers
├── app/                           # app entrypoint/architecture notes; live pages are in analysis_pages/
├── src/
│   ├── extract/                   # OpenLigaDB client, caching, full/incremental collection
│   ├── transform/                 # nested JSON parsers and validation schemas
│   ├── load/                      # public loader facade over transactional database loaders
│   ├── database/                  # schema connection, transactional loading/upserts
│   ├── quality/                   # staged source, model and simulation checks
│   ├── analytics/                 # reconstructed standings and marts
│   ├── models/                    # Elo, evaluation, probability and simulation logic
│   └── pipeline.py                # one-command pipeline entry point
├── scripts/                       # validators, reports, image worker, final verifier
├── sql/
│   ├── 01_schema.sql
│   ├── 02_indexes.sql
│   ├── 03_analysis_queries.sql
│   └── 04_api_enrichment.sql
├── tests/                         # unit, regression and PostgreSQL integration tests
├── data/raw/                      # restored from release bundle; git-ignored; source of offline rebuild
├── data/processed/                # local collection state and request logs (generated)
├── images/players/                 # optional locally cached, licensed/credited portraits
├── reports/                       # model, SQL, dashboard and submission evidence
├── docs/                           # ERD, data dictionary, architecture, report and runbook
├── notebooks/                     # API/raw-data exploration checkpoint
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
├── .env.example
└── VERIFY_FINAL.ps1
```

## Modelling design and evaluation

- Each rating update is ordered by kickoff time. The pre-match rating is used for the prediction; the current match is applied only afterwards.
- Team ratings start at 1500; the fitted parameters use 2010–2018 only. The 2019–2025 seasons are held out from tuning.
- A goal-difference multiplier adjusts the Elo update. A fitted home-advantage bonus is applied to expected results.
- Three-way probabilities are compared with a historical home/draw/away rate baseline.
- Test evaluation includes multi-class Brier score, log loss, top-class accuracy and probability calibration.
- Season simulations use Elo-derived Poisson goal means and vectorised NumPy sampling. The standard final run stores 10,000 simulations for every matchday snapshot of the latest loaded season in each league. Historical seasons can be simulated with the simulation CLI.

Model values are estimates, not guarantees. The model's test performance must be described using the current `reports/pipeline_latest.json` and `reports/insights_report.md`; older screenshots or numbers should not be substituted for a fresh validation run.

## Data limitations and interpretation

OpenLigaDB contains volunteer-entered data. Some goal events have missing minutes or scorer identities, some event sequences do not reconcile to final scores, and some attendance observations are absent. The raw source is retained and data-quality findings are reported. Event-dependent metrics are filtered or qualified rather than completed by guessing.

The `bl2` 2010/11 official-table endpoint response is an all-zero placeholder. It is preserved in the raw layer and marked `SOURCE_UNUSABLE_ALL_ZERO`; it is not treated as a real 0-point league table or as a points deduction. Official reconciliation exceptions are documented in `table_validation` and exported evidence.

The listed OpenLigaDB endpoints provide season goal-getter data, not a complete squad/appearance/assist/position dataset. Player profiles and portraits use a separate optional API-Football enrichment process, with exact name/team matching and source credits. This is not a substitute for complete historical squad records.

## Documentation and submission deliverables

- `docs/architecture.md` — overall data and application architecture
- `docs/etl_flow.md` — ETL flow diagram and stage-by-stage explanation
- `docs/er_diagram.md` — warehouse relationships
- `docs/data_dictionary.md` — table and field definitions
- `docs/requirements_traceability.md` — assignment-to-source and evidence mapping
- `docs/final_requirement_audit.md` — status against every mandatory requirement and target-machine acceptance procedure
- `docs/SQL_Analysis_Queries.md` and `.sql` — numbered analysis queries
- `docs/exception_resolution_guide.md` — source and reconciliation exceptions
- `docs/docker_runbook.md` — local services and operations
- `docs/demo_script.md` — 10-minute presentation guide
- `reports/insights_report.md` — generated warehouse insights
- `reports/submission_evidence/` — ETL/DQ exports, validation exceptions, model metrics and visual evidence snapshots

The assignment's optional stretch ideas (Bundesliga 3/DFB-Pokal, an independently benchmarked Poisson-only model, and expected-points luck analysis) are not part of the mandatory acceptance scope.

### Restore raw data after a Git clone

Raw provider responses are intentionally excluded from Git. Download `Bundesliga_Match_Intelligence_Raw_Data.zip` from the project release, then restore it with:

```powershell
python scripts/restore_raw_data.py .\Bundesliga_Match_Intelligence_Raw_Data.zip
python scripts/audit_raw_data.py
```

The restore helper validates archive paths and writes only below `data/raw/`. The complete project ZIP already contains the restored files.


### Populated database handoff

`VERIFY_FINAL.ps1` exports the rebuilt PostgreSQL database as `database/capstone_submission.dump` after the raw-only pipeline succeeds. This target-machine dump is the portable populated-database deliverable; it is generated locally and is intentionally excluded from Git. See `database/README.md` for restoration instructions.

## Optional cloud deployment

The isolated `cloud-deploy` branch supports Streamlit Community Cloud, Neon PostgreSQL, private Neon Object Storage for player portraits, and a scheduled GitHub Actions image sync. See [`docs/cloud_deployment.md`](docs/cloud_deployment.md). The local Windows Docker setup remains the default and is maintained separately on `main`.
