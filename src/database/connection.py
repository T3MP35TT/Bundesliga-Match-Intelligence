"""Database engine and connection helpers."""
from __future__ import annotations
from functools import lru_cache
from sqlalchemy import create_engine, text
from src.config import DATABASE_URL


@lru_cache(maxsize=1)
def get_engine():
    return create_engine(DATABASE_URL, pool_pre_ping=True, future=True)


def execute_schema(engine=None) -> None:
    """Apply the idempotent schema and all analytical indexes in one transaction."""
    from pathlib import Path
    sql_dir = Path(__file__).resolve().parents[2] / "sql"
    with (engine or get_engine()).begin() as conn:
        # psycopg2 accepts each PostgreSQL DDL file as a multi-statement command.
        for filename in ("01_schema.sql", "02_indexes.sql", "04_api_enrichment.sql"):
            sql = (sql_dir / filename).read_text(encoding="utf-8")
            conn.exec_driver_sql(sql)


def healthcheck(engine=None) -> bool:
    with (engine or get_engine()).connect() as conn:
        return conn.execute(text("SELECT 1")).scalar_one() == 1
