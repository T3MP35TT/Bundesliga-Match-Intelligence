# Architecture

```mermaid
flowchart TD
    A[OpenLigaDB API] --> B[Central API client]
    B --> C[Raw JSON + API cache]
    C --> D[Transform and validate]
    B --> R[Optional team, scorer, result-type and group endpoints]
    R --> S[Raw reference JSON]
    S --> E
    C --> T[Additive metadata backfill]
    T --> E
    D --> E[PostgreSQL dimensions and facts]
    E --> F[Official table reconciliation]
    E --> G[Data quality rules]
    G -->|all ERROR checks pass| H[Elo rating and predictions]
    H --> I[Calibration and Brier evaluation]
    H --> J[Vectorized Poisson season simulation]
    G --> K[Transactional analytics mart refresh]
    E --> N[18 SQL analyses]
    I --> L[Streamlit dashboard]
    J --> L
    K --> L
    N --> L
    G --> M[Data Health page]
```

For a step-by-step ETL diagram and stage-by-stage explanation, see [`docs/etl_flow.md`](etl_flow.md). The warehouse relationships are documented in [`docs/er_diagram.md`](er_diagram.md).

The API client is the only module with network access. The raw layer is the rebuild boundary: database transformations can be rerun from local JSON without external requests. The optional team/goal-getter/result-type/group collection can also be run independently without re-downloading match facts. The additive API metadata migration backfills source group/timezone/league fields, team identity metadata, every match-result stage and goal comments from cached raw JSON. PostgreSQL is the system of record for dimensions, facts, season-scoped team and goal-getter references, result-type and group references, validation, model predictions, model metrics, simulation snapshots, the `mart_season_summary` and `mart_team_season` aggregates, ETL logs and quality outcomes. The public `fact_team_match` SQL view exposes two team rows per completed match and reads from `fact_team_match_base`, an indexed materialized backing relation refreshed once after source loading and before quality/model/mart work. The runner logs the transactional mart refresh as its own pipeline step after quality checks pass. Streamlit is a read-only consumer of database tables and views; it does not call the API.

## Modelling boundary

Training data is 2010–2018 and test data is 2019–2025. Elo updates happen only after a match's pre-match prediction is generated. Promotion to the first division initializes a new first-division rating at the first-division average, while the separate second-division rating is retained for promotion analysis. Poisson goal means for a historical season simulation use only the matches included by the selected as-of matchday.

## Deployment boundary

The root `docker-compose.yml` starts PostgreSQL/PostGIS and the Streamlit dashboard. `Dockerfile` builds the dashboard image. The Streamlit container reaches PostgreSQL through the Compose service hostname `db`; a local Windows Python run reaches the same service through `127.0.0.1`. The named `pgdata` volume persists the database.
