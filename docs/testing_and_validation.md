# Testing and validation

## Recorded Windows acceptance results

The latest user-run verification on Windows, Python 3.11.9, completed on 23 December 2026:

| Check | Result |
|---|---:|
| `python -m pytest -v` | 32 passed, 0 failed |
| `python scripts/validate_sql.py` | 20 read-only SQL statements passed |
| `python scripts/validate_dashboard.py` | PASS; 6 navigation destinations, 4 workspace section tabs, 14 original analytical modules, 18 page checks |
| `python scripts/finalize_validation.py` | PASS |
| Latest-season simulations | 1,260 rows; 10,000 runs for each of 70 league/matchday snapshots |
| Query 18 benchmark | Before 31.879 ms; after 31.346 ms; 1.67% faster in that run |

These are the user's recorded Windows results, not a claim that the same timings will be reproduced on every machine. The performance measurement depends on PostgreSQL version, hardware, cache state and data state.

## Commands to reproduce the checks

Start PostgreSQL first (`docker compose up -d db`), then run from the project root:

```powershell
python scripts/audit_raw_data.py
python scripts/validate_sql.py
python scripts/performance_benchmark.py
python scripts/validate_dashboard.py
python scripts/build_insights_report.py
python scripts/export_submission_evidence.py
python scripts/finalize_validation.py
python -m pytest -v
```

If the database has not yet been populated, restore `database/capstone_submission.dump` or run the offline raw rebuild described in `reproducibility.md` before validation.

## What each validator checks

- `audit_raw_data.py`: required raw season files, JSON integrity and complete historical match seasons.
- `validate_sql.py`: executes the saved read-only SQL exercises and stores result CSVs under `reports/sql_validation/`.
- `performance_benchmark.py`: measures query 18 before and after dedicated indexes and writes a benchmark report.
- `validate_dashboard.py`: runs Streamlit AppTest checks across navigation and page modules; writes `reports/dashboard_validation.json`.
- `build_insights_report.py`: creates the database-backed `reports/insights_report.md`.
- `export_submission_evidence.py`: exports ETL run log, DQ outcomes, official table exceptions and model evaluation evidence.
- `finalize_validation.py`: checks raw integrity, pipeline/model state, 10k simulations, SQL, dashboard rendering, benchmark and report outputs; writes `reports/final_validation_summary.json`.
- `python -m pytest -v`: runs parser, API-client, ETL, model/leakage, SQL, dashboard, raw tooling and PostgreSQL integration tests.

## Warnings vs failures

The Streamlit AppTest process may print `ScriptRunContext` warnings because pages are rendered outside a running browser session. Streamlit may also print a `use_container_width` deprecation warning. Those messages are not failures if the validator exits successfully and writes `status: PASS`.

Source-data WARN checks are intentionally non-blocking when their severity is WARN. They remain disclosed in `docs/data_quality_and_limitations.md`. A failed ERROR-severity check must block analytical mart refresh/acceptance.

## Latest evidence files

- `reports/final_validation_summary.json`
- `reports/dashboard_validation.json`
- `reports/sql_validation/latest.json` and the accompanying 20 CSV outputs
- `reports/performance_benchmark.json` and `reports/performance_benchmark.md`
- `reports/insights_report.md`
- `reports/submission_evidence/etl_run_log.csv`
- `reports/submission_evidence/dq_results.csv`
- `reports/submission_evidence/dq_results_with_run.csv`
- `reports/submission_evidence/official_table_exceptions.csv`
- `reports/submission_evidence/model_evaluation.csv`
