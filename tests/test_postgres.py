"""Read-only PostgreSQL integration smoke check for the project schema."""
from __future__ import annotations

import os

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError


@pytest.mark.integration
def test_postgresql_connection_and_core_schema():
    """Use TEST_DATABASE_URL or the project .env; skip only when DB is offline."""
    external_url = os.getenv("TEST_DATABASE_URL")
    project_engine = None
    try:
        if external_url:
            engine = create_engine(external_url, pool_pre_ping=True)
        else:
            from src.database.connection import get_engine
            project_engine = get_engine
            engine = get_engine()
    except ModuleNotFoundError as exc:
        if exc.name == "psycopg2":
            pytest.skip("PostgreSQL driver is not installed; install requirements.txt to run integration checks")
        raise

    try:
        with engine.connect() as connection:
            assert connection.execute(text("SELECT 1")).scalar_one() == 1
            rows = connection.execute(text("""
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'public'
                  AND table_name IN ('fact_match', 'fact_goal', 'etl_run_log', 'dq_results')
            """)).scalars().all()
            assert {"fact_match", "fact_goal", "etl_run_log", "dq_results"} <= set(rows)
    except OperationalError as exc:
        message = str(exc).lower()
        offline_signals = ("connection refused", "could not connect", "connection timed out", "no route to host")
        if any(signal in message for signal in offline_signals):
            pytest.skip("PostgreSQL is not running; start Docker Compose to run this read-only integration check")
        raise
    finally:
        engine.dispose()
        if project_engine is not None:
            project_engine.cache_clear()
