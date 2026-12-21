"""ETL run logging helpers."""
from __future__ import annotations
from sqlalchemy import text


def start_step(engine, step: str) -> int:
    with engine.begin() as conn:
        return int(conn.execute(text("""
            INSERT INTO etl_run_log(pipeline_step,status) VALUES (:step,'RUNNING') RETURNING run_id
        """), {"step": step}).scalar_one())


def finish_step(engine, run_id: int, status: str, rows_extracted: int = 0, rows_loaded: int = 0, error: str | None = None, watermark: str | None = None) -> None:
    with engine.begin() as conn:
        conn.execute(text("""
            UPDATE etl_run_log SET finished_at=now(),status=:status,rows_extracted=:extracted,
            rows_loaded=:loaded,error_message=:error,watermark=:watermark WHERE run_id=:run_id
        """), {"status": status, "extracted": rows_extracted, "loaded": rows_loaded,
              "error": error, "watermark": watermark, "run_id": run_id})
