# Documentation index

These documents are organised by the task a maintainer or evaluator needs to perform. The root `README.md` is the entry point.

| Guide | Use it for |
|---|---|
| `execution_guide.md` | Windows setup, environment, Docker start/stop and dashboard launch |
| `reproducibility.md` | Restore the supplied database dump or rebuild from the raw JSON layer |
| `pipeline_and_data.md` | API extraction, raw layer, transformation, database load, incremental mode and DQ gates |
| `elo_and_simulations.md` | Elo update logic, train/test split, probabilities, evaluation and 10,000-run season simulations |
| `data_quality_and_limitations.md` | Recorded warnings, unusable official snapshot and safe interpretation |
| `testing_and_validation.md` | Pytest, SQL validation, dashboard validation, performance benchmark and final acceptance |
| `requirements_traceability.md` | Mapping from the Project 2 PDF to implementation and evidence |
| `architecture.md` / `etl_flow.md` | Component architecture and ETL sequence |
| `er_diagram.md` / `data_dictionary.md` | Database relationships and field definitions |
| `SQL_Analysis_Queries.md` | Readable copy of all 18 analysis tasks; executable SQL is in `../sql/03_analysis_queries.sql` |
| `docker_runbook.md` | Docker service operation and database persistence |
| `performance_report.md` | Latest recorded EXPLAIN ANALYZE before/after measurement |
| `exception_resolution_guide.md` | Official table and source-data exception explanations |
| `goal_event_data_completeness.md` / `goal_event_recovery_etl_persistence.md` | Goal-event coverage and separately audited recovery provenance |
| `idempotency_acceptance_2026-12-21.md` | Recorded repeat-load acceptance evidence |
| `player_photo_credits.md` / `player_profile_v11_1_roles_sources.md` | Local player asset and profile/role provenance |
| `github_release_runbook.md` | Source repository and optional raw-data release process |
| `submission_checklist.md` | Final handoff checklist |

The submission deliberately does not include a presentation/demo script. The PDF asks for a demonstration as an evaluation activity, not as a source-code or database deliverable.
