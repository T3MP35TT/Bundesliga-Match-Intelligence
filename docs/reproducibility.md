# Reproducibility guide

There are two supported paths. Use **database restore** to reproduce the supplied populated application state quickly. Use the **raw-only rebuild** to prove the required historical ETL can be reconstructed without an API call.

## A. Restore the supplied PostgreSQL snapshot

This path restores the exact populated database snapshot included at `database/capstone_submission.dump`.

```powershell
# 1. Create/configure .env and start PostgreSQL.
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
docker compose up -d db

# 2. Restore the populated custom-format database.
python scripts/restore_database.py

# 3. Start the dashboard.
docker compose up -d --build --remove-orphans dashboard
```

The dump is a PostgreSQL custom-format archive (`PGDMP`). The restore utility uses the Docker Compose `db` service and `pg_restore --clean --if-exists --no-owner --no-privileges --exit-on-error --single-transaction`. It does not need OpenLigaDB or API-Football credentials. The operation replaces matching objects in the target database; use a fresh database or back up first.

To export a new snapshot after a validated run:

```powershell
python scripts/export_database.py
```

## B. Rebuild the required 32 historical league-seasons from raw JSON

The saved raw layer is the authoritative offline input for the capstone period. It includes 32 match files and 32 official-table files for `bl1` and `bl2`, season start years 2010 through 2025.

```powershell
python scripts/audit_raw_data.py
python -m src.pipeline --mode full --from-raw --simulations 10000 --seed 42
```

`--from-raw` does not call the API. It parses the saved JSON, upserts the warehouse facts, loads reference files, runs source and model/simulation quality checks, fits/evaluates Elo, creates seeded 10,000-run latest-season simulation snapshots and refreshes analytical marts.

The required historical scope is 2010/11–2025/26. The optional 2026/27 current-season data extension is not part of that 32-season rebuild. The supplied populated database snapshot may include additional current-season data; use Path A when reproducing the exact bundled dashboard state.

## C. Rebuild raw JSON archive after a Git-only clone

Raw provider JSON is intentionally excluded from normal Git commits. In this submission it is bundled under `data/raw/`. For a source-only Git clone, publish the raw archive as a versioned release asset:

```powershell
python scripts/audit_raw_data.py
python scripts/package_raw_data.py
```

Restore the downloaded asset into the clone:

```powershell
python scripts/restore_raw_data.py .\Bundesliga_Match_Intelligence_Raw_Data.zip
python scripts/audit_raw_data.py
```

The restore script only writes below `data/raw/` and rejects path traversal. The project ZIP for evaluation already contains the raw files, so no separate restore is needed when using that ZIP.

## D. Deterministic model settings

The recorded final run used:

```powershell
python -m src.pipeline --mode full --from-raw --simulations 10000 --seed 42
```

The fixed seed and simulation count make the run reproducible for identical source data and package versions. Dependency ranges are recorded in `requirements.txt`; for exact environment recreation, use the same Python version and the versions shown in the test/acceptance evidence.

## E. Integrity checks

```powershell
python scripts/audit_raw_data.py
python scripts/validate_sql.py
python scripts/validate_dashboard.py
python scripts/finalize_validation.py
python -m pytest -v
```

The final acceptance summary is written to `reports/final_validation_summary.json`. It does not replace the detailed test log or source-data caveats. See `testing_and_validation.md` and `data_quality_and_limitations.md`.
