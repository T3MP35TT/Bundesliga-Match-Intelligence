"""Execute every read-only analytical query (01-17) against PostgreSQL.

Query 18 is the before/after EXPLAIN benchmark and is run separately by
scripts/performance_benchmark.py because it intentionally manages indexes.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

import pandas as pd
from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SQL_PATH = ROOT / "sql" / "03_analysis_queries.sql"
REPORT_DIR = ROOT / "reports" / "sql_validation"


SECTION_RE = re.compile(r"^\s*--\s*(\d{2}[a-z]?)\.\s*(.*?)\s*$", re.IGNORECASE)


def split_sql_statements(source: str) -> list[str]:
    """Split SQL on semicolons outside quoted strings/comments/dollar blocks."""
    statements: list[str] = []
    current: list[str] = []
    i = 0
    quote: str | None = None
    dollar_tag: str | None = None
    line_comment = False
    block_depth = 0
    while i < len(source):
        ch = source[i]
        nxt = source[i + 1] if i + 1 < len(source) else ""
        if line_comment:
            if ch == "\n":
                line_comment = False
                current.append(ch)
            i += 1
            continue
        if block_depth:
            if ch == "/" and nxt == "*":
                block_depth += 1
                i += 2
            elif ch == "*" and nxt == "/":
                block_depth -= 1
                i += 2
            else:
                i += 1
            continue
        if dollar_tag:
            if source.startswith(dollar_tag, i):
                current.append(dollar_tag)
                i += len(dollar_tag)
                dollar_tag = None
            else:
                current.append(ch)
                i += 1
            continue
        if quote:
            current.append(ch)
            if ch == quote:
                if i + 1 < len(source) and source[i + 1] == quote:
                    current.append(source[i + 1])
                    i += 2
                    continue
                quote = None
            elif ch == "\\" and quote == "'" and i + 1 < len(source):
                current.append(source[i + 1])
                i += 2
                continue
            i += 1
            continue
        if ch == "-" and nxt == "-":
            line_comment = True
            i += 2
            continue
        if ch == "/" and nxt == "*":
            block_depth = 1
            i += 2
            continue
        if ch in ("'", '"'):
            quote = ch
            current.append(ch)
            i += 1
            continue
        if ch == "$":
            match = re.match(r"\$[A-Za-z_][A-Za-z_0-9]*\$|\$\$", source[i:])
            if match:
                dollar_tag = match.group(0)
                current.append(dollar_tag)
                i += len(dollar_tag)
                continue
        if ch == ";":
            statement = "".join(current).strip()
            if statement:
                statements.append(statement)
            current = []
            i += 1
            continue
        current.append(ch)
        i += 1
    trailing = "".join(current).strip()
    if trailing:
        statements.append(trailing)
    return statements


def load_query_blocks() -> list[dict]:
    source = SQL_PATH.read_text(encoding="utf-8")
    blocks: list[dict] = []
    current_id = None
    current_title = None
    current_lines: list[str] = []

    def flush() -> None:
        if current_id is None:
            return
        content = "\n".join(current_lines)
        for statement in split_sql_statements(content):
            if re.search(r"\b(EXPLAIN|CREATE|DROP|ALTER|INSERT|UPDATE|DELETE|TRUNCATE)\b", statement, re.IGNORECASE):
                raise ValueError(f"Non-read-only statement detected in SQL exercise {current_id}: {statement[:80]}")
            blocks.append({"section": current_id, "title": current_title or f"Exercise {current_id}", "sql": statement})

    for line in source.splitlines():
        match = SECTION_RE.match(line)
        if match:
            flush()
            current_id = match.group(1).lower()
            current_title = match.group(2)
            current_lines = []
            if current_id == "18":
                current_id = None
                break
        elif current_id is not None:
            current_lines.append(line)
    flush()
    return blocks


def run_validation() -> dict:
    from src.database.connection import get_engine

    blocks = load_query_blocks()
    required_sections = {"01", "02", "03", "04a", "04b", "05", "06", "07", "08", "09a", "09b", "10", "11", "11b", "12", "13", "14", "15", "16", "17"}
    actual_sections = {block["section"] for block in blocks}
    missing_sections = sorted(required_sections - actual_sections)
    if missing_sections or len(blocks) < 18:
        raise RuntimeError(
            f"SQL exercise coverage is incomplete: {len(blocks)} read-only statements; missing sections={missing_sections}"
        )

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    engine = get_engine()
    results = []
    with engine.connect() as conn:
        for index, block in enumerate(blocks, start=1):
            started = time.perf_counter()
            frame = pd.read_sql_query(text(block["sql"]), conn)
            elapsed = time.perf_counter() - started
            safe_title = re.sub(r"[^a-z0-9]+", "_", block["title"].lower()).strip("_")[:48]
            csv_path = REPORT_DIR / f"{index:02d}_{block['section']}_{safe_title or 'query'}.csv"
            frame.to_csv(csv_path, index=False)
            results.append({
                "statement": index,
                "section": block["section"],
                "title": block["title"],
                "rows": int(len(frame)),
                "columns": list(frame.columns),
                "seconds": round(elapsed, 4),
                "csv": str(csv_path.relative_to(ROOT)),
            })

        # Sanity checks compare analytical outputs with underlying warehouse counts.
        expected = {
            "team_season_rows": int(conn.exec_driver_sql("SELECT COUNT(*) FROM mart_team_season").scalar_one()),
            "season_rows": int(conn.exec_driver_sql("SELECT COUNT(DISTINCT (league_shortcut,season_start_year)) FROM fact_match WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL").scalar_one()),
            "team_match_rows": int(conn.exec_driver_sql("SELECT COUNT(*) FROM fact_team_match").scalar_one()),
            "test_prediction_rows": int(conn.exec_driver_sql("SELECT COUNT(*) FROM model_prediction WHERE is_test AND actual_outcome IS NOT NULL").scalar_one()),
            "elo_rows": int(conn.exec_driver_sql("SELECT COUNT(*) FROM elo_rating").scalar_one()),
        }

    checks = []
    def add_check(name: str, passed: bool, detail: str) -> None:
        checks.append({"name": name, "passed": bool(passed), "detail": detail})

    # Query order is deterministic from the authored numbered blocks:
    # 01,02,03,04a,04b,05,06,07,08,09a,09b,10,11,11b,12,13,14,15,16,17.
    by_section: dict[str, list[dict]] = {}
    for result in results:
        by_section.setdefault(result["section"], []).append(result)
    q1 = by_section.get("01", [{}])[0]
    q2 = by_section.get("02", [{}])[0]
    q4a = by_section.get("04a", [{}])[0]
    q14 = by_section.get("14", [{}])[0]
    q16 = by_section.get("16", [{}])[0]
    q17 = by_section.get("17", [{}])[0]
    q12 = by_section.get("12", [{}])[0]

    add_check("final_table_team_season_coverage", q1.get("rows") == expected["team_season_rows"],
              f"Query returned {q1.get('rows')} rows; mart_team_season has {expected['team_season_rows']}.")
    add_check("season_outcome_rates_coverage", q2.get("rows") == expected["season_rows"],
              f"Query returned {q2.get('rows')} rows; {expected['season_rows']} complete league-seasons exist.")
    add_check("season_goal_averages_coverage", q4a.get("rows") == expected["season_rows"],
              f"Query returned {q4a.get('rows')} rows; expected {expected['season_rows']}.")
    add_check("rolling_form_covers_each_team_match", q14.get("rows") == expected["team_match_rows"],
              f"Query returned {q14.get('rows')} rows; fact_team_match has {expected['team_match_rows']}.")
    add_check("historical_elo_top_ten", q16.get("rows") == min(10, expected["elo_rows"]),
              f"Query returned {q16.get('rows')} rows from {expected['elo_rows']} Elo records.")
    add_check("test_favourite_query_sample_size", q17.get("rows") == 1 and expected["test_prediction_rows"] > 0,
              f"Query rows={q17.get('rows')}; test predictions={expected['test_prediction_rows']}.")
    add_check("goal_event_reconciliation_summary", q12.get("rows") == 1,
              f"Query returned {q12.get('rows')} summary row(s).")

    report = {
        "status": "PASS" if all(c["passed"] for c in checks) else "FAIL",
        "read_only_statements_executed": len(results),
        "expected_warehouse_counts": expected,
        "checks": checks,
        "results": results,
    }
    (REPORT_DIR / "latest.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    if report["status"] != "PASS":
        raise RuntimeError("SQL validation failed: " + json.dumps([c for c in checks if not c["passed"]], indent=2))
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-parse", action="store_true", help="Parse the query file without connecting to PostgreSQL")
    args = parser.parse_args()
    blocks = load_query_blocks()
    if args.dry_parse:
        print(json.dumps({"parsed_statements": len(blocks), "sections": [b["section"] for b in blocks]}, indent=2))
        return
    report = run_validation()
    print(f"PASS: executed {report['read_only_statements_executed']} read-only SQL statements; report: reports/sql_validation/latest.json")


if __name__ == "__main__":
    main()
