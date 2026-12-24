"""Export the running Docker PostgreSQL database as a portable custom-format dump."""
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


def export_database(output: Path) -> Path:
    user = _env_value("POSTGRES_USER", "analyst")
    database = _env_value("POSTGRES_DB", "capstone")
    container_id = _run(["docker", "compose", "ps", "-q", "db"]).strip()
    if not container_id:
        raise RuntimeError("PostgreSQL service is not running. Start it with: docker compose up -d db")
    container_file = "/tmp/capstone_submission.dump"
    _run(["docker", "compose", "exec", "-T", "db", "pg_dump", "-U", user,
          "-d", database, "-Fc", "-f", container_file])
    output = Path(output)
    if not output.is_absolute():
        output = ROOT / output
    output.parent.mkdir(parents=True, exist_ok=True)
    _run(["docker", "cp", f"{container_id}:{container_file}", str(output)])
    _run(["docker", "compose", "exec", "-T", "db", "rm", "-f", container_file])
    if not output.is_file() or output.stat().st_size < 5 or output.read_bytes()[:5] != b"PGDMP":
        raise RuntimeError(f"The exported file is not a valid PostgreSQL custom-format dump: {output}")
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description="Export PostgreSQL for capstone submission")
    parser.add_argument("--output", type=Path, default=Path("database/capstone_submission.dump"))
    args = parser.parse_args()
    result = export_database(args.output)
    print(f"Exported PostgreSQL dump: {result} ({result.stat().st_size:,} bytes)")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
