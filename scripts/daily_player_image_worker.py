"""Run a resumable image batch for current registered BL1/BL2 squads only."""
from __future__ import annotations

import logging
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COLLECTOR = ROOT / "scripts" / "collect_current_bundesliga_squads.py"
LOG_PATH = ROOT / "reports" / "player_image_worker.log"


def utc_day(now: datetime | None = None) -> str:
    return (now or datetime.now(timezone.utc)).astimezone(timezone.utc).date().isoformat()


def seconds_until_next_utc_day(now: datetime | None = None) -> int:
    current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    tomorrow = (current + timedelta(days=1)).replace(hour=0, minute=0, second=5, microsecond=0)
    return max(1, int((tomorrow - current).total_seconds()))


def configure_logging() -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        handlers=[logging.StreamHandler(), logging.FileHandler(LOG_PATH, encoding="utf-8")],
        force=True,
    )


def run_daily_batch() -> int:
    if not os.getenv("API_FOOTBALL_KEY", "").strip():
        logging.error("API_FOOTBALL_KEY is missing. Add it to .env, then recreate the collector service.")
        return 2
    limit = min(100, max(0, int(os.getenv("API_FOOTBALL_IMAGES_PER_DAY", "100"))))
    budget = min(100, max(1, int(os.getenv("API_FOOTBALL_DAILY_API_BUDGET", "80"))))
    season = int(os.getenv("API_FOOTBALL_SEASON", "2026"))
    logging.info(
        "Starting CURRENT-SQUADS-ONLY collection: BL1 + BL2, season=%s (2026/27), max_images=%s, max_API_requests=%s.",
        season, limit, budget,
    )
    command = [
        sys.executable, str(COLLECTOR),
        "--season", str(season),
        "--limit", str(limit),
        "--max-api-requests", str(budget),
    ]
    result = subprocess.run(command, cwd=ROOT, check=False)
    if result.returncode in {0, 4, 5}:
        if result.returncode == 4:
            logging.info("Daily API quota reached; saved current squad data will resume next UTC day.")
        elif result.returncode == 5:
            logging.warning("Some current club IDs could not be matched. See images/players/unmatched_current_teams.csv; the worker will not repeat the same lookups until the next UTC day.")
        else:
            logging.info("Current BL1/BL2 squad image batch completed for today.")
    else:
        logging.error("Current squad image collector exited with code %s; it will retry later.", result.returncode)
    return result.returncode


def main() -> int:
    configure_logging()
    if os.getenv("API_FOOTBALL_IMAGE_COLLECTION_ENABLED", "true").strip().lower() not in {"1", "true", "yes", "on"}:
        logging.info("API-Football image collection is disabled by configuration; worker is exiting cleanly.")
        return 0

    logging.info("Current-squad-only API-Football image worker started for BL1 + BL2 (2026/27).")
    last_attempted_day: str | None = None
    retry_after = 0.0
    retry_seconds = max(300, int(os.getenv("API_FOOTBALL_IMAGE_RETRY_SECONDS", "1800")))
    while True:
        today = utc_day()
        now = time.monotonic()
        if last_attempted_day != today and now >= retry_after:
            result = run_daily_batch()
            if result in {0, 4, 5}:
                last_attempted_day = today
                retry_after = 0.0
            else:
                retry_after = time.monotonic() + retry_seconds
        if last_attempted_day == utc_day():
            sleep_for = min(60, seconds_until_next_utc_day())
        else:
            sleep_for = min(60, max(5, int(retry_after - time.monotonic())) if retry_after else 60)
        time.sleep(sleep_for)


if __name__ == "__main__":
    raise SystemExit(main())
