"""Apply additive API metadata schema and backfill from existing cached raw JSON."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import REPORTS_DIR  # noqa: E402
from scripts.backfill_api_enrichment import backfill  # noqa: E402


def main() -> None:
    result = backfill()
    report_path = REPORTS_DIR / "api_enrichment_v10_backfill.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    print(f"PASS: API enrichment backfill report: {report_path}")


if __name__ == "__main__":
    main()
