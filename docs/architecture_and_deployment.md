# Architecture and deployment

## 1. System overview

Bundesliga Match Intelligence has a shared analytical application with two deployment profiles:

- **Local:** Windows development environment, Docker Compose, PostgreSQL 16 and a Streamlit dashboard. The local Python environment can run the ETL, model and validation jobs against the local database.
- **Cloud:** Streamlit Community Cloud, Neon PostgreSQL and Neon Object Storage. The hosted Streamlit application is read-oriented. Data ingestion and image enrichment are handled outside the dashboard runtime.

The two environments have separate databases, credentials and operating responsibilities. A controlled database dump/restore is used for handoff. There is no continuous replication between Docker PostgreSQL and Neon.

## 2. Deployment architecture

```mermaid
flowchart TB
  subgraph LOCAL[Local Windows environment]
    LUSER[Developer / analyst]
    DOCKER[Docker Compose]
    LDB[(PostgreSQL 16<br/>capstone / pgdata volume)]
    LAPP[Streamlit dashboard<br/>APP_MODE=local]
    PY[Local Python virtual environment]
    API[OpenLigaDB API]
    RAW[Raw JSON and request cache]
    LUSER --> DOCKER
    DOCKER --> LDB
    DOCKER --> LAPP
    PY -->|ETL / Elo / simulation / validation| LDB
    API --> PY
    PY --> RAW
    RAW --> PY
    LAPP -->|SQL reads| LDB
  end

  subgraph CLOUD[Hosted cloud environment]
    GH[GitHub repository<br/>cloud-deploy branch]
    SC[Streamlit Community Cloud<br/>app.py / APP_MODE=cloud]
    NDB[(Neon PostgreSQL<br/>capstone / production branch)]
    OBJ[(Neon Object Storage<br/>private player-portraits bucket)]
    ACT[GitHub Actions worker]
    AF[API-Football image source]
    GH --> SC
    SC -->|Pooled dashboard_reader| NDB
    SC -->|storage:read only| OBJ
    ACT -->|Direct capstone_owner connection| NDB
    ACT -->|storage:read + storage:write| OBJ
    ACT --> AF
  end

  LDB -.->|Versioned PostgreSQL export<br/>and controlled restore| NDB
```

The dotted connection is a point-in-time handoff, not a database replication stream.

## 3. Local Docker runtime

The root `docker-compose.yml` defines two services:

| Service | Responsibility |
|---|---|
| `db` | PostgreSQL 16 with PostGIS, health check and persistent named volume `pgdata`; normally published on host port 5432. |
| `dashboard` | Streamlit application built from the root `Dockerfile`; exposed on port 8501 and started after the database is healthy. |

Inside the Compose network, the dashboard connects to the database host `db`. A Python process running directly on Windows connects through `127.0.0.1` and the published port.

Start and inspect the stack:

```powershell
docker compose config
docker compose up -d --build
docker compose ps
docker compose logs --tail 100 dashboard
```

Stop containers without deleting database data:

```powershell
docker compose down
```

**Do not use `docker compose down -v` unless you intentionally want to delete the local `pgdata` volume.**

## 4. Cloud runtime: Streamlit Community Cloud + Neon

The hosted deployment uses the GitHub `cloud-deploy` branch and `app.py` as its Streamlit entry point.

### Neon PostgreSQL roles

| Consumer | Connection | Database role | Where it belongs |
|---|---|---|---|
| Hosted Streamlit dashboard | Pooled connection | `dashboard_reader` | Streamlit Community Cloud secrets as `DATABASE_URL` |
| Controlled GitHub Actions worker | Direct, non-pooled connection | `capstone_owner` | GitHub repository secret `NEON_DATABASE_URL` |

The dashboard role should have `CONNECT`, schema `USAGE` and `SELECT` access to the required tables/views. The hosted dashboard must never receive the direct owner connection. The ETL pipeline refuses to run when `APP_MODE=cloud`.

### Neon Object Storage

The private `player-portraits` bucket is on the Neon production branch. Object-storage credentials are separate from PostgreSQL roles.

| Credential | Scope | Consumer |
|---|---|---|
| `bmi-streamlit-photo-reader` | `storage:read` | Streamlit server; retrieves and caches private images |
| `bmi-github-photo-sync` | `storage:read`, `storage:write` | GitHub Actions worker; resumes and updates image objects |

The dashboard must not receive the worker's write credential. Keep the exact S3 endpoint and region shown by Neon; do not construct them manually.

### Streamlit secrets

Configure these values in Streamlit Community Cloud → app Settings → Secrets. Use real values in the secret manager only; never commit them.

```toml
APP_MODE = "cloud"
DATABASE_URL = "postgresql+psycopg2://dashboard_reader:URL_ENCODED_PASSWORD@YOUR-NEON-POOLER-HOST/capstone?sslmode=require"

NEON_STORAGE_READ_ENDPOINT = "YOUR_EXACT_NEON_STORAGE_ENDPOINT"
NEON_STORAGE_READ_REGION = "YOUR_NEON_STORAGE_REGION"
NEON_STORAGE_BUCKET = "player-portraits"
NEON_STORAGE_READ_ACCESS_KEY_ID = "YOUR_STORAGE_READ_ACCESS_KEY_ID"
NEON_STORAGE_READ_SECRET_ACCESS_KEY = "YOUR_STORAGE_READ_SECRET"

ENABLE_API_FOOTBALL_IMAGE_DISPLAY = "false"
```

Use the exact storage endpoint and region shown in Neon Console → Connect → Storage. URL-encode reserved characters in the database password. Keep `ENABLE_API_FOOTBALL_IMAGE_DISPLAY` false until the right to display provider images to the intended audience has been confirmed.

### GitHub Actions secrets

The image-refresh workflow uses repository Settings → Secrets and variables → Actions. It expects the following secret names:

| Secret | Purpose |
|---|---|
| `API_FOOTBALL_KEY` | API-Football API access |
| `NEON_DATABASE_URL` | Direct, non-pooled connection for `capstone_owner` |
| `NEON_STORAGE_ENDPOINT` | Exact Neon branch S3 endpoint |
| `NEON_STORAGE_REGION` | Region supplied by Neon |
| `NEON_STORAGE_BUCKET` | `player-portraits` |
| `NEON_STORAGE_WRITE_ACCESS_KEY_ID` | Write-capable storage credential ID |
| `NEON_STORAGE_WRITE_SECRET_ACCESS_KEY` | Write-capable storage secret |

The documented schedule is 02:15 UTC (07:45 India time), with manual workflow dispatch also available. GitHub scheduled workflows run from the repository's default branch; set `cloud-deploy` as the default branch if the schedule is expected to run from this branch.

## 5. GitHub workflow and branches

Repository: [T3MP35TT/Bundesliga-Match-Intelligence](https://github.com/T3MP35TT/Bundesliga-Match-Intelligence)

The hosted deployment tracks `cloud-deploy`. The local Docker release is maintained separately in the local Windows worktree/`main` setup. Treat them as separately managed deployment targets: review changes before promoting them, and do not assume the branches or databases are identical.

Typical cloud-branch update:

```powershell
git switch cloud-deploy
git pull origin cloud-deploy
# Make a focused change and run relevant validation
git status --short
git add <intended-files>
git commit -m "Describe the change"
git push origin cloud-deploy
```

The `cloud-deploy` branch is connected to Streamlit Community Cloud. GitHub Actions provides the separate scheduled player-image worker. No `.env`, database URL, API key or Neon credential belongs in Git.

## 6. Environment boundaries

- `APP_MODE=local`: local Docker / local PostgreSQL configuration is used.
- `APP_MODE=cloud`: hosted Neon configuration is used; ETL is blocked.
- Local `.env` is private and excluded from version control.
- Streamlit secrets contain only the dashboard reader and object-storage read credential.
- GitHub Actions secrets contain worker credentials.
- Local PostgreSQL and Neon are independent databases. Export/restore is an intentional operation and should be followed by validation.
