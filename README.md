# Bundesliga Match Intelligence

**An end-to-end football analytics platform for Germany's 1. Bundesliga and 2. Bundesliga**

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Streamlit](https://img.shields.io/badge/App-Streamlit-FF4B4B?logo=streamlit&logoColor=white)](https://streamlit.io/)
[![Docker](https://img.shields.io/badge/Runtime-Docker%20Compose-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![Database](https://img.shields.io/badge/Cloud%20Database-Neon-00E699)](https://neon.tech/)

An end-to-end data engineering and sports analytics project that transforms historical Bundesliga match data into a queryable PostgreSQL warehouse, reconstructs league tables, evaluates a chronological Elo model, estimates home/draw/away outcomes, simulates season scenarios, and presents the results in an interactive Streamlit application.

The project is deliberately **dual-mode**: it can run locally with PostgreSQL in Docker, or as a hosted Streamlit application connected to Neon PostgreSQL. The same analytical application is served in both environments; the selected runtime mode determines which database it uses.

---

## 1. Project at a glance

| Area | Implementation |
|---|---|
| Competition scope | 1. Bundesliga (`bl1`) and 2. Bundesliga (`bl2`) |
| Historical period | 2010/11–2025/26 |
| Historical coverage | 16 seasons × 2 leagues = 32 league-season combinations (9,792 fixtures at 306 per season) |
| Primary source | [OpenLigaDB REST API](https://api.openligadb.de/) |
| Data platform | PostgreSQL 16; Docker locally and Neon in the hosted environment |
| Data processing | Python extraction, transformation, loading, validation and analytical jobs |
| Modelling | Chronological Elo ratings and three-way match probabilities |
| Scenario analysis | Vectorised Poisson / Monte Carlo season simulations |
| User interface | Streamlit and Plotly |
| Engineering checks | pytest, SQL validation, dashboard checks and ETL/data-quality logs |

A separate 2026/27 first-division data extension may be present in the working dataset. It is an extension and is not counted in the 32-combination historical scope above.

## 2. What the project is designed to answer

The purpose is to turn historical match records into useful, explainable football analysis. The application is organised around questions such as:

- How do team performance and league standings evolve across seasons and matchdays?
- How do home, draw and away outcomes compare across the two divisions?
- How strong is a team's estimated strength when ratings are updated in chronological match order?
- How well do model probabilities perform against a simple historical-rate baseline?
- How might the remaining fixtures change a season's final table under repeated simulations?
- Where are the source data complete, incomplete or inconsistent, and how should those limitations affect interpretation?

The project also includes 18 numbered SQL analysis exercises, from warehouse queries to performance analysis. The project separates **observed facts**, **derived analytical measures** and **modelled estimates**. A simulation is a scenario distribution, not a claim about a future result; an Elo probability is an estimate, not a guarantee.

## 3. Dual deployment: Local Docker and Cloud Neon

The application supports two runtime profiles. They share the same analytical purpose and Streamlit interface, but use different database infrastructure and operational boundaries.

| | Local mode | Cloud mode |
|---|---|---|
| Runtime | Windows + Docker Compose | Streamlit Community Cloud |
| `APP_MODE` | `local` (default) | `cloud` |
| PostgreSQL | PostgreSQL 16 container on the local machine | Neon PostgreSQL |
| Dashboard connection | Local project database, normally `capstone` | Pooled Neon connection using `dashboard_reader` |
| Dashboard | Docker dashboard container or local Streamlit process | Hosted Streamlit application |
| ETL and model pipeline | Runs locally against the local database | Deliberately disabled in the hosted dashboard runtime |
| Secrets | Local `.env` file, excluded from Git | Streamlit secrets and GitHub Actions repository secrets |

### Local mode

In local mode, Docker Compose provides the PostgreSQL database and can also run the Streamlit dashboard. The Python pipeline runs in the local virtual environment and reads/writes the local project database. The PostgreSQL data is persisted in a Docker named volume, so stopping the containers does not normally remove the database.

### Cloud mode

In cloud mode, Streamlit Community Cloud hosts the interface and Neon PostgreSQL stores the application data. The dashboard connects through a **pooled, read-only `dashboard_reader` role**. The hosted application is not given database-owner credentials, and the ETL pipeline refuses to run when `APP_MODE=cloud`.

The cloud deployment also uses a private Neon Object Storage bucket for player portraits. A separate GitHub Actions worker can update portrait assets and related metadata using its own restricted credentials. The Streamlit dashboard receives read-only storage credentials; it does not receive the worker's storage-write credentials.

**Important:** Local Docker PostgreSQL and Neon are separate database instances. They are not continuously replicated. The initial cloud database was populated from a controlled PostgreSQL database snapshot/restore. Subsequent data changes must use an intentional, validated update or deployment process.

## 4. Architecture

The diagram shows the local data-processing path and the hosted application path as separate environments. The dotted arrow represents a controlled database handoff, not live replication.

```mermaid
flowchart LR
  subgraph LOCAL[Local development and analytics]
    API[OpenLigaDB REST API]
    RAW[Raw JSON snapshots and request cache]
    ETL[Python ETL pipeline<br/>Extract · Transform · Load · Validate]
    LDB[(Docker PostgreSQL 16<br/>Local capstone database)]
    MODEL[Elo ratings and<br/>three-way probabilities]
    SIM[Poisson / Monte Carlo<br/>season simulations]
    MARTS[(Analytical views and marts)]
    LAPP[Streamlit dashboard<br/>Docker or local process]

    API --> ETL
    ETL --> RAW
    RAW --> ETL
    ETL --> LDB
    LDB --> MODEL
    MODEL --> SIM
    MODEL --> MARTS
    SIM --> MARTS
    LDB --> MARTS
    MARTS --> LAPP
  end

  subgraph CLOUD[Hosted application]
    GH[GitHub repository<br/>cloud-deploy branch]
    SC[Streamlit Community Cloud<br/>APP_MODE=cloud]
    NDB[(Neon PostgreSQL<br/>capstone database)]
    OBJ[(Neon Object Storage<br/>private player-portraits bucket)]
    ACTION[GitHub Actions<br/>scheduled portrait worker]
    FOOTBALL[API-Football<br/>optional player-image source]

    GH --> SC
    SC -->|Pooled read-only connection| NDB
    SC -->|Read-only image access| OBJ
    ACTION -->|Direct restricted database credential| NDB
    ACTION -->|Storage read/write credential| OBJ
    ACTION --> FOOTBALL
  end

  LDB -.->|Controlled dump and restore| NDB
```

### Cloud security boundaries

- `DATABASE_URL` in Streamlit secrets is the pooled Neon connection for `dashboard_reader`.
- `NEON_DATABASE_URL` in GitHub Actions is the direct, non-pooled connection for the controlled worker role.
- The Streamlit app uses a Neon Object Storage credential with `storage:read` only.
- The GitHub Actions worker uses a separate storage credential with `storage:read` and `storage:write` so it can resume and update its work.
- Credentials, passwords and API keys belong in local environment files or the relevant secret manager, never in source code or committed files.

See [`docs/architecture_and_deployment.md`](docs/architecture_and_deployment.md) for the cloud configuration and secret names.

## 5. Data source and coverage

The primary historical source is [OpenLigaDB](https://api.openligadb.de/). The extractor collects match data and official-table responses for both leagues and stores the raw responses before transformation.

- `bl1` represents the 1. Bundesliga.
- `bl2` represents the 2. Bundesliga.
- The season parameter is the season's starting year. For example, `2024` represents 2024/25.
- The required historical range is start years 2010 through 2025, giving 32 league-season combinations.
- Raw provider responses are retained so that transformations and database loads can be repeated without repeatedly calling the API.

The API client uses request spacing, caching, retry/backoff and request logging. The Streamlit dashboard reads from the database; it does not call OpenLigaDB directly. **The historical raw JSON inputs are included in this repository under `data/raw/` on the `cloud-deploy` branch.** The folder contains 32 match-response files (two leagues × 16 seasons), 32 official-table snapshots and `collection_manifest.json`. A normal clone of this branch therefore includes the raw inputs needed for an offline rebuild; no separate raw-data ZIP is required.

Player profile enrichment and portraits are separate from the historical match-data pipeline. API-Football / API-Sports is used for optional player-profile and current-squad enrichment and for the automated portrait collector. Wikimedia Commons is queried through its public MediaWiki API to find candidate portraits and retrieve image metadata, author and licence information. Wikimedia candidates are reviewed before being curated; search results are not automatically approved or downloaded as project portraits. API-Football images remain subject to the provider's terms and the project's display/redistribution controls. Neither provider is the source of the historical match dataset, and this enrichment must not be interpreted as a complete historical player-appearance database. See [Player data and attribution](docs/player_data_and_attribution.md) for identity-matching rules, image handling, storage and credits.

## 6. Data pipeline

The pipeline is designed as a reproducible sequence with explicit logging and validation.

1. **Extract** — request match, official-table and selected reference data from OpenLigaDB.
2. **Preserve raw data** — store source JSON responses and request metadata before parsing.
3. **Transform** — flatten nested provider responses into structured match, goal, team, venue and reference records.
4. **Load** — load dimensions and facts into PostgreSQL with conflict-aware, idempotent operations.
5. **Validate** — run source, reconciliation and analytical checks; record results in `dq_results` and pipeline activity in `etl_run_log`.
6. **Reconstruct standings** — calculate league tables from match outcomes and compare them with provider official-table data where usable.
7. **Model** — calculate chronological Elo ratings and pre-match probabilities.
8. **Simulate** — generate season scenarios using vectorised Poisson / Monte Carlo sampling.
9. **Publish analytical outputs** — refresh the views and marts consumed by Streamlit.

### Useful pipeline commands

Run from the project root after activating the Python virtual environment and starting the local database.

```powershell
# Audit restored raw input files (offline)
python scripts/audit_raw_data.py

# Rebuild the local database from saved raw JSON; no API calls
python -m src.pipeline --mode full --from-raw --simulations 10000 --seed 42

# Full API-backed extraction and pipeline run, when source refresh is required
python -m src.pipeline --mode full

# Incremental API-backed refresh
python -m src.pipeline --mode incremental

# Recalculate models using facts already in PostgreSQL
python -m src.pipeline --models-only --simulations 10000 --seed 42
```

`--from-raw` is the reproducible, no-network path. The `cloud-deploy` branch includes the required historical inputs in `data/raw/`, so after cloning, audit them directly and run the offline pipeline; there is no separate raw-data archive to download or restore:

```powershell
python scripts/audit_raw_data.py
python -m src.pipeline --mode full --from-raw --simulations 10000 --seed 42
```

The raw folder contains the 32 league-season match responses, 32 corresponding official-table snapshots and a collection manifest. If these files are absent after cloning, confirm that you cloned `cloud-deploy` and that the checkout is complete before using an API-backed extraction mode. Use API-backed modes only when new or changed provider data is required. The pipeline does not invent missing provider fields.

## 7. Analytical warehouse

The PostgreSQL warehouse separates descriptive entities from measurable events and model outputs.

| Layer | Main objects | Meaning |
|---|---|---|
| Dimensions | `dim_league`, `dim_team`, `dim_venue` | Descriptive entities used to organise and filter facts |
| Match facts | `fact_match` | Fixture-level information, teams, scores, dates and match state |
| Goal facts | `fact_goal` | Goal-event records and available event attributes |
| Team-match analysis | `fact_team_match` | Two team-perspective rows per fixture for form and team-level analysis |
| Validation | `table_validation`, `dq_results` | Reconstructed-table comparisons and data-quality results |
| Model outputs | `elo_rating`, `model_prediction`, `model_evaluation`, `model_calibration` | Ratings, probabilities and model evaluation artefacts |
| Simulation outputs | `sim_results` | Saved matchday / season simulation results |
| Operations | `etl_run_log` | Run-level pipeline status, timing and row counts |

The `fact_team_match` analytical relation provides one row per team per fixture. It supports team-perspective SQL analysis such as form, home/away splits and window-function exercises.

Schema, indexes and analytical queries are maintained under [`sql/`](sql/). The entity relationships are documented in [`docs/data_model_and_sql.md`](docs/data_model_and_sql.md), and field definitions are in [`docs/data_dictionary.md`](docs/data_dictionary.md).

## 8. Modelling and simulation

### Elo rating model

- Team ratings are updated in chronological kickoff order.
- The pre-match rating is used to produce the prediction; the current match result is applied only after that prediction is formed.
- The model is trained on seasons 2010/11–2018/19 (start years 2010–2018).
- Seasons 2019/20–2025/26 (start years 2019–2025) are held out for evaluation.
- The model produces home, draw and away probabilities and is compared with a historical-rate baseline.
- Evaluation includes multi-class Brier score, log loss, top-class accuracy and probability-calibration outputs.

This chronological separation is intended to prevent future match outcomes from leaking into pre-match ratings or model evaluation.

### Season simulations

The simulation layer uses Elo-derived expected scoring rates and vectorised NumPy Poisson / Monte Carlo sampling. The standard saved matchday snapshots use 10,000 simulation runs. The outputs describe a distribution of possible season outcomes under the model assumptions; they are not deterministic forecasts.

## 9. Streamlit application

The Streamlit application is the presentation and exploration layer. It queries PostgreSQL-backed analytical outputs rather than repeatedly downloading match data from the source API.

| Workspace | What it is for |
|---|---|
| **Home** | Project guide, architecture, setup and reproducibility information |
| **Executive Overview** | League-level competition health, performance, operations and data governance |
| **League Explorer** | Historical standings, season navigation, clubs, teams, matches and fixtures |
| **Predictions & Scenarios** | Match probabilities, season outlooks, simulation results and home-advantage analysis |
| **Players** | Player event profiles, scorer data and available, credited portraits |
| **Research Workbench** | Model report card, data health, pipeline evidence and read-only SQL Lab |

### Run the dashboard locally

With Docker Compose:

```powershell
docker compose up -d --build dashboard
docker compose ps
```

Open [http://localhost:8501](http://localhost:8501).

Alternatively, run Streamlit directly in the activated local virtual environment after PostgreSQL is healthy:

```powershell
streamlit run app.py
```

## 10. Local setup (Windows)

### Prerequisites

- Windows 10/11
- Python 3.11 or later
- Docker Desktop with Docker Compose
- Git

### Install and configure

```powershell
git clone --branch cloud-deploy https://github.com/T3MP35TT/Bundesliga-Match-Intelligence.git
Set-Location .\Bundesliga-Match-Intelligence

py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt

if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

Set a strong local PostgreSQL password in `.env`. Keep `POSTGRES_PASSWORD` consistent with the password used by the existing Docker volume. The default runtime profile is `APP_MODE=local`; keep it local for Docker development. Keep `.env` private; only `.env.example` belongs in Git.

Start the local database and dashboard:

```powershell
docker compose config
docker compose up -d --build dashboard
docker compose ps
```

Wait until the database reports healthy. Then run the raw-data audit and pipeline commands in [Section 6](#6-data-pipeline).

**Data safety:** `docker compose down -v` removes the named PostgreSQL data volume. Do not use `-v` unless you intentionally want to delete the local database.

### Restore a populated database snapshot

A custom-format PostgreSQL database snapshot is included under `database/` for the submission handoff. Restoration replaces matching objects in the configured project database. Review [`database/README.md`](database/README.md) and use the project's restore helper; restore only into the dedicated project database or take a backup first.

## 11. Cloud deployment (Streamlit Community Cloud + Neon)

The hosted deployment uses the `cloud-deploy` branch and `app.py` as the Streamlit entry point.

1. Connect the GitHub repository to [Streamlit Community Cloud](https://share.streamlit.io/).
2. Select branch `cloud-deploy` and entry point `app.py`.
3. In the app's **Settings → Secrets**, set `APP_MODE` to `cloud` and provide the pooled Neon connection as `DATABASE_URL`.
4. Use the `dashboard_reader` database role for the hosted dashboard. Do not put the database-owner connection in Streamlit secrets.
5. Add the separate Neon Object Storage read-only settings if player portraits are enabled.
6. Configure the GitHub Actions repository secrets for the separate scheduled portrait worker.

The exact secret names, connection roles, storage settings and deployment safeguards are documented in [`docs/architecture_and_deployment.md`](docs/architecture_and_deployment.md). Never paste real credentials into the README, GitHub source files or issue discussions.

The cloud database is Neon PostgreSQL. Neon Object Storage is used for private portrait files; it is separate from the relational database. The cloud dashboard is a read-oriented application, while controlled data and enrichment operations use separate credentials and automation. The scheduled portrait worker is configured for 02:15 UTC (07:45 India time) and can also be started manually from the GitHub Actions tab; scheduled workflow execution depends on the repository default branch being configured appropriately.

## 12. GitHub and version control

The public source repository is:

**[T3MP35TT / Bundesliga-Match-Intelligence](https://github.com/T3MP35TT/Bundesliga-Match-Intelligence)**

The current hosted deployment branch is [`cloud-deploy`](https://github.com/T3MP35TT/Bundesliga-Match-Intelligence/tree/cloud-deploy). GitHub provides source control, documentation history, issue/change traceability and the repository location used by the hosted Streamlit deployment. GitHub Actions also runs the configured scheduled player-portrait worker.

Typical update workflow:

```powershell
git pull origin cloud-deploy
# Make and test the intended changes
git status --short
git add <files-to-include>
git commit -m "Describe the change"
git push origin cloud-deploy
```

Before committing, inspect staged files. Do not commit `.env`, passwords, Streamlit secrets, Neon URLs, API keys, local virtual environments, caches or transient machine state. Keep environment-specific credentials in local `.env`, Streamlit secrets or GitHub Actions secrets as appropriate.

## 13. Data quality, limitations and responsible interpretation

OpenLigaDB is a volunteer-maintained source. Historical records are useful for longitudinal analysis, but the API does not provide a uniformly complete event dataset for every match and season. Known source limitations include:

- Missing goal minutes and scorer identities in some goal events.
- Goal-event sequences that do not reconcile with a match's final score.
- Missing or inconsistent source fields, including attendance and score components.
- An unusable all-zero official-table response for 2. Bundesliga 2010/11; this is preserved and documented as a source exception rather than interpreted as a real league table.

These are source-data limitations, not values that can be reliably reconstructed from the available API response. The project records quality findings and reconciliation exceptions instead of silently fabricating values. Analyses that depend on unreliable goal events must be filtered, qualified or interpreted with caution.

The operational evidence is recorded in `etl_run_log` and `dq_results`. A check's severity describes the impact category if a rule fails; it is not, by itself, proof that a row failed. Review the `passed`, `failed_rows` and `details` fields together.

## 14. Testing and validation

Run the automated test suite from the project root:

```powershell
python -m pytest -v
```

The repository also includes focused SQL, dashboard, raw-data and performance validation scripts. The PostgreSQL integration test requires the local database to be running and may require the integration environment flag described in the test documentation.

Useful validation outputs include:

- `reports/raw_data_audit.json`
- `reports/pipeline_latest.json`
- `reports/sql_validation/latest.json`
- `reports/performance_benchmark.json` and `reports/performance_benchmark.md`
- `reports/dashboard_validation.json`
- `reports/final_validation_summary.json`
- `reports/submission_evidence/`
- `docs/evidence/etl_run_log.png`
- `docs/evidence/dq_results.png`

Do not treat the presence of a successful pipeline status as proof that every source event is complete. Pipeline execution status and source-data completeness are separate checks.

## 15. Repository structure

The tree below highlights the main project areas. Generated files and optional local assets may vary by environment.

```text
Bundesliga-Match-Intelligence/
│
├── app.py                         # Streamlit application entry point and navigation
├── analysis_pages/                # Analytical pages and project guides
├── sections/                      # Grouped workspace/page renderers
├── app_pages/                     # Shared UI, sidebar, cache and page helpers
├── app/                            # App entrypoint/architecture support files
│
├── src/                            # Core data and analytics package
│   ├── extract/                    # OpenLigaDB client, caching and collection
│   ├── transform/                  # JSON parsing, normalisation and validation
│   ├── load/                       # Loader interfaces and orchestration
│   ├── database/                   # Schema access and transactional data loading
│   ├── quality/                    # Source, warehouse, model and simulation checks
│   ├── analytics/                  # Standings reconstruction and analytical marts
│   ├── models/                     # Elo, evaluation, probabilities and simulations
│   └── pipeline.py                 # End-to-end pipeline entry point
│
├── sql/                            # Schema, indexes, analysis and enrichment SQL
├── scripts/                        # Audits, validators, reports, restore/export tools
├── tests/                          # Unit, regression, dashboard and DB integration tests
│
├── data/
│   ├── raw/                         # Preserved provider JSON; local/release-managed data
│   └── processed/                   # Request logs and collection state
├── database/                       # Database handoff snapshot and restore notes
├── images/players/                 # Optional player image assets and metadata
├── reports/                        # Pipeline, model, SQL and validation outputs
├── notebooks/                      # Data/API exploration notebooks
│
├── docs/                           # Architecture, ERD, runbooks and requirements evidence
│   └── evidence/                   # ETL and data-quality screenshots
├── .github/workflows/              # GitHub Actions automation
│
├── docker-compose.yml              # Local PostgreSQL and dashboard services
├── Dockerfile                      # Dashboard container definition
├── requirements.txt                # Python dependencies
├── .env.example                    # Safe local configuration template
└── README.md                       # Project overview and operating guide
```

### How to navigate the documentation

| Document | Purpose |
|---|---|
| [`docs/architecture_and_deployment.md`](docs/architecture_and_deployment.md) | System architecture and component responsibilities |
| [`docs/data_pipeline.md`](docs/data_pipeline.md) | ETL process and data movement |
| [`docs/data_model_and_sql.md`](docs/data_model_and_sql.md) | Relational warehouse relationships |
| [`docs/data_dictionary.md`](docs/data_dictionary.md) | Table and column definitions |
| [`docs/data_pipeline.md`](docs/data_pipeline.md) | Pipeline modes, source data and warehouse model |
| [`docs/requirements_traceability.md`](docs/requirements_traceability.md) | Mapping of project requirements to implementation evidence |
| [`docs/testing_and_validation.md`](docs/testing_and_validation.md) | Test strategy and validation notes |
| [`docs/data_quality_and_limitations.md`](docs/data_quality_and_limitations.md) | Source-data and reconciliation exceptions |
| [`docs/architecture_and_deployment.md`](docs/architecture_and_deployment.md) | Streamlit Community Cloud, Neon and GitHub Actions configuration |
| [`docs/data_model_and_sql.md`](docs/data_model_and_sql.md) | Numbered analytical SQL exercises |
| [`database/README.md`](database/README.md) | Populated database snapshot and restoration notes |

## 16. Evidence and reproducibility

The repository includes ETL execution and data-quality evidence screenshots under `docs/evidence/`, plus a PostgreSQL custom-format database handoff under `database/`. These support review of the executed system and provide a starting point for database restoration.

For a reproducible rebuild, use the raw-data audit, restore the raw-data bundle if it is not already present, rebuild from raw files, run the validation scripts and execute the test suite. Keep the raw API source, database snapshot and application code conceptually separate: each serves a different reproducibility purpose.

## 17. Further information

- **Source API:** [OpenLigaDB](https://api.openligadb.de/)
- **Streamlit documentation:** [docs.streamlit.io](https://docs.streamlit.io/)
- **Neon:** [neon.tech](https://neon.tech/)
- **Repository:** [GitHub – Bundesliga Match Intelligence](https://github.com/T3MP35TT/Bundesliga-Match-Intelligence)

---

*Bundesliga Match Intelligence — from raw match records to reproducible, explainable football analytics.*
