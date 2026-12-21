# Validation Matrix

**Source package:** root-layout consolidated project, 18 December 2026.

## Confirmed local Windows checks (21 December 2026)

| Check | Result | Evidence / scope |
|---|---|---|
| Full pytest suite | PASS | `python -m pytest -v`: 392 passed, 0 failed in 12.59s |
| Repeat full pytest suite | PASS | Second `python -m pytest -v`: 392 passed, 0 failed in 12.47s |
| Quiet pytest run | PASS | `python -m pytest -q` completed without failures |
| PostgreSQL integration smoke test | PASS | `tests\test_postgres_integration.py` passed as part of the full suite against the running local PostgreSQL container |
| Elo leakage test | PASS | `python -m pytest -v -k "leakage"`: 1 passed, 391 deselected in 4.00s |
| Python compilation | PASS | `VERIFY_FINAL.ps1` reported compilation PASS after compiling application, analysis pages, helpers and scripts |
| SQL exercise parser | PASS | 20 read-only SQL statements parse into exercises 01–17; exercise 18 is a separate measured EXPLAIN benchmark |
| Parser/schema contract | PASS | Tests assert the goal columns emitted by the transformer exist in the PostgreSQL schema |
| Elo walk-forward unit tests | PASS | Training-only parameter fit, no-future prediction checks and same-kickoff batch handling |
| Evaluation tests | PASS | Independent accuracy/favourite-win calculations, 3-class Brier score, valid probability rows and calibration bins |
| Simulation unit tests | PASS | 10,000-run implementation; reproducible seeded output; tie-share probability mass preserved for title/top-four/bottom-three |
| Dashboard compile/static checks | PASS | `app.py` and all 12 page scripts compile; this is a compile check, not proof of interactive page acceptance |
| Full SQL exercise execution against populated PostgreSQL | PENDING | Must run all read-only query blocks and capture the results |
| Streamlit page runtime and interactions | PENDING | Must render the entry point and all pages against PostgreSQL, then manually check filters and interactions |
| EXPLAIN before/after measurement | PENDING | `scripts/performance_benchmark.py` must record actual plans and timings against the populated database |
| Full pipeline rebuild and idempotency | PENDING | Rebuild from the raw layer, then run again and confirm no duplicate records |

## Direct test commands and further live acceptance

Run pytest directly from the activated project virtual environment:

```powershell
python -m pytest -v
python -m pytest -q
python -m pytest -v -k "leakage"
```

The standard full-suite command is `python -m pytest -v`. The confirmed Windows run included a passing PostgreSQL integration smoke test. `VERIFY_FINAL.ps1` is an optional combined acceptance helper, not a requirement for running pytest.

The remaining database-backed acceptance checks are separate from pytest. Complete them against the populated PostgreSQL database:

1. Run the full pipeline from existing raw files and verify its run log and quality results.
2. Run the pipeline a second time and verify idempotency / zero duplicate additions.
3. Execute all read-only SQL exercise blocks and capture their outputs.
4. Render the Streamlit entry point and all pages against PostgreSQL; manually test the filters and interactions.
5. Measure the rolling-form query before and after the supporting indexes, and retain both plans and timings.
6. Build the database-backed insights report and export ETL/DQ/model evidence.
7. Retain `reports/final_validation_summary.json` when all required acceptance checks are complete.

## Source-data caveats are not parser defects

OpenLigaDB data is community-maintained. Missing or inconsistent provider events are retained and disclosed; this project never manufactures goals, scorer names or goal minutes to force a reconciliation. Goal-event-dependent analyses exclude matches whose event sequences cannot be verified, and the reconciliation exercise reports the remaining mismatch rate. Official-table snapshots with all-zero statistics are marked unusable rather than compared as if they were ground truth.

The confirmed local Windows test result is 392 passed with the PostgreSQL integration test included. This verifies the current collected test suite in that environment; it does not establish that every historical source event is correct. Retain all source-data warnings and unresolved validation exceptions in the final report. A green test suite or pipeline status does not mean the source provider supplied every event correctly.
