"""Measure rolling-form EXPLAIN ANALYZE plans before and after covering indexes."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import ROOT
from src.database.connection import get_engine

QUERY = """SELECT team_id,league_shortcut,season_start_year,kickoff_utc,match_id,result,points,
SUM(points) OVER(PARTITION BY team_id ORDER BY kickoff_utc,match_id
ROWS BETWEEN 4 PRECEDING AND CURRENT ROW) points_last_5
FROM fact_team_match"""

DROP_INDEXES = (
    "ix_match_home_form",
    "ix_match_away_form",
    "ix_team_match_rolling_home",
    "ix_team_match_rolling_away",
)
CREATE_INDEXES = (
    """CREATE INDEX IF NOT EXISTS ix_match_home_form
       ON fact_match(home_team_id,kickoff_utc,match_id)
       INCLUDE(league_shortcut,season_start_year,matchday,away_team_id,home_goals_ft,away_goals_ft)
       WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL""",
    """CREATE INDEX IF NOT EXISTS ix_match_away_form
       ON fact_match(away_team_id,kickoff_utc,match_id)
       INCLUDE(league_shortcut,season_start_year,matchday,home_team_id,home_goals_ft,away_goals_ft)
       WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL""",
)


def explain(conn) -> tuple[str, float | None]:
    rows = conn.exec_driver_sql("EXPLAIN (ANALYZE,BUFFERS,FORMAT TEXT) " + QUERY).fetchall()
    plan = "\n".join(str(row[0]) for row in rows)
    match = re.search(r"Execution Time: ([0-9.]+) ms", plan)
    return plan, float(match.group(1)) if match else None


def ensure_indexes(conn) -> None:
    for statement in CREATE_INDEXES:
        conn.exec_driver_sql(statement)
    conn.exec_driver_sql("ANALYZE fact_match")


def main() -> None:
    engine = get_engine()
    before_plan = after_plan = ""
    before_ms = after_ms = None
    error = None
    with engine.begin() as conn:
        # Remove both old and current benchmark indexes for a clean baseline.
        for index_name in DROP_INDEXES:
            conn.exec_driver_sql(f"DROP INDEX IF EXISTS {index_name}")
        conn.exec_driver_sql("ANALYZE fact_match")
        before_plan, before_ms = explain(conn)
        try:
            ensure_indexes(conn)
            after_plan, after_ms = explain(conn)
        except Exception as exc:  # always restore useful indexes before propagating
            error = exc
        finally:
            ensure_indexes(conn)
    timestamp = datetime.now(timezone.utc).isoformat()
    output = ROOT / "reports" / "performance_benchmark.md"
    output.parent.mkdir(parents=True, exist_ok=True)
    change = None if before_ms is None or after_ms is None else before_ms - after_ms
    pct = None if change is None or before_ms == 0 else 100.0 * change / before_ms
    content = [
        "# Rolling-form query performance benchmark",
        "",
        f"Measured at (UTC): {timestamp}",
        "",
        "The benchmark compares the same `fact_team_match` rolling-five-points query with the two dedicated covering partial indexes absent and present. Existing project indexes are not otherwise changed. The script restores both intended indexes in a `finally` block.",
        "",
        f"- Before index execution time: **{before_ms} ms**",
        f"- After index execution time: **{after_ms} ms**",
        f"- Difference (before - after): **{change} ms**",
        f"- Relative change: **{pct:.2f}%**" if pct is not None else "- Relative change: not available",
        "",
        ("The measured index result is slower on this dataset; the benchmark was completed, but a performance gain was not demonstrated. PostgreSQL may correctly prefer a sequential scan for this table size. Keep the measured plans and timings in the report and do not claim that the index made this query faster." if before_ms is not None and after_ms is not None and after_ms >= before_ms else "The measured after-index execution was faster on this run. This is environment- and cache-dependent; retain both measured plans and timings."),
        "",
        "## Before indexes",
        "",
        "```text",
        before_plan,
        "```",
        "",
        "## After indexes",
        "",
        "```text",
        after_plan,
        "```",
        "",
    ]
    output.write_text("\n".join(content), encoding="utf-8")
    benchmark_report = {
        "status": "PASS" if before_ms is not None and after_ms is not None and error is None else "FAIL",
        "measured_at_utc": timestamp,
        "before_ms": before_ms,
        "after_ms": after_ms,
        "difference_before_minus_after_ms": change,
        "relative_change_percent": pct,
        "indexes_restored": True,
        "markdown_report": str(output.relative_to(ROOT)),
        "error": str(error) if error else None,
    }
    (ROOT / "reports" / "performance_benchmark.json").write_text(
        json.dumps(benchmark_report, indent=2), encoding="utf-8"
    )
    print(f"Before: {before_ms} ms; after: {after_ms} ms; report: {output}")
    if error:
        raise error
    if before_ms is None or after_ms is None:
        raise RuntimeError("PostgreSQL did not return both EXPLAIN Execution Time measurements")


if __name__ == "__main__":
    main()
