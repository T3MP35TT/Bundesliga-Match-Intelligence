"""Apply idempotent DDL/index migrations without reloading facts or rerunning models."""
from __future__ import annotations

import sys
from pathlib import Path

# When invoked as ``python scripts\apply_schema.py``, Python puts the scripts
# directory (not the project root) on sys.path. Add the repository root so
# imports work consistently from PowerShell, scheduled tasks and IDEs.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.database.connection import get_engine, execute_schema  # noqa: E402


if __name__ == "__main__":
    execute_schema(get_engine())
    print("PASS: PostgreSQL schema and indexes are current; fact tables were not reloaded.")
