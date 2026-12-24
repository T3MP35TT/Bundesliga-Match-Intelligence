# Data pipeline and ETL

## 1. Purpose and scope

The pipeline moves source data from OpenLigaDB into a PostgreSQL analytical warehouse, validates the loaded records, derives standings and analytical outputs, and prepares the results for Streamlit. Its historical scope is `bl1` and `bl2`, seasons with start years 2010–2025 (2010/11 through 2025/26): 32 league-season combinations.

The raw JSON layer is the rebuild boundary. Once source responses are saved, parsing, loading and downstream analytics can be repeated without making new API requests.

## 2. End-to-end flow

```mermaid
flowchart TD
  A[OpenLigaDB REST API] --> B[API client<br/>cache, request spacing, retries]
  B --> C[Raw JSON and request audit]
  C --> D[Parse league-season payloads]
  D --> E[Validate parsed structures]
  E --> F[Upsert dimensions and facts]
  F --> G[Refresh team-match analytical relation]
  G --> H[Core data-quality checks]
  H --> I{Any ERROR checks fail?}
  I -->|Yes| X[Stop model and mart stages]
  I -->|No| J[Chronological Elo and match predictions]
  J --> K[Model evaluation and calibration]
  K --> L[10,000-run matchday simulations]
  L --> M[Model and simulation checks]
  M --> N[Refresh analytical marts]
  N --> O[Read-only SQL analysis and Streamlit]
  P[Official-table JSON] --> Q[Parse provider standings]
  Q --> F
  R[Optional team / scorer / group references] --> S[Reference tables]
  S --> F
  T[etl_run_log] -.-> F
  U[dq_results] -.-> H
  U -.-> M
```

## 3. Pipeline stages

| Stage | Main code area | Responsibility | Principal output |
|---|---|---|---|
| Extract | `src/extract/` | OpenLigaDB requests, pacing, retry/backoff, cache-first retrieval | Raw season and reference JSON |
| Preserve | `data/raw/`, `data/processed/` | Keep original responses, request cache and audit state | Rebuildable source layer and request logs |
| Transform | `src/transform/` | Flatten nested match, result-stage, goal, team, venue and reference payloads | Typed Python records |
| Load | `src/database/` | Conflict-aware, transactional upserts of dimensions, facts and references | PostgreSQL warehouse tables |
| Validate | `src/quality/` | Check source fields, event consistency, table reconciliation and modelling outputs | `dq_results` |
| Standings | `src/analytics/` | Reconstruct tables from recorded match outcomes and compare usable source snapshots | `table_validation`, team-season outputs |
| Model | `src/models/` | Chronological Elo ratings and pre-match home/draw/away probabilities | `elo_rating`, `model_prediction` |
| Evaluate | `src/models/` | Calculate baseline comparisons, Brier score, log loss, accuracy and calibration | `model_evaluation`, `model_calibration` |
| Simulate | `src/models/` | Seeded, vectorised Poisson / Monte Carlo season scenarios | `sim_results` |
| Publish | `src/analytics/` | Refresh dashboard-ready summaries after required checks pass | `mart_season_summary`, `mart_team_season` |
| Consume | `app.py`, `analysis_pages/`, `sections/`, `app_pages/` | Read database-backed data for dashboard pages | Streamlit views and analyses |

Each pipeline step is recorded in `etl_run_log`; individual quality outcomes are recorded in `dq_results`. A failed ERROR-severity gate stops downstream model/mart work. WARN findings remain visible and must be interpreted rather than silently discarded.

## 4. Operating modes

```powershell
# Full extraction and pipeline run
python -m src.pipeline --mode full

# Offline rebuild from saved raw JSON (no API calls)
python -m src.pipeline --mode full --from-raw --simulations 10000 --seed 42

# Incremental refresh for changed/active source data
python -m src.pipeline --mode incremental

# Recalculate model outputs from facts already in PostgreSQL
python -m src.pipeline --models-only --simulations 10000 --seed 42
```

`--from-raw` is the preferred reproducibility path. The `cloud-deploy` branch includes 32 match-response JSON files, 32 official-table snapshots and `collection_manifest.json` under `data/raw/`; after cloning, audit these files and run the offline build directly. No separate raw-data archive or restore step is required. Incremental mode uses update watermarks for active/changed data; it is not a dashboard-start command.

## 5. Idempotency and persistence

- Dimension and fact loading uses conflict-aware operations so repeat runs do not create duplicate logical records.
- A match's goal events are replaced as a set within the load transaction.
- Separately audited API-Football recovery rows are preserved by the loader through their recovery-audit linkage.
- API enrichment migrations are additive: the metadata backfill reads existing cached JSON and populates source identifiers, matchday groups, result stages and event comments without replacing full-time scores, goal counts, table validation, Elo or simulation outputs.
- `fact_team_match_base` is the indexed materialized backing relation for team-perspective analysis. The public `fact_team_match` view reads from it.

## 6. Operations and outputs

Key database tables:

- `etl_run_log`: run ID, pipeline step, start/end time, status, row counts and error details.
- `dq_results`: check name, target table, severity, pass/fail, failed-row count and details.
- `table_validation`: reconstructed versus provider table comparisons and source usability flags.

Generated acceptance/report outputs are written below `reports/`, including pipeline status, raw-data audit, SQL validation, dashboard validation, performance benchmark, insights report and submission evidence. See [Testing and validation](testing_and_validation.md).

## 7. Boundaries

- Streamlit is a read-only consumer of the warehouse; it does not call OpenLigaDB during page rendering.
- `APP_MODE=cloud` blocks the ETL pipeline. Cloud Streamlit reads Neon; it does not rebuild the database.
- A local-to-cloud database move is a deliberate export/restore process, not streaming replication.
- Missing source values remain NULL or are marked as unavailable unless a deterministic reconstruction is supported and audited.
