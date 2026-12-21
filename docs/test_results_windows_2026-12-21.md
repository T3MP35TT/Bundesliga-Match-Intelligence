# Windows Test Results — 21 December 2026

## Environment

- Operating system: Windows (`win32`)
- Python: 3.11.9
- pytest: 9.2.0
- pytest configuration: `pyproject.toml`
- pytest root directory: `D:\Bundesliga_Match_Intelligence`
- PostgreSQL: local Docker Compose database container running for the integration test

## Results

| Run | Command | Result | Duration |
|---|---|---:|---:|
| Full verbose suite | `python -m pytest -v` | **392 passed, 0 failed** | 12.59 s |
| Full verbose repeat | `python -m pytest -v` | **392 passed, 0 failed** | 12.47 s |
| Quiet suite | `python -m pytest -q` | **Passed** | Summary duration not printed in supplied terminal capture |
| Elo leakage selection | `python -m pytest -v -k "leakage"` | **1 passed, 391 deselected** | 4.00 s |

The full suite included `tests\test_postgres_integration.py`, which passed. The local PostgreSQL integration test was therefore not skipped in this Windows run.

## Compilation

The user also ran the optional `VERIFY_FINAL.ps1` combined local verification helper after the Docker database container was running. It reported:

```text
Complete pytest suite including live PostgreSQL smoke test
...
Compile application, analysis pages, helpers and scripts
PASS: tests and Python compilation completed successfully.
```

The preferred direct test command for future runs is:

```powershell
python -m pytest -v
```

Other useful commands:

```powershell
python -m pytest -q
python -m pytest -v -k "leakage"
```

No PowerShell wrapper is required to execute pytest.

## Scope and limitations

These results demonstrate that the 392 tests collected by the project's `pyproject.toml` passed in the reported Windows environment. They do not, by themselves, prove that all 18 analytical SQL exercises have been independently reviewed, that all historical data-quality exceptions have been explained, or that the performance benchmark and final submission evidence are complete. Those remain separate acceptance items in the project checklist.
