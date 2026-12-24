# Execution guide (Windows)

## 1. Prerequisites

- Windows 11.
- Docker Desktop with the WSL 2 backend and Docker Compose v2.
- Python 3.11 or newer (the recorded acceptance run used Python 3.11.9).
- PowerShell 7 or Windows PowerShell 5.1.

## 2. Configure the project

Open PowerShell in the extracted project folder, for example `D:\bb\Bundesliga_Match_Intelligence`.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

Set a strong `POSTGRES_PASSWORD`. If both `POSTGRES_PASSWORD` and `DATABASE_URL` are present, keep the passwords aligned. The `.env` file is local and must not be committed. Replace the OpenLigaDB User-Agent contact placeholder before making live API requests.

If PowerShell blocks activation scripts, use a process-only policy change for the current terminal:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\.venv\Scripts\Activate.ps1
```

Activation is optional; direct execution also works:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

## 3. Start PostgreSQL and dashboard with Docker

```powershell
docker compose config --quiet
docker compose up -d --build --remove-orphans
docker compose ps
```

Wait for the `db` service to show `healthy` and the dashboard to show `Up`. The Compose file runs only two services:

- `db`: `postgis/postgis:16-3.4`, database `capstone`, persistent named volume `pgdata`, host port 5432.
- `dashboard`: the Streamlit app built from `Dockerfile`, host port 8501, dependent on the healthy database.

Open <http://localhost:8501>.

## 4. Restore the supplied populated database (recommended for first launch)

```powershell
python scripts/restore_database.py
```

The restore script validates the PostgreSQL custom-format `PGDMP` signature, copies the dump into the database container and restores it with `pg_restore`. It uses `--clean`; restoring into an existing database replaces matching project objects. Back up a database that contains work you need to keep.

## 5. Run Streamlit locally (optional)

Keep the Docker database running, then launch a local Streamlit process:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py --server.port 8502
```

Open <http://localhost:8502>. For this mode, `.env` uses `POSTGRES_HOST=127.0.0.1` and the published host database port.

## 6. Normal operation

```powershell
docker compose up -d
docker compose ps
docker compose logs --tail 100 dashboard
```

Stop services without deleting database data:

```powershell
docker compose down
```

Do not use `docker compose down -v` unless you intentionally want to delete the persistent PostgreSQL volume.

## 7. Run the required analysis and checks

```powershell
python scripts/validate_sql.py
python scripts/validate_dashboard.py
python scripts/performance_benchmark.py
python scripts/build_insights_report.py
python scripts/export_submission_evidence.py
python scripts/finalize_validation.py
python -m pytest -v
```

The performance benchmark temporarily manages its dedicated indexes and restores the intended index state; make a database backup before running it on a database containing irreplaceable work. The AppTest validator can print Streamlit `ScriptRunContext` and deprecation warnings in bare mode; judge success by the JSON result and exit code.
