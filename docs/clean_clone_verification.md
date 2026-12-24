# Clean-clone end-to-end verification

## 1. Verification outcome

**Status: COMPLETED (project-owner confirmed).**

The project was cloned from the public GitHub repository on the `cloud-deploy` branch into a clean working copy, set up on Windows, connected to the local PostgreSQL service, and exercised through the database-backed Streamlit application. This is separate from the development/source folder and is intended to demonstrate that the repository can be used from a fresh checkout.

The clean-clone run was confirmed by the project owner during the final handoff review. The repository does not currently retain a separate terminal transcript for every step of that run; the reproducible commands and machine-generated acceptance evidence are listed below.

## 2. Repository and environment

| Item | Value |
|---|---|
| Git repository | `https://github.com/T3MP35TT/Bundesliga-Match-Intelligence.git` |
| Branch | `cloud-deploy` |
| Operating system | Windows 11 Pro |
| Python environment | Python 3.11.9 |
| Database | PostgreSQL 16 in Docker Compose |
| Dashboard | Streamlit, served locally on port `8501` |
| Data source | Preserved OpenLigaDB raw responses in `data/raw/` |

## 3. Fresh checkout and environment setup

Run these commands from PowerShell on a machine with Git, Python 3.11 and Docker Desktop installed:

```powershell
git clone --branch cloud-deploy https://github.com/T3MP35TT/Bundesliga-Match-Intelligence.git
Set-Location .\Bundesliga-Match-Intelligence

py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

if (-not (Test-Path .env)) {
    Copy-Item .env.example .env
}
```

Configure the local `.env` with the PostgreSQL password used by the Compose database. Keep `.env` local; it must not be committed to Git. Do not copy credentials from another machine or publish local secrets.

## 4. Database startup and clean-clone application path

The quick reproducibility route uses the published PostgreSQL snapshot:

```powershell
docker compose config --quiet
docker compose up -d db
docker compose ps
```

Wait for the database service to become healthy. Then prepare the filename expected by the restore helper and restore the snapshot:

```powershell
Copy-Item .\database\capstone_submission_2026-12-24.dump `
    .\database\capstone_submission.dump -Force
python scripts/restore_database.py
```

Start the dashboard and verify the service:

```powershell
docker compose up -d --build dashboard
docker compose ps
```

Open `http://localhost:8501`. The Streamlit application reads from PostgreSQL; it does not call OpenLigaDB directly.

## 5. Offline raw-data rebuild route

The `cloud-deploy` branch also includes the required raw API responses. This alternative demonstrates that the warehouse can be rebuilt without requesting historical data from OpenLigaDB:

```powershell
python scripts/audit_raw_data.py
python -m src.pipeline --mode full --from-raw --simulations 10000 --seed 42
```

The raw rebuild and database-snapshot restore are two distinct setup routes. Use one route to initialise a fresh local database; do not run both against the same populated database unless a rebuild is intended.

## 6. Acceptance checks and retained evidence

The project includes machine-generated validation outputs under `reports/`:

| Evidence file | What it demonstrates |
|---|---|
| `reports/final_validation_summary.json` | Overall validation result for pipeline/model, 10,000-run simulations, SQL, dashboard, benchmark and insights report |
| `reports/dashboard_validation.json` | Streamlit entry point, navigation and page-render validation |
| `reports/sql_validation/latest.json` | Executed analytical SQL statements and result files |
| `reports/performance_benchmark.json` and `.md` | `EXPLAIN ANALYZE` measurement before and after the index change |
| `reports/submission_evidence/etl_run_log.csv` | Pipeline-step execution history |
| `reports/submission_evidence/dq_results.csv` | Data-quality rule outcomes |
| `reports/submission_evidence/official_table_exceptions.csv` | Official-table comparison exceptions |
| `reports/submission_evidence/model_evaluation.csv` | Model evaluation metrics |
| `docs/evidence/etl_run_log.png` and `docs/evidence/dq_results.png` | Screenshots of operational and quality evidence |

The supplied final validation summary records `status: PASS`, 20 analytical SQL statements executed, 13 dashboard pages tested, the Query 18 performance benchmark, and 10,000 simulations for each latest-season matchday snapshot. The test/test-data report records its own upstream-data warnings; a `PASS` does not mean that volunteer-entered OpenLigaDB goal-event data is complete.

## 7. Latest automated test run

After the final script cleanup, the project owner ran the following command from the primary project folder:

```powershell
python -m pytest -v
```

Recorded result on Windows / Python 3.11.9 / pytest 9.2.0:

```text
collected 50 items
50 passed in 3.00s
```

This is the latest recorded project test run after the script cleanup. It is stated separately from the clean-clone application walkthrough above so the test result is not misrepresented as a CI run.

## 8. Known source-data limitations

The clean-clone verification checks reproducibility and application behaviour; it does not certify that the upstream API contains every goal-event detail. OpenLigaDB limitations remain disclosed in `docs/data_quality_and_limitations.md` and the generated data-quality reports. Missing scorer/minute fields, inconsistent goal-event sequences, match-goal count mismatches and the unusable `bl2_2010` official-table snapshot are retained as source warnings rather than fabricated values.

## 9. Safety and repeatability notes

- Do not commit `.env`, database passwords, API keys or Streamlit secrets.
- Do not run `docker compose down -v` unless intentionally deleting the local PostgreSQL volume.
- Restore the database snapshot only into the dedicated project database.
- A local Docker PostgreSQL database and the hosted Neon database are separate instances; restoring locally does not update the hosted database.
- For the full list of commands and recovery options, see [Reproducibility](reproducibility.md) and [Testing and validation](testing_and_validation.md).
