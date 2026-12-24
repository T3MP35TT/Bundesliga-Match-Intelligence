# Reproducibility and local setup

This guide describes two ways to recreate the populated local application: restore the supplied PostgreSQL snapshot, or rebuild the warehouse from preserved raw JSON. Use the snapshot for a quick, known database state. Use the raw rebuild to reproduce the ETL without calling the source API.

## 1. Prerequisites

- Windows 10/11 and PowerShell.
- Python 3.11 or later (the recorded environment used Python 3.11.9).
- Docker Desktop with the Linux engine and Docker Compose.
- Git.

## 2. Clone and create the Python environment

```powershell
git clone --branch cloud-deploy https://github.com/T3MP35TT/Bundesliga-Match-Intelligence.git
Set-Location .\Bundesliga-Match-Intelligence

py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

Set a strong `POSTGRES_PASSWORD` and make sure it matches the password in the local `DATABASE_URL`. Keep `.env` private. Replace the OpenLigaDB User-Agent contact placeholder with a real contact before making API requests.

Activation is optional; direct execution works as well:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

## 3. Start local PostgreSQL

```powershell
docker compose config --quiet
docker compose up -d db
docker compose ps
```

Wait for `db` to report `healthy`. The local database is persisted in the named `pgdata` volume. Normal `docker compose down` preserves it; `docker compose down -v` deletes it.

## 4. Option A — restore the supplied database snapshot

The repository handoff includes a dated custom-format archive:

`database/capstone_submission_2026-12-24.dump`

The restore helper documentation refers to the canonical input name `database/capstone_submission.dump`. To use the published dated archive with that helper, create the expected-name copy first:

```powershell
Copy-Item .\database\capstone_submission_2026-12-24.dump .\database\capstone_submission.dump -Force
python scripts/restore_database.py
```

The restore utility validates the PostgreSQL custom-format archive and restores into the Compose `db` service. It uses a clean restore of matching objects. Run it only against the dedicated project database; back up anything that must be preserved first.

Start the dashboard after restore:

```powershell
docker compose up -d --build dashboard
docker compose ps
```

Open [http://localhost:8501](http://localhost:8501).

## 5. Option B — rebuild from preserved raw JSON

Use this path when the raw archive is present under `data/raw/` and you want to demonstrate that the historical warehouse can be rebuilt without network access.

Audit the raw files:

```powershell
python scripts/audit_raw_data.py
```

Run the deterministic offline build:

```powershell
python -m src.pipeline --mode full --from-raw --simulations 10000 --seed 42
```

`--from-raw` uses the saved JSON and does not call OpenLigaDB. The run loads the 32 historical league-season combinations, performs the quality checks, fits/evaluates Elo, creates the configured 10,000-run latest-season simulation snapshots and refreshes analytical marts.

If a Git-only clone does not contain the raw archive, obtain the separately distributed raw-data release asset and restore it using the project's raw-data restore utility. Then rerun `python scripts/audit_raw_data.py` before starting the pipeline. The raw provider JSON is not guaranteed to be present in every source-only Git clone.

## 6. Other pipeline modes

Full API-backed extraction and processing, when a source refresh is required:

```powershell
python -m src.pipeline --mode full
```

Incremental refresh for changed/active data:

```powershell
python -m src.pipeline --mode incremental
```

Recalculate models from facts already in PostgreSQL:

```powershell
python -m src.pipeline --models-only --simulations 10000 --seed 42
```

Use API-backed modes only when new or changed source data is needed. Review [API and data sources](api_and_data_sources.md) first. The dashboard itself does not need API credentials to query the populated database.

## 7. Run Streamlit directly from Windows (optional)

With the Docker database running and local `.env` pointing to `127.0.0.1` and the published database port:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py --server.port 8502
```

Open [http://localhost:8502](http://localhost:8502). This runs the Streamlit process on Windows while continuing to use the Docker PostgreSQL database.

## 8. Verify the environment

```powershell
python scripts/validate_sql.py
python scripts/validate_dashboard.py
python scripts/finalize_validation.py
python -m pytest -v
```

See [Testing and validation](testing_and_validation.md) for the purpose of each check and the recorded Windows results.

## 9. Safe database handling

- Do not run `docker compose down -v` unless the local database volume is intentionally being deleted.
- Back up before a clean database restore or any operation that replaces existing objects.
- Do not copy local `.env` files into the cloud worktree.
- A local Docker restore does not update Neon. Cloud refresh is a separate, controlled operation documented in [Architecture and deployment](architecture_and_deployment.md).
