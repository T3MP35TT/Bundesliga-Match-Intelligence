# Goal-event recovery and ETL persistence

**Investigation date:** 21 December 2026; follow-up full raw rebuild: 23 December 2026.
**Primary source:** OpenLigaDB.
**Supplementary source:** API-Football (limited, explicitly audited event-level supplement).

## Source problem

The required 32-season OpenLigaDB history contains 9,792 finished matches and 27,983 raw provider goal-event rows. Match scores imply 28,506 goals. The original raw audit found 368 event-count mismatches (264 too few and 104 too many). An OpenLigaDB retry across season, matchday and individual match endpoints returned no events for 152 finished non-zero-score matches with empty goal lists.

## Secondary-source investigation

Ten API-Football fixture responses were retained under `data/raw/api_football_goal_events/`. The API responses contained 39 goal events across those fixtures while the corresponding OpenLigaDB data contained 26. This aggregate difference was not treated as a safe import count. Seventeen individually selected candidate rows were staged and checked against match, team, score and source identity:

- 10 rows marked `READY_FOR_IMPORT` were imported into `fact_goal` across nine matches.
- 7 rows from BL2 match 63678 (Heidenheim 5–2 Karlsruhe, 2022/23) remain `REVIEW_MATCH_CONFLICT` and are not inserted because the score-state sequence cannot be mapped safely.

The ten imported rows have audit links in `audit_api_football_goal_recovery_import`. Unmapped scorer IDs remain NULL; names are preserved. Added time is recorded separately from the base minute. No OpenLigaDB raw source file was overwritten.

## Reproduction and provenance files

- Raw supplementary responses: `data/raw/api_football_goal_events/`.
- Stage/validate utility: `scripts/stage_api_football_goal_recovery.py` (supports `--dry-run`).
- Transactional import definition: `sql/api_football_goal_recovery_import.sql` (dry-run by default; applying requires explicit `-v apply=true` with psql).
- Loader persistence logic: `src/database/loader.py` preserves rows linked to the recovery audit table during season reloads.

The normal required OpenLigaDB-only raw rebuild does not call this supplementary source. Use the populated database dump to reproduce the exact database state. If rebuilding a fresh database and electing to reproduce the optional supplement, first stage and validate the local API-Football response files, review the preview, then run the import SQL in explicit apply mode after a database backup. Do not run the import twice; the SQL prevents duplicate imports.

## Latest full offline rebuild and data-quality state

A subsequent full raw rebuild on Windows, 23 December 2026, completed with `status: SUCCESS` using:

```powershell
python -m src.pipeline --mode full --from-raw --simulations 10000 --seed 42
```

The run made no API calls, processed all 32 historical league-seasons and completed Elo fitting and the latest-season simulation snapshots. The loader contains the audited-row preservation safeguard; the final database DQ checks reported 28,404 `fact_goal` rows and the following outstanding event limitations: 1 missing running score, 1,098 invalid chronological sequences, 3,361 missing minutes (11.83%), 3,410 missing scorers (12.01%), and 359 event-count mismatches (255 too few, 104 too many).

These figures are the latest all-database quality checks, not the original raw-only audit counts. They must be reported with their denominator and scope.

## Interpretation

The supplement improves event detail for nine matches but does not close all source gaps. Keep the seven conflicting events quarantined, preserve audit links, and do not manufacture missing goals or metadata. Event-sequence-dependent SQL analyses must exclude incomplete/non-monotonic sequences and disclose the eligible sample.
