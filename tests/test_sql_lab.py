"""MAIN PROJECT TEST SUITE: SQL Lab safety and query checks."""
from __future__ import annotations

from pathlib import Path

import pytest

from scripts.sql_lab_runtime import validate_read_only_query

ROOT = Path(__file__).resolve().parents[1]


def test_sql_lab_accepts_select_and_read_only_cte():
    assert validate_read_only_query("SELECT 1 AS value;") == "SELECT 1 AS value"
    query = "WITH results AS (SELECT 1 AS points) SELECT points FROM results"
    assert validate_read_only_query(query) == query


def test_sql_lab_blocks_writes_and_multiple_statements():
    with pytest.raises(ValueError):
        validate_read_only_query("DELETE FROM fact_match")
    with pytest.raises(ValueError):
        validate_read_only_query("SELECT 1; DROP TABLE fact_match")


def test_sql_lab_page_and_analysis_queries_exist():
    page = ROOT / "analysis_pages" / "12_SQL_Lab.py"
    queries = ROOT / "sql" / "03_analysis_queries.sql"
    assert page.is_file()
    assert queries.is_file()
    query_source = queries.read_text(encoding="utf-8")
    assert "All 18 required analytical tasks" in query_source
    assert "-- 18." in query_source
    assert "validate_read_only_query" in (ROOT / "scripts" / "sql_lab_runtime.py").read_text(encoding="utf-8")
