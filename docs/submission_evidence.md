# Submission evidence and handoff

## 1. Published repository

- Repository: [T3MP35TT/Bundesliga-Match-Intelligence](https://github.com/T3MP35TT/Bundesliga-Match-Intelligence)
- Hosted deployment branch: `cloud-deploy`
- Latest evidence commit recorded during handoff: `76e2f67` — `Add submission database backup and evidence screenshots`

The published commit added the two database-quality evidence screenshots and the dated PostgreSQL database archive. Check the live repository before a later release because branch contents can change.

## 2. Evidence screenshots

The following screenshots are stored under `docs/evidence/`:

| File | What it demonstrates |
|---|---|
| `etl_run_log.png` | Recent ETL execution history, pipeline steps, status and row counts |
| `dq_results.png` | Data-quality rule results, severity, pass/fail state, failed-row count and details |

A severity value such as `ERROR` is not by itself proof of a failed check. Interpret `passed`, `failed_rows` and `details` together.

## 3. Database handoff

The published database snapshot is:

`database/capstone_submission_2026-12-24.dump`

It is a PostgreSQL custom-format archive. The reproducibility guide explains how to prepare the canonical filename expected by the restore utility and restore into the dedicated local Compose database.

Do not commit `.env`, passwords, Neon connection strings, Streamlit secrets, API keys or storage credentials. The database backup is a data artifact, not a substitute for the source code or the raw JSON rebuild route.

## 4. Recommended final evidence set

Keep the following generated outputs when available:

- `reports/final_validation_summary.json`
- `reports/dashboard_validation.json`
- `reports/sql_validation/latest.json` and query result CSVs
- `reports/performance_benchmark.md` and JSON plan output
- `reports/insights_report.md`
- `reports/submission_evidence/etl_run_log.csv`
- `reports/submission_evidence/dq_results.csv`
- `reports/submission_evidence/dq_results_with_run.csv`
- `reports/submission_evidence/official_table_exceptions.csv`
- `reports/submission_evidence/model_evaluation.csv`

## 5. Clean-clone verification record

The project owner confirmed that a clean clone of the `cloud-deploy` branch was set up, connected to the local PostgreSQL service, and exercised through the Streamlit application. The documented workflow, commands, retained evidence paths and scope notes are consolidated in [Clean-clone verification](clean_clone_verification.md).

## 6. Final handoff checks

- [ ] The root README links to all maintained guides.
- [ ] `docs/` contains only the consolidated guides and `docs/evidence/` assets.
- [ ] Local `.env` and cloud secrets are not tracked by Git.
- [ ] The cloud `cloud-deploy` branch is up to date and the Streamlit deployment uses `app.py`.
- [ ] Neon remains the cloud database; local Docker PostgreSQL remains separate.
- [ ] The database snapshot can be restored in a dedicated local project database.
- [ ] Tests and database-backed validators have current output in `reports/`.
- [ ] OpenLigaDB source-data limitations are disclosed.
- [ ] The 10-minute live demonstration is prepared separately as an evaluation activity.
