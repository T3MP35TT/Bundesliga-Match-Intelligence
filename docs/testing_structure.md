# Project testing structure

The eight files directly inside `tests/` are the concise, project-level tests:

- `test_dashboard.py`
- `test_sql_lab.py`
- `test_models.py`
- `test_api.py`
- `test_analytics.py`
- `test_etl_pipeline.py`
- `test_postgres.py`
- `test_project.py`

The previous detailed feature and regression tests are retained in `tests/regression/`.
They are not deleted. Their project-root path references are adjusted for the extra folder level.
The shared `tests/conftest.py` and `tests/fixtures/` stay in `tests/` and are available to both groups.

`pyproject.toml` excludes `regression` from normal collection. Therefore the normal command runs only the eight main project tests:

```powershell
.\.venv\Scripts\python.exe -m pytest tests -v
```

Run the detailed regression tests when needed:

```powershell
.\.venv\Scripts\python.exe -m pytest --override-ini="norecursedirs=" tests/regression -v
```

Run both groups together:

```powershell
$env:RUN_DB_INTEGRATION = "1"
.\.venv\Scripts\python.exe -m pytest --override-ini="norecursedirs=" tests -v
Remove-Item Env:RUN_DB_INTEGRATION
```

The PostgreSQL test is skipped unless `RUN_DB_INTEGRATION=1` or `TEST_DATABASE_URL` is set.
