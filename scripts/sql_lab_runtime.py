"""Safe, bounded SQL execution helpers for the interactive SQL Lab.

Only one read-only SELECT/CTE statement is accepted. PostgreSQL independently
reinforces this through a read-only transaction and short statement/lock timeouts.
"""
from __future__ import annotations

import re
import time
from typing import Any

import pandas as pd
from sqlalchemy import text

DEFAULT_TIMEOUT_SECONDS = 30
DEFAULT_MAX_ROWS = 5_000
MAX_PLAN_LINES = 250

_FORBIDDEN_KEYWORDS = re.compile(
    r"\b(?:INSERT|UPDATE|DELETE|MERGE|UPSERT|CREATE|ALTER|DROP|TRUNCATE|"
    r"GRANT|REVOKE|COMMENT|COPY|CALL|DO|VACUUM|ANALYZE|REFRESH|REINDEX|"
    r"CLUSTER|SET|RESET|DISCARD|LOCK|PREPARE|EXECUTE|DEALLOCATE|DECLARE|"
    r"FETCH|MOVE|CLOSE|BEGIN|COMMIT|ROLLBACK|SAVEPOINT|RELEASE|LISTEN|"
    r"UNLISTEN|NOTIFY)\b",
    re.IGNORECASE,
)
_FORBIDDEN_FUNCTIONS = re.compile(
    r"\b(?:pg_sleep|pg_read_file|pg_read_binary_file|pg_ls_dir|pg_stat_file|"
    r"pg_terminate_backend|pg_cancel_backend|pg_reload_conf|pg_create_restore_point|"
    r"pg_switch_wal|pg_sleep(?:_for|_until)?|dblink(?:_[a-z]+)?|"
    r"lo_(?:import|export|create|creat|put|unlink|truncate|from_bytea)|"
    r"nextval|setval|pg_advisory_(?:lock|unlock|unlock_all|xact_lock|xact_lock_shared)|"
    r"pg_try_advisory_(?:lock|xact_lock)|pg_notify|set_config)\s*\(",
    re.IGNORECASE,
)
_LOCKING_CLAUSE = re.compile(
    r"\bFOR\s+(?:NO\s+KEY\s+UPDATE|KEY\s+SHARE|UPDATE|SHARE)\b",
    re.IGNORECASE,
)
_SELECT_INTO = re.compile(r"\bINTO\s+(?:TEMP(?:ORARY)?\s+|UNLOGGED\s+)?[A-Z_\"]", re.IGNORECASE)


def split_sql_statements(source: str) -> list[str]:
    """Split at semicolons outside comments, strings, quoted identifiers and dollar blocks."""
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
                if ch == "\n":
                    current.append("\n")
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


def _mask_comments_and_literals(sql: str) -> str:
    """Replace comments and literal contents with spaces, preserving SQL keywords."""
    chars = list(sql)
    i = 0
    quote: str | None = None
    dollar_tag: str | None = None
    line_comment = False
    block_depth = 0

    def blank(start: int, end: int) -> None:
        for pos in range(start, end):
            if chars[pos] != "\n":
                chars[pos] = " "

    while i < len(sql):
        ch = sql[i]
        nxt = sql[i + 1] if i + 1 < len(sql) else ""
        if line_comment:
            if ch == "\n":
                line_comment = False
            else:
                blank(i, i + 1)
            i += 1
            continue
        if block_depth:
            if ch == "/" and nxt == "*":
                blank(i, i + 2)
                block_depth += 1
                i += 2
            elif ch == "*" and nxt == "/":
                blank(i, i + 2)
                block_depth -= 1
                i += 2
            else:
                blank(i, i + 1)
                i += 1
            continue
        if dollar_tag:
            if sql.startswith(dollar_tag, i):
                end = i + len(dollar_tag)
                blank(i, end)
                i = end
                dollar_tag = None
            else:
                blank(i, i + 1)
                i += 1
            continue
        if quote:
            blank(i, i + 1)
            if ch == quote:
                if i + 1 < len(sql) and sql[i + 1] == quote:
                    blank(i + 1, i + 2)
                    i += 2
                    continue
                quote = None
            elif ch == "\\" and quote == "'" and i + 1 < len(sql):
                blank(i + 1, i + 2)
                i += 2
                continue
            i += 1
            continue
        if ch == "-" and nxt == "-":
            blank(i, i + 2)
            line_comment = True
            i += 2
            continue
        if ch == "/" and nxt == "*":
            blank(i, i + 2)
            block_depth = 1
            i += 2
            continue
        if ch in ("'", '"'):
            quote = ch
            blank(i, i + 1)
            i += 1
            continue
        if ch == "$":
            match = re.match(r"\$[A-Za-z_][A-Za-z_0-9]*\$|\$\$", sql[i:])
            if match:
                dollar_tag = match.group(0)
                end = i + len(dollar_tag)
                blank(i, end)
                i = end
                continue
        i += 1
    return "".join(chars)


def validate_read_only_query(sql: str) -> str:
    """Return one normalized SELECT/CTE query or raise ValueError with a safe explanation."""
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("Enter a SQL query before running it.")

    statements = split_sql_statements(sql)
    if len(statements) != 1:
        raise ValueError("Run one SQL statement at a time. Multiple statements are blocked.")

    query = statements[0].strip()
    masked = _mask_comments_and_literals(query)
    first_keyword = re.match(r"\s*(SELECT|WITH)\b", masked, re.IGNORECASE)
    if not first_keyword:
        raise ValueError("Only SELECT statements and read-only WITH queries are allowed.")
    if _FORBIDDEN_KEYWORDS.search(masked):
        raise ValueError("This query contains a write, schema, session or administrative command that SQL Lab blocks.")
    if _FORBIDDEN_FUNCTIONS.search(masked):
        raise ValueError("This query calls a function that SQL Lab blocks for safety.")
    if _LOCKING_CLAUSE.search(masked):
        raise ValueError("Row-locking clauses are not allowed in the read-only SQL Lab.")
    if _SELECT_INTO.search(masked):
        raise ValueError("SELECT INTO is not allowed. SQL Lab does not create tables or files.")
    return query


def _open_read_only_connection(engine: Any, timeout_seconds: int):
    """Context-manager helper is intentionally kept private for the runner functions."""
    if not isinstance(timeout_seconds, int) or not 1 <= timeout_seconds <= 60:
        raise ValueError("Query timeout must be between 1 and 60 seconds.")
    conn = engine.connect()
    return conn


def execute_read_only_query(
    engine: Any,
    sql: str,
    *,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    max_rows: int = DEFAULT_MAX_ROWS,
) -> dict[str, Any]:
    """Execute one bounded SELECT in a read-only transaction and return a DataFrame."""
    query = validate_read_only_query(sql)
    if not isinstance(max_rows, int) or not 1 <= max_rows <= 20_000:
        raise ValueError("The result row limit must be between 1 and 20,000.")

    started = time.perf_counter()
    with _open_read_only_connection(engine, timeout_seconds) as conn:
        with conn.begin():
            # This must be the first statement in the transaction. PostgreSQL enforces it.
            conn.execute(text("SET TRANSACTION READ ONLY"))
            conn.execute(text(f"SET LOCAL statement_timeout = '{timeout_seconds}s'"))
            conn.execute(text("SET LOCAL lock_timeout = '3s'"))
            streaming_conn = conn.execution_options(stream_results=True, max_row_buffer=500)
            result = streaming_conn.execute(text(query))
            columns = list(result.keys())
            rows = result.fetchmany(max_rows + 1)
            result.close()

    truncated = len(rows) > max_rows
    visible_rows = rows[:max_rows]
    frame = pd.DataFrame(visible_rows, columns=columns)
    elapsed = time.perf_counter() - started
    return {
        "frame": frame,
        "rows_returned": len(visible_rows),
        "columns_returned": len(columns),
        "truncated": truncated,
        "row_limit": max_rows,
        "elapsed_seconds": elapsed,
        "query": query,
    }


def explain_read_only_query(
    engine: Any,
    sql: str,
    *,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Return a non-executing PostgreSQL EXPLAIN plan; ANALYZE is deliberately omitted."""
    query = validate_read_only_query(sql)
    started = time.perf_counter()
    with _open_read_only_connection(engine, timeout_seconds) as conn:
        with conn.begin():
            conn.execute(text("SET TRANSACTION READ ONLY"))
            conn.execute(text(f"SET LOCAL statement_timeout = '{timeout_seconds}s'"))
            conn.execute(text("SET LOCAL lock_timeout = '3s'"))
            result = conn.execute(text(f"EXPLAIN (FORMAT TEXT, COSTS TRUE) {query}"))
            lines = [str(row[0]) for row in result.fetchmany(MAX_PLAN_LINES + 1)]
            result.close()
    return {
        "plan": "\n".join(lines[:MAX_PLAN_LINES]),
        "truncated": len(lines) > MAX_PLAN_LINES,
        "elapsed_seconds": time.perf_counter() - started,
    }


def build_column_profile(frame: pd.DataFrame) -> pd.DataFrame:
    """Create a compact, per-column quality profile for a query result."""
    records = []
    total = len(frame)
    for index, name in enumerate(frame.columns):
        series = frame.iloc[:, index]
        non_null = series.dropna()
        records.append({
            "Column": str(name),
            "Type": str(series.dtype),
            "Rows": total,
            "Nulls": int(series.isna().sum()),
            "Null %": round(float(series.isna().mean() * 100), 2) if total else 0.0,
            "Distinct": int(series.nunique(dropna=True)),
        })
    return pd.DataFrame(records)
