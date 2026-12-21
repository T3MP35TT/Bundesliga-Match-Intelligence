# ETL Flow Diagram

This page describes the actual ETL sequence implemented by `src/pipeline.py`.

## End-to-end flow

```mermaid
flowchart TD
    A[OpenLigaDB REST API] --> B[OpenLigaDBClient\ncache, request spacing, retries]
    B --> C[Raw JSON files\ndata/raw]
    B --> C2[API request log and cache\ndata/processed and data/raw/_api_cache]
    C --> D[Parse each league-season\nsrc/transform/parser.py]
    D --> E[Validate parsed structures\nsrc/transform/schemas.py]
    E --> F[Load into PostgreSQL\nsrc/database/loader.py]
    F --> G[Refresh fact_team_match_base]
    G --> H[Core data-quality checks]
    H --> I{Any ERROR checks fail?}
    I -->|Yes| X[Stop model and mart stages]
    I -->|No| J[Fit chronological Elo and create predictions]
    J --> K[Evaluate train/test performance\nand calibration]
    K --> L[10,000-run matchday simulations\nlatest loaded season per league]
    L --> M[Post-model and simulation checks]
    M --> N[Refresh analytical marts]
    N --> O[Read-only SQL analyses and Streamlit dashboard]

    P[Official-table JSON] --> Q[Parse official standings]
    Q --> F
    R[Optional reference JSON\nteams and goal-getters] --> S[Load reference tables]
    S --> F

    T[etl_run_log] -. records pipeline steps .-> F
    U[dq_results] -. records rule outcomes .-> H
    U -. records rule outcomes .-> M
```

## What happens at each stage

| Stage | Project code | What it does | Main output |
|---|---|---|---|
| Extract | `src/extract/client.py`, `src/extract/historical.py` | Calls OpenLigaDB, applies cache-first requests, spacing and retries; saves source responses immediately. | Raw match JSON and official-table JSON in `data/raw/` |
| Transform | `src/transform/parser.py` | Converts provider JSON into match, goal, team, venue, result-stage and reference records. | Parsed Python records |
| Validate | `src/transform/schemas.py`, `src/quality/checks.py` | Checks parsed record structure, then checks loaded source facts for quality issues. | Validation outcomes and DQ results |
| Load | `src/database/loader.py` | Upserts dimensions and facts in PostgreSQL. Replaces goal events for a loaded match within the same transaction. | PostgreSQL warehouse tables |
| Model | `src/models/` | Calculates chronological Elo ratings and match predictions; evaluates train/test performance and calibration. | `elo_rating`, `model_prediction`, `model_evaluation`, `model_calibration` |
| Simulate | `src/models/simulation.py` | Runs 10,000 simulations for each saved matchday snapshot in the latest loaded season of each league. | `sim_results` |
| Mart refresh | `src/analytics/marts.py` | Refreshes dashboard-ready season and team-season summaries after quality checks. | `mart_season_summary`, `mart_team_season` |
| Consume | `analysis_pages/`, `sections/`, `app_pages/` | Reads PostgreSQL data for SQL analysis and Streamlit pages. The dashboard does not call OpenLigaDB. | Dashboard views and analysis outputs |

## Rebuild and operating modes

**Offline rebuild:**

```powershell
python -m src.pipeline --mode full --from-raw --simulations 10000 --seed 42
```

`--from-raw` skips network extraction and rebuilds from the saved JSON files.

**Full API extraction:**

```powershell
python -m src.pipeline --mode full
```

**Incremental refresh:**

```powershell
python -m src.pipeline --mode incremental
```

The incremental mode checks update watermarks for active seasons and refreshes changed matchdays.

## Important data-handling rules

- Raw provider responses are retained as the rebuild boundary; transformations do not overwrite them.
- Missing source values remain missing. The pipeline does not invent goal minutes, scorers, attendance or goal events.
- A 0–0 match with no goal events is valid. A positive final score with no event rows is reported as incomplete goal-event coverage; the match result is still retained.
- Source data-quality checks run before the model stage. Failed ERROR-level checks stop model and mart processing.
- ETL steps are written to `etl_run_log`; individual quality outcomes are written to `dq_results`.
- The API-Football player-photo/profile collector is optional enrichment and is separate from the core match-results ETL.

## Main implementation files

- `src/pipeline.py` — orchestration and stage order.
- `src/extract/client.py` — HTTP client, cache, pacing and retries.
- `src/extract/historical.py` — historical and incremental collection.
- `src/transform/parser.py` — provider JSON transformation.
- `src/transform/schemas.py` — parsed-record validation.
- `src/database/loader.py` — transactional warehouse loading.
- `src/quality/checks.py` — source, model and simulation quality rules.
- `src/models/` — Elo, predictions, evaluation and simulations.
- `src/analytics/marts.py` — analytical mart refresh.
