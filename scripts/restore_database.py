"""Restore a PostgreSQL custom-format dump into the Docker Compose database."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def _env_value(name: str, default: str) -> str:
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env", override=False)
    except ImportError:
        pass
    return os.getenv(name, default)


def _run(args: list[str]) -> str:
    completed = subprocess.run(args, cwd=ROOT, text=True, capture_output=True)
    if completed.returncode:
        raise RuntimeError(
            f"Command failed ({completed.returncode}): {' '.join(args)}\n"
            f"{completed.stdout}\n{completed.stderr}"
        )
    return completed.stdout.strip()


def restore_database(dump_path: Path) -> None:
    dump_path = Path(dump_path).resolve()
    if not dump_path.is_file() or dump_path.read_bytes()[:5] != b"PGDMP":
        raise ValueError(f"Not a PostgreSQL custom-format dump: {dump_path}")
    user = _env_value("POSTGRES_USER", "analyst")
    database = _env_value("POSTGRES_DB", "capstone")
    container_id = _run(["docker", "compose", "ps", "-q", "db"]).strip()
    if not container_id:
        raise RuntimeError("PostgreSQL service is not running. Start it with: docker compose up -d db")
    container_file = "/tmp/capstone_restore.dump"
    _run(["docker", "cp", str(dump_path), f"{container_id}:{container_file}"])
    try:
        _run([
            "docker", "compose", "exec", "-T", "db", "pg_restore",
            "--username", user, "--dbname", database,
            "--clean", "--if-exists", "--no-owner", "--no-privileges",
            "--exit-on-error", "--single-transaction", container_file,
        ])
    finally:
        subprocess.run(
            ["docker", "compose", "exec", "-T", "db", "rm", "-f", container_file],
            cwd=ROOT, text=True, capture_output=True, check=False,
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Restore PostgreSQL from a submission dump")
    parser.add_argument("dump", nargs="?", type=Path, default=Path("database/capstone_submission.dump"))
    args = parser.parse_args()
    restore_database(args.dump)
    print("PostgreSQL database restore completed.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
