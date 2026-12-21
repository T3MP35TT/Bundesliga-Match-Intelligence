"""Long-running Docker worker: collect a resumable player-image batch on startup and daily.

The worker uses UTC days, a persistent manifest/progress file in /app/images/players,
and the collector's own daily request/image caps. It is a separate Compose service,
so dashboard startup and player-image collection do not block one another.
"""
from __future__ import annotations

import logging
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COLLECTOR = ROOT / "scripts" / "download_api_football_player_images.py"
LOG_PATH = ROOT / "reports" / "player_image_worker.log"


def utc_day(now: datetime | None = None) -> str:
    return (now or datetime.now(timezone.utc)).astimezone(timezone.utc).date().isoformat()


def should_run_for_day(last_completed_day: str | None, today: str) -> bool:
    return last_completed_day != today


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
        logging.error("API_FOOTBALL_KEY is missing. Add it to the project .env file, then recreate the player-image-collector service.")
        return 2

    limit = min(100, max(0, int(os.getenv("API_FOOTBALL_IMAGES_PER_DAY", "100"))))
    api_budget = min(100, max(1, int(os.getenv("API_FOOTBALL_DAILY_API_BUDGET", "80"))))
    season = os.getenv("API_FOOTBALL_SEASON", "2026").strip()
    league = os.getenv("API_FOOTBALL_LEAGUE_SHORTCUT", "bl1").strip()
    logging.info(
        "Starting daily player-image collection: league=%s source_directory_season=%s max_images=%s max_API_requests=%s",
        league, season, limit, api_budget,
    )
    command = [
        sys.executable, str(COLLECTOR),
        "--league", league,
        "--season", season,
        "--limit", str(limit),
        "--max-api-requests", str(api_budget),
    ]
    result = subprocess.run(command, cwd=ROOT, check=False)
    if result.returncode == 0:
        logging.info("Daily player-image batch completed successfully.")
    elif result.returncode == 4:
        logging.warning("Daily API request safety budget reached; the partial roster/image queue will resume on the next UTC day.")
    else:
        logging.error("Player-image collector exited with code %s; it will retry later.", result.returncode)
    return result.returncode


def main() -> int:
    configure_logging()
    if os.getenv("API_FOOTBALL_IMAGE_COLLECTION_ENABLED", "true").strip().lower() not in {"1", "true", "yes", "on"}:
        logging.info("API-Football image collection is disabled by configuration; worker is exiting cleanly.")
        return 0

    logging.info("API-Football daily player-image worker started. It runs now and at each new UTC day while Docker is running.")
    last_completed_day: str | None = None
    retry_after = 0.0
    retry_seconds = max(300, int(os.getenv("API_FOOTBALL_IMAGE_RETRY_SECONDS", "1800")))

    while True:
        today = utc_day()
        now = time.monotonic()
        if should_run_for_day(last_completed_day, today) and now >= retry_after:
            result = run_daily_batch()
            if result in {0, 4}:
                last_completed_day = today
                retry_after = 0.0
            else:
                retry_after = time.monotonic() + retry_seconds
        if last_completed_day == utc_day():
            sleep_for = min(60, seconds_until_next_utc_day())
        else:
            sleep_for = min(60, max(5, int(retry_after - time.monotonic())) if retry_after else 60)
        time.sleep(sleep_for)


if __name__ == "__main__":
    raise SystemExit(main())
