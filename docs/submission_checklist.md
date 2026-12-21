# Final submission checklist

Use the supplied project brief as the grading source. Do not mark a deliverable complete merely because its code file exists; retain the runtime evidence created from the populated database.

## Runtime evidence

1. From the activated `.venv`, run `python -m pytest -v`. The recorded Windows run passed 392/392 tests, including the live PostgreSQL integration test. Keep the terminal output as test evidence. Use `python -m pytest -q` for a compact repeat run and `python -m pytest -v -k "leakage"` for the focused Elo leakage check. `VERIFY_FINAL.ps1` is optional; it is not required to run tests.
2. Run the remaining database-backed acceptance checks and keep `reports/final_validation_summary.json` and all generated reports. Then run `python scripts/export_submission_evidence.py`. Keep the `etl_run_log.csv`, `dq_results.csv`, `dq_results_with_run.csv`, `official_table_exceptions.csv` and `model_evaluation.csv` files under `reports/submission_evidence/`.
3. Open the Streamlit **Data Health and Pipeline Monitor** page. Capture screenshots of its ETL run log, DQ results, official table exceptions and goal-event coverage tables.
4. Capture the Time Machine Table, Team Profile, Match Predictor, Title Race, Home Advantage Lab, Model Report Card, Club Directory, Player Statistics and SQL Lab pages with meaningful league/season selections.
5. Capture the measured before/after EXPLAIN ANALYZE timings from `reports/performance_benchmark.md`.
6. Keep the actual SQL result CSVs under `reports/sql_validation/` and the generated insights report.

## Code and documentation

- Root `docker-compose.yml`, `Dockerfile`, `.env.example`, `.gitignore`, `README.md` and `requirements.txt` are present.
- `sql/03_analysis_queries.sql` and `docs/SQL_Analysis_Queries.md` contain the 18 numbered assignment exercises.
- `docs/er_diagram.md`, `docs/data_dictionary.md`, `docs/architecture.md`, `docs/requirements_traceability.md`, `docs/exception_resolution_guide.md` and `docs/docker_runbook.md` are included.
- `notebooks/01_openligadb_api_exploration.ipynb` demonstrates a full match object and result-type inspection from cached raw JSON.
- `docs/demo_script.md` provides the required 10-minute presentation outline.

## Source-data honesty

List unresolved official table exceptions and goal-event gaps in the report. Missing source minutes, scorer IDs, running scores or goal events must remain visibly missing unless the value can be reconstructed deterministically. The Player Statistics page reports recorded scorers; it must not be described as a complete registered squad roster.
