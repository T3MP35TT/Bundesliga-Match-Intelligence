"""MAIN PROJECT TEST SUITE: PostgreSQL integration smoke check."""
from __future__ import annotations

import os

import pytest
from sqlalchemy import create_engine, text


@pytest.mark.integration
def test_postgresql_connection_smoke():
    external_url = os.getenv("TEST_DATABASE_URL")
    use_project_database = os.getenv("RUN_DB_INTEGRATION") == "1"
    if not external_url and not use_project_database:
        pytest.skip("Set RUN_DB_INTEGRATION=1 or TEST_DATABASE_URL to run PostgreSQL test")

    if external_url:
        engine = create_engine(external_url, pool_pre_ping=True)
    else:
        from src.database.connection import get_engine
        engine = get_engine()

    try:
        with engine.connect() as connection:
            assert connection.execute(text("SELECT 1")).scalar_one() == 1
    finally:
        engine.dispose()
        if not external_url:
            get_engine.cache_clear()
