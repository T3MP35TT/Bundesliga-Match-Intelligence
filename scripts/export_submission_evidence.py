"""Export database-backed evidence required for the project submission."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
import sys

import pandas as pd
from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

QUERIES = {
    "etl_run_log": "SELECT * FROM etl_run_log ORDER BY run_id DESC LIMIT 1000",
    "dq_results": "SELECT * FROM dq_results ORDER BY checked_at DESC, check_id DESC LIMIT 5000",
    "dq_results_with_run": """
        SELECT d.*, r.pipeline_step, r.started_at, r.finished_at, r.status AS run_status
        FROM dq_results d LEFT JOIN etl_run_log r USING (run_id)
        ORDER BY d.checked_at DESC, d.check_id DESC LIMIT 5000
    """,
    "official_table_exceptions": """
        SELECT * FROM table_validation
        WHERE (official_data_status <> 'VALID' OR COALESCE(points_diff,0) <> 0)
        ORDER BY league_shortcut, season_start_year, team_id
    """,
    "model_evaluation": "SELECT * FROM model_evaluation ORDER BY split_name, metric_name, calculated_at DESC",
}


def main() -> None:
    from src.database.connection import get_engine

    out = ROOT / "reports" / "submission_evidence"
    out.mkdir(parents=True, exist_ok=True)
    engine = get_engine()
    manifest = {"created_at": datetime.now(timezone.utc).isoformat(), "exports": []}
    with engine.connect() as connection:
        for name, sql in QUERIES.items():
            frame = pd.read_sql_query(text(sql), connection)
            target = out / f"{name}.csv"
            frame.to_csv(target, index=False, encoding="utf-8-sig")
            manifest["exports"].append({"file": target.name, "rows": len(frame), "columns": list(frame.columns)})
    target = out / "manifest.json"
    target.write_text(json.dumps(manifest, indent=2, default=str), encoding="utf-8")
    print(json.dumps(manifest, indent=2, default=str))
    print("Evidence exports created under reports/submission_evidence")


if __name__ == "__main__":
    main()
