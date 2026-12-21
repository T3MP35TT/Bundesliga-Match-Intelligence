"""Apply the current schema and load optional team/goal-getter raw references."""
from __future__ import annotations

import json
import sys
from pathlib import Path

# Support direct execution as ``python scripts\load_reference_data.py``.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.database.connection import get_engine, execute_schema  # noqa: E402
from src.database.reference_loader import load_reference_data  # noqa: E402


if __name__ == "__main__":
    engine = get_engine()
    execute_schema(engine)
    result = load_reference_data(engine)
    print(json.dumps(result, indent=2))
