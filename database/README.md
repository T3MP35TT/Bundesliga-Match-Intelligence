# Populated PostgreSQL handoff

`capstone_submission.dump` is a PostgreSQL custom-format (`PGDMP`) export from the final project database after the successful 23 December 2026 raw-data pipeline/model/simulation run. It contains the populated warehouse, model evaluation, 10,000-run season simulation snapshots, ETL/DQ history and the audit-linked goal-event recovery records.

The dump was exported from the running Docker PostgreSQL service with `python scripts/export_database.py`. It contains the database objects and data, not the local `.env` password.

## Restore into the project Docker database

1. Create `.env` from `.env.example` and set a strong `POSTGRES_PASSWORD`.
2. Start the database: `docker compose up -d db`.
3. Wait for the `db` service to report `healthy`.
4. Run from the project root: `python scripts/restore_database.py`.

The restore script validates the PostgreSQL custom-format signature and uses `pg_restore --clean --if-exists`. **It replaces matching objects in the configured `capstone` database.** Restore only into the dedicated project database or take a backup first.

## Export an updated snapshot

After a new successful pipeline run and validation, use `python scripts/export_database.py`. The exporter uses the container's `pg_dump -Fc` and verifies the `PGDMP` signature before returning.
