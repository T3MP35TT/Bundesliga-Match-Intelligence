from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pandas as pd
import pytest

from scripts.sql_lab_runtime import (
    build_column_profile,
    execute_read_only_query,
    explain_read_only_query,
    split_sql_statements,
    validate_read_only_query,
)


def test_allows_select_and_trailing_semicolon():
    assert validate_read_only_query("SELECT 1 AS value;") == "SELECT 1 AS value"


def test_allows_read_only_cte():
    query = "WITH totals AS (SELECT 1 AS n) SELECT n FROM totals"
    assert validate_read_only_query(query) == query


def test_semicolon_inside_string_is_not_split():
    query = "SELECT 'home; draw; away' AS label;"
    assert split_sql_statements(query) == ["SELECT 'home; draw; away' AS label"]
    assert validate_read_only_query(query).startswith("SELECT")


def test_semicolon_inside_comments_is_not_split():
    query = "SELECT 1 /* note; still one query */ AS value; -- trailing; comment"
    assert len(split_sql_statements(query)) == 1
    assert validate_read_only_query(query).startswith("SELECT")


def test_rejects_multiple_statements():
    with pytest.raises(ValueError, match="one SQL statement"):
        validate_read_only_query("SELECT 1; SELECT 2")


@pytest.mark.parametrize("query", [
    "DELETE FROM fact_match",
    "WITH removed AS (DELETE FROM fact_match RETURNING *) SELECT * FROM removed",
    "SELECT 1; DROP TABLE fact_match",
    "CREATE TABLE x (id int)",
    "SELECT * INTO TEMP TABLE x FROM fact_match",
    "SELECT * FROM fact_match FOR UPDATE",
    "SELECT pg_sleep(10)",
    "SELECT nextval('seq_id')",
    "SELECT pg_read_file('/etc/passwd')",
    "SET statement_timeout = '0'",
])
def test_rejects_mutating_or_dangerous_queries(query):
    with pytest.raises(ValueError):
        validate_read_only_query(query)


def test_does_not_reject_dml_words_inside_literals_or_comments():
    query = "SELECT 'delete from fact_match' AS example -- DROP TABLE x"
    assert validate_read_only_query(query).startswith("SELECT")


def test_build_column_profile_reports_nulls_and_distinct_values():
    frame = pd.DataFrame({"club": ["Bayern", "Bayern", None], "points": [3, 1, 1]})
    profile = build_column_profile(frame)
    assert list(profile["Column"]) == ["club", "points"]
    assert int(profile.loc[0, "Nulls"]) == 1
    assert int(profile.loc[0, "Distinct"]) == 1
    assert float(profile.loc[0, "Null %"]) == pytest.approx(33.33)


class _FakeResult:
    def __init__(self, columns, rows):
        self._columns = columns
        self._rows = list(rows)
        self.closed = False

    def keys(self):
        return self._columns

    def fetchmany(self, count):
        result = self._rows[:count]
        self._rows = self._rows[count:]
        return result

    def close(self):
        self.closed = True


class _FakeTransaction:
    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class _FakeConnection:
    def __init__(self):
        self.statements = []
        self.result = _FakeResult(["team", "points"], [("A", 3), ("B", 2), ("C", 1)])

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def begin(self):
        return _FakeTransaction()

    def execute(self, statement):
        sql = str(statement)
        self.statements.append(sql)
        if sql.startswith("EXPLAIN"):
            return _FakeResult(["QUERY PLAN"], [("Seq Scan on fact_match",), ("  Filter: is_finished",)])
        return self.result

    def execution_options(self, **_):
        return self


class _FakeEngine:
    def __init__(self):
        self.connection = _FakeConnection()

    def connect(self):
        return self.connection


def test_runner_enforces_read_only_and_caps_result_rows():
    engine = _FakeEngine()
    result = execute_read_only_query(engine, "SELECT team, points FROM sample", max_rows=2)
    assert list(result["frame"]["team"]) == ["A", "B"]
    assert result["rows_returned"] == 2
    assert result["truncated"] is True
    assert "SET TRANSACTION READ ONLY" in engine.connection.statements[0]
    assert any("statement_timeout" in statement for statement in engine.connection.statements)


def test_explain_uses_non_analyze_plan_in_read_only_transaction():
    engine = _FakeEngine()
    result = explain_read_only_query(engine, "SELECT * FROM fact_match")
    assert "Seq Scan" in result["plan"]
    assert all("ANALYZE" not in statement.upper() for statement in engine.connection.statements)
    assert "SET TRANSACTION READ ONLY" in engine.connection.statements[0]


def test_rejects_transaction_control_and_explain_analyze():
    for query in ["COMMIT", "ROLLBACK", "EXPLAIN ANALYZE SELECT 1", "SELECT 1 FOR SHARE"]:
        with pytest.raises(ValueError):
            validate_read_only_query(query)


def test_sql_lab_page_exposes_studio_schema_and_history_workspaces():
    page = (Path(__file__).resolve().parents[2] / "analysis_pages" / "12_SQL_Lab.py").read_text(encoding="utf-8")
    assert "Exercise Studio" in page
    assert "Database Explorer" in page
    assert "Query History & Performance" in page
    assert "Preview first 50 rows" in page
    assert ".download_button(" in page
    assert '"↓ CSV"' in page
    assert 'file_name=f"sql_exercise_' in page
