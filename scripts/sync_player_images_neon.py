"""One-shot GitHub Actions job: update current BL1/BL2 portraits in Neon Object Storage and Neon PostgreSQL."""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
IMAGE_DIR = ROOT / "images" / "players"
COLLECTOR_SCRIPT = ROOT / "scripts" / "collect_current_bundesliga_squads.py"
SCHEMA_FILE = ROOT / "sql" / "05_player_portraits.sql"

# These files are the resumable state required by the current-squad collector.
STATE_FILES = (
    "manifest.json",
    "current_league_teams_cache.json",
    "current_squad_cache.json",
    "squad_cache.json",
    "profile_search_cache.json",
    "daily_progress.json",
    "api_request_usage.json",
    "unmatched_current_teams.csv",
    "unmatched_current_squad_players.csv",
)


def required_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Required GitHub Actions secret/environment variable is missing: {name}")
    return value


def create_neon_storage_client():
    return boto3.client(
        "s3",
        endpoint_url=required_env("NEON_STORAGE_WRITE_ENDPOINT"),
        aws_access_key_id=required_env("NEON_STORAGE_WRITE_ACCESS_KEY_ID"),
        aws_secret_access_key=required_env("NEON_STORAGE_WRITE_SECRET_ACCESS_KEY"),
        region_name=required_env("NEON_STORAGE_WRITE_REGION"),
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            retries={"max_attempts": 4, "mode": "standard"},
        ),
    )


def bucket_name() -> str:
    return required_env("NEON_STORAGE_BUCKET")


def _is_missing_object(exc: ClientError) -> bool:
    code = str(exc.response.get("Error", {}).get("Code", ""))
    return code in {"404", "NoSuchKey", "NotFound"}


def download_state(s3, bucket: str) -> None:
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    for filename in STATE_FILES:
        destination = IMAGE_DIR / filename
        try:
            s3.download_file(bucket, f"_state/{filename}", str(destination))
            logging.info("Restored collector state: %s", filename)
        except ClientError as exc:
            if _is_missing_object(exc):
                continue
            raise


def load_manifest() -> dict[str, Any]:
    path = IMAGE_DIR / "manifest.json"
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        value = {}
    if not isinstance(value, dict):
        value = {}
    if not isinstance(value.get("players"), dict):
        value["players"] = {}
    return value


def download_existing_current_images(s3, bucket: str, manifest: dict[str, Any]) -> int:
    """Restore active cached PNGs so the collector never redownloads them unnecessarily."""
    ids = {str(value) for value in (manifest.get("current_roster_player_ids") or [])}
    for player_id, record in (manifest.get("players") or {}).items():
        if isinstance(record, dict) and record.get("current_squad_active") is True:
            ids.add(str(player_id))
    restored = 0
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    for player_id in sorted(ids):
        if not player_id.isdigit():
            continue
        destination = IMAGE_DIR / f"{player_id}.png"
        if destination.is_file() and destination.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"):
            continue
        try:
            s3.download_file(bucket, f"players/{player_id}.png", str(destination))
            if destination.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"):
                restored += 1
            else:
                destination.unlink(missing_ok=True)
        except ClientError as exc:
            if not _is_missing_object(exc):
                raise
    logging.info("Restored %s existing current-squad portraits from Neon Object Storage.", restored)
    return restored


def run_collector() -> int:
    if not os.getenv("API_FOOTBALL_KEY", "").strip():
        raise RuntimeError("API_FOOTBALL_KEY is missing; no image collection was attempted.")
    season = int(os.getenv("API_FOOTBALL_SEASON", "2026"))
    image_limit = min(100, max(0, int(os.getenv("API_FOOTBALL_IMAGES_PER_DAY", "100"))))
    api_budget = min(100, max(1, int(os.getenv("API_FOOTBALL_DAILY_API_BUDGET", "80"))))
    command = [
        sys.executable,
        str(COLLECTOR_SCRIPT),
        "--season", str(season),
        "--limit", str(image_limit),
        "--max-api-requests", str(api_budget),
    ]
    logging.info(
        "Running one-shot BL1 + BL2 current-squad collection for season %s; image limit=%s, API request budget=%s.",
        season, image_limit, api_budget,
    )
    result = subprocess.run(command, cwd=ROOT, check=False)
    if result.returncode not in {0, 4, 5}:
        raise RuntimeError(f"Current-squad collector failed with exit code {result.returncode}.")
    if result.returncode == 4:
        logging.warning("API request budget reached. State will be saved and the remaining work can resume tomorrow.")
    elif result.returncode == 5:
        logging.warning("Some clubs remain unmapped. Existing current records are retained; inspect the unmatched-team report.")
    return result.returncode


def current_portrait_records(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    players = manifest.get("players") or {}
    ids = {str(value) for value in (manifest.get("current_roster_player_ids") or [])}
    if not ids:
        ids = {
            str(player_id)
            for player_id, record in players.items()
            if isinstance(record, dict) and record.get("current_squad_active") is True
        }

    rows: list[dict[str, Any]] = []
    for player_id in sorted(ids):
        if not player_id.isdigit():
            continue
        record = players.get(player_id)
        if not isinstance(record, dict) or record.get("status") != "downloaded":
            continue
        image_path = IMAGE_DIR / f"{player_id}.png"
        if not image_path.is_file() or not image_path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"):
            continue
        aliases = []
        for alias in record.get("directory_matches") or []:
            if not isinstance(alias, dict):
                continue
            league = str(alias.get("league_shortcut") or "").casefold()
            try:
                season = int(alias.get("season_start_year", 0))
                team_id = int(alias.get("team_id"))
            except (TypeError, ValueError):
                continue
            player_alias = str(alias.get("player_name") or record.get("player_name") or "").strip()
            team_name = str(alias.get("team_name") or "").strip()
            if league not in {"bl1", "bl2"} or season != 2026 or not player_alias or not team_name:
                continue
            aliases.append({
                "player_id": int(player_id),
                "player_name": player_alias,
                "team_name": team_name,
                "team_id": team_id,
                "league_shortcut": league,
                "season_start_year": season,
                "roster_source": str(alias.get("roster_source") or "API-Football players/squads"),
            })
        if not aliases:
            continue
        rows.append({
            "player_id": int(player_id),
            "player_name": str(record.get("player_name") or aliases[0]["player_name"]),
            "object_key": f"players/{player_id}.png",
            "provider": str(record.get("provider") or "API-Football"),
            "source_url": str(record.get("source_url") or "https://www.api-football.com/documentation-v3"),
            "terms_url": str(record.get("terms_url") or "https://www.api-football.com/terms"),
            "aliases": aliases,
            "local_path": image_path,
        })
    return rows


def upload_state_and_images(s3, bucket: str, manifest: dict[str, Any], rows: list[dict[str, Any]]) -> None:
    # Upload image bytes before publishing metadata that points to those objects.
    for row in rows:
        s3.upload_file(
            str(row["local_path"]), bucket, row["object_key"],
            ExtraArgs={"ContentType": "image/png", "CacheControl": "private, max-age=86400"},
        )
    for filename in STATE_FILES:
        path = IMAGE_DIR / filename
        if path.is_file():
            s3.upload_file(str(path), bucket, f"_state/{filename}")
    logging.info("Saved collector state and %s current-squad PNG files to private Neon Object Storage.", len(rows))


def sync_neon(rows: list[dict[str, Any]], *, complete_roster: bool) -> None:
    database_url = required_env("NEON_DATABASE_URL")
    parsed = make_url(database_url)
    if not parsed.host or ".neon.tech" not in parsed.host:
        raise RuntimeError("NEON_DATABASE_URL must point to the project's Neon PostgreSQL database.")
    if "-pooler." in parsed.host:
        raise RuntimeError("Use Neon’s direct (non-pooler) connection string for the scheduled metadata writer.")

    engine = create_engine(database_url, pool_pre_ping=True, future=True, pool_size=1, max_overflow=1)
    try:
        schema_sql = SCHEMA_FILE.read_text(encoding="utf-8")
        with engine.begin() as connection:
            connection.exec_driver_sql(schema_sql)
            if complete_roster:
                connection.execute(text("DELETE FROM player_portrait_alias"))
                connection.execute(text("UPDATE player_portrait SET is_current = FALSE, updated_at = now()"))

            for row in rows:
                portrait_params = {
                    key: row[key]
                    for key in ("player_id", "player_name", "object_key", "provider", "source_url", "terms_url")
                }
                connection.execute(text(
                    """
                    INSERT INTO player_portrait
                        (player_id, player_name, object_key, provider, source_url, terms_url, is_current, updated_at)
                    VALUES
                        (:player_id, :player_name, :object_key, :provider, :source_url, :terms_url, TRUE, now())
                    ON CONFLICT (player_id) DO UPDATE SET
                        player_name = EXCLUDED.player_name,
                        object_key = EXCLUDED.object_key,
                        provider = EXCLUDED.provider,
                        source_url = EXCLUDED.source_url,
                        terms_url = EXCLUDED.terms_url,
                        is_current = TRUE,
                        updated_at = now()
                    """), portrait_params)
                connection.execute(
                    text("DELETE FROM player_portrait_alias WHERE player_id = :player_id"),
                    {"player_id": row["player_id"]},
                )
                for alias in row["aliases"]:
                    connection.execute(text(
                        """
                        INSERT INTO player_portrait_alias
                            (player_id, player_name, team_name, team_id, league_shortcut, season_start_year, roster_source)
                        VALUES
                            (:player_id, :player_name, :team_name, :team_id, :league_shortcut, :season_start_year, :roster_source)
                        ON CONFLICT DO NOTHING
                        """), alias)
        logging.info(
            "Neon portrait metadata updated: %s player portraits; complete_roster_verified=%s.",
            len(rows), complete_roster,
        )
    finally:
        engine.dispose()


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        force=True,
    )
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    s3 = create_neon_storage_client()
    bucket = bucket_name()
    download_state(s3, bucket)
    previous_manifest = load_manifest()
    download_existing_current_images(s3, bucket, previous_manifest)

    collector_code = run_collector()
    manifest = load_manifest()
    rows = current_portrait_records(manifest)
    upload_state_and_images(s3, bucket, manifest, rows)

    progress_path = IMAGE_DIR / "daily_progress.json"
    try:
        progress = json.loads(progress_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        progress = {}
    complete_roster = bool(progress.get("complete_current_roster_verified"))
    sync_neon(rows, complete_roster=complete_roster)

    logging.info(
        "Player-photo sync finished. API collector code=%s; image records=%s; full roster verified=%s.",
        collector_code, len(rows), complete_roster,
    )

    # State, partial portraits and metadata have already been saved above. Do not
    # report a green GitHub Actions run when collection stopped at the API quota,
    # team mapping is incomplete, or no usable portraits were uploaded. The next
    # scheduled run can resume safely from the persisted Neon state.
    if collector_code != 0 or not complete_roster or not rows:
        logging.error(
            "Photo sync is incomplete (collector_code=%s, complete_roster=%s, image_records=%s). "
            "Progress was saved to Neon; retry on the next UTC day.",
            collector_code, complete_roster, len(rows),
        )
        return 1
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (BotoCoreError, ClientError, RuntimeError, ValueError) as exc:
        logging.exception("Player-photo cloud sync failed: %s", exc)
        raise SystemExit(1)
