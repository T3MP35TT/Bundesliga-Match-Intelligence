# 30-Day Development and Acceptance Plan

This follows the four checkpoint groups in the Project 2 brief. Dates are relative to the assigned project start date.

| Phase | Days | Deliverables | Acceptance gate |
|---|---:|---|---|
| 1. Setup and extraction | 1–7 | Python environment, Docker/PostgreSQL, API exploration, raw JSON cache, README start | Raw files saved, first dimensions/facts loaded, result type IDs documented |
| 2. Database and ETL | 8–14 | Full schema, upserts, goal replacement, official tables, incremental mode, run logs | Repeated load creates no duplicates; all available league-seasons reconciled |
| 3. SQL, quality and Elo | 15–21 | 18 SQL queries, 20 quality rules, Elo model, leakage test, independent test metrics | Every query executed; exceptions reviewed; training/test boundary verified |
| 4. Simulation and application | 22–30 | 10,000-run simulations, seven required dashboard pages, report, performance evidence, demo | Clean-clone run works; calibration chart and performance timings captured |

## Completion rule

A phase is complete only when its acceptance gate has evidence. Code presence alone is not proof that the database or model has run successfully.
