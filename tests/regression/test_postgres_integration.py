"""Live PostgreSQL smoke test, enabled by the final project installer."""
from __future__ import annotations

import os
import pytest
from sqlalchemy import create_engine, text


@pytest.mark.integration
def test_postgresql_connection_smoke():
    external_url = os.getenv("TEST_DATABASE_URL")
    run_project_db_test = os.getenv("RUN_DB_INTEGRATION") == "1"
    if not external_url and not run_project_db_test:
        pytest.skip("Set RUN_DB_INTEGRATION=1 or TEST_DATABASE_URL to run the PostgreSQL smoke test")

    if external_url:
        engine = create_engine(external_url, pool_pre_ping=True)
        dispose_project_engine = False
    else:
        from src.database.connection import get_engine
        engine = get_engine()
        dispose_project_engine = True

    try:
        with engine.connect() as conn:
            assert conn.execute(text("SELECT 1")).scalar_one() == 1
    finally:
        engine.dispose()
        if dispose_project_engine:
            get_engine.cache_clear()
