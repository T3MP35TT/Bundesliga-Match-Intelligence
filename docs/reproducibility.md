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

Use this path to rebuild the historical warehouse from the raw provider responses included in the repository, without making network requests to OpenLigaDB. The `cloud-deploy` branch contains the full raw-data set under `data/raw/`:

- 32 match-response JSON files: `bl1_2010.json` through `bl1_2025.json` and `bl2_2010.json` through `bl2_2025.json`.
- 32 official-table JSON snapshots, one for each league-season combination.
- `collection_manifest.json`, which records the raw-data collection inventory.

A normal clone of `cloud-deploy` includes these files. No separate raw-data ZIP, release download or restore command is needed.

First, audit the checked-out files:

```powershell
python scripts/audit_raw_data.py
```

Then run the deterministic offline build:

```powershell
python -m src.pipeline --mode full --from-raw --simulations 10000 --seed 42
```

`--from-raw` reads the saved JSON and does not call OpenLigaDB. The run processes the 32 historical league-season combinations, performs quality checks, fits/evaluates Elo, creates the configured 10,000-run latest-season simulation snapshots and refreshes analytical marts.

If `data/raw/` is unexpectedly empty or incomplete after cloning, stop and check that the repository was cloned from the `cloud-deploy` branch and that Git checkout completed successfully. Do not switch to API-backed extraction merely to compensate for a missing local checkout.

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
The completed fresh-clone walkthrough and retained acceptance evidence are summarised in [Clean-clone verification](clean_clone_verification.md).

## 9. Safe database handling

- Do not run `docker compose down -v` unless the local database volume is intentionally being deleted.
- Back up before a clean database restore or any operation that replaces existing objects.
- Do not copy local `.env` files into the cloud worktree.
- A local Docker restore does not update Neon. Cloud refresh is a separate, controlled operation documented in [Architecture and deployment](architecture_and_deployment.md).
