# Documentation guide

This folder contains the maintained project documentation. It is intentionally organised by task rather than by installer version, patch number or development milestone.

| Document | Use it when you need to... |
|---|---|
| [Architecture and deployment](architecture_and_deployment.md) | Understand the system, local Docker mode, cloud Neon mode, GitHub deployment and credential boundaries. |
| [Reproducibility](reproducibility.md) | Set up Windows, restore the database snapshot, rebuild from raw JSON or run the app. |
| [Clean-clone verification](clean_clone_verification.md) | Review the recorded fresh-clone setup, database restore, offline rebuild route, dashboard checks and acceptance evidence. |
| [Data pipeline](data_pipeline.md) | Understand extraction, transformation, loading, validation, models, marts and pipeline commands. |
| [API and data sources](api_and_data_sources.md) | Configure OpenLigaDB, understand request behaviour and review optional API-Football enrichment. |
| [Data model and SQL](data_model_and_sql.md) | Understand table relationships, table grain, marts and the 18 analytical SQL exercises. |
| [Analytics and models](analytics_and_models.md) | Review Elo methodology, evaluation metrics, season simulation assumptions and SQL performance. |
| [Data quality and limitations](data_quality_and_limitations.md) | Interpret provider gaps, official-table exceptions, event recovery and DQ results. |
| [Testing and validation](testing_and_validation.md) | Run pytest and the SQL, dashboard, benchmark and finalisation checks. |
| [Requirements traceability](requirements_traceability.md) | Map the capstone brief to implementation and acceptance evidence. |
| [Player data and attribution](player_data_and_attribution.md) | Understand scorer/role coverage, portrait provenance and redistribution restrictions. |
| [Submission evidence](submission_evidence.md) | Locate screenshots, machine-generated reports and handoff deliverables. |

## Documentation maintenance

Keep this folder focused on the current supported behaviour. Do not add separate documents for each installer version, patch, validation rerun or temporary development state. Update the relevant guide when behaviour changes, and record dated test results in `testing_and_validation.md` rather than creating a new file for every run.

The executable SQL remains under `../sql/`; the database schema files are the authority for exact column definitions and constraints. The root `README.md` is the project entry point; this page is the documentation index.
