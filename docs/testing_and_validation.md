# Testing and validation

## 1. Standard commands

Run from the project root with the local Python environment active and PostgreSQL available for database-backed checks.

```powershell
# Standard automated test suite
python -m pytest -v

# Compact repeat run
python -m pytest -q

# Focused Elo leakage checks
python -m pytest -v -k "leakage"
```

No PowerShell wrapper is required to run pytest. The PostgreSQL integration test requires the local database and the integration setting described by the test configuration.

## 2. Database-backed acceptance checks

```powershell
python scripts/audit_raw_data.py
python scripts/validate_sql.py
python scripts/performance_benchmark.py
python scripts/validate_dashboard.py
python scripts/build_insights_report.py
python scripts/export_submission_evidence.py
python scripts/finalize_validation.py
```

Start PostgreSQL before running the database-backed checks. If the database is not populated, restore the supplied snapshot or perform the offline raw rebuild described in [Reproducibility](reproducibility.md).

## 3. What the validators do

| Tool | Purpose / output |
|---|---|
| `scripts/audit_raw_data.py` | Checks required raw season inputs and JSON integrity; writes a raw-data audit report. |
| `scripts/validate_sql.py` | Executes the read-only analytical SQL blocks and saves results under `reports/sql_validation/`. |
| `scripts/performance_benchmark.py` | Captures before/after `EXPLAIN (ANALYZE, BUFFERS)` plans for the rolling-form query. |
| `scripts/validate_dashboard.py` | Runs Streamlit AppTest checks across the navigation destinations and page modules. |
| `scripts/build_insights_report.py` | Produces the database-backed `reports/insights_report.md`. |
| `scripts/export_submission_evidence.py` | Exports ETL, DQ, official-table exception and model-evaluation evidence. |
| `scripts/finalize_validation.py` | Checks the raw-data, pipeline/model, simulation, SQL, dashboard, benchmark and report outputs; writes a final validation summary. |
| `python -m pytest -v` | Runs the configured automated suite, including the parser, API client, ETL, model/leakage, SQL, dashboard and configured PostgreSQL integration tests. |

## 4. Recorded Windows acceptance — 23 December 2026

The latest supplied validation report records:

| Check | Recorded result |
|---|---:|
| `python -m pytest -v` | 32 passed, 0 failed |
| `python scripts/validate_sql.py` | 20 read-only SQL statements passed |
| `python scripts/validate_dashboard.py` | PASS; 6 navigation destinations, 4 workspace section tabs, 14 analytical modules and 18 page checks |
| `python scripts/finalize_validation.py` | PASS |
| Latest-season simulations | 70 league/matchday snapshots, 10,000 runs each; 1,260 team-snapshot rows |
| Query 18 benchmark | 31.879 ms before; 31.346 ms after (1.67% faster in that run) |

Performance figures depend on hardware, PostgreSQL version, data size and cache state. They are measurements from the recorded environment, not guaranteed results on another system.

## 5. Latest post-cleanup Windows test run — 25 December 2026

After the final script cleanup, the project owner ran `python -m pytest -v` from `D:\Bundesliga_Match_Intelligence` using Windows, Python 3.11.9 and pytest 9.2.0. The recorded result was **50 passed, 0 failed** in 3.00 seconds. This is the latest reported test-suite result and supersedes the earlier project-level count for the current handoff. The clean-clone application walkthrough is recorded separately in [Clean-clone verification](clean_clone_verification.md).

## 6. Historical test-count note

An earlier Windows run on 21 December 2026 recorded 392 passed tests, including a live PostgreSQL integration test. A later project-level validation report on 23 December recorded 32 passed tests. These reports were produced under different test-collection/configuration states; do not add the counts together or present them as one run. For the current handoff, use the later 23 December acceptance record and reproduce it with the commands above.

The project testing structure also separates concise project-level tests from detailed regression tests. Review `pyproject.toml` and the test configuration before comparing counts across branches or historical runs.

## 7. Interpreting warnings

- A source-data WARN can be non-blocking and should remain documented.
- An ERROR-severity rule that has `passed=true` and `failed_rows=0` is a successful check.
- Streamlit AppTest can print `ScriptRunContext` or deprecation warnings when rendered outside a live browser; judge the validator by its exit code and structured PASS result.
- A green test suite does not prove upstream API event completeness. Review [Data quality and limitations](data_quality_and_limitations.md) separately.

## 8. Evidence outputs

Retain the machine-generated outputs where present:

- `reports/raw_data_audit.json`
- `reports/pipeline_latest.json`
- `reports/sql_validation/latest.json` and result CSVs
- `reports/performance_benchmark.json` and `.md`
- `reports/dashboard_validation.json`
- `reports/final_validation_summary.json`
- `reports/insights_report.md`
- `reports/submission_evidence/etl_run_log.csv`
- `reports/submission_evidence/dq_results.csv`
- `reports/submission_evidence/dq_results_with_run.csv`
- `reports/submission_evidence/official_table_exceptions.csv`
- `reports/submission_evidence/model_evaluation.csv`

The manually captured ETL and DQ screenshots are in `docs/evidence/`.
