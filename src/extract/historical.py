"""Historical and incremental raw-data collection."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.config import LEAGUES, RAW_DIR, SEASONS
from src.extract.client import OpenLigaDBClient


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)


def collect_full(client: OpenLigaDBClient, leagues: dict[str, dict] | None = None, seasons=SEASONS, force: bool = False, include_reference_endpoints: bool = False) -> dict[str, int]:
    """Download each season once; persist immediately so an interrupted run can resume."""
    stats = {"matches_downloaded": 0, "tables_downloaded": 0, "reference_files_downloaded": 0, "skipped": 0}
    leagues = leagues or LEAGUES
    for league in leagues:
        for season in seasons:
            match_file = RAW_DIR / f"{league}_{season}.json"
            table_file = RAW_DIR / f"{league}_{season}_official_table.json"
            if not match_file.exists() or force:
                matches = client.fetch_season(league, season, refresh=force)
                _write_json(match_file, matches or [])
                stats["matches_downloaded"] += 1
            else:
                stats["skipped"] += 1
            if include_reference_endpoints:
                for endpoint, method in (("available_teams.json", client.fetch_available_teams), ("goal_getters.json", client.fetch_goal_getters)):
                    target = RAW_DIR / league / str(season) / endpoint
                    if not target.exists() or force:
                        payload = method(league, season, refresh=force)
                        _write_json(target, payload or [])
                        stats["reference_files_downloaded"] += 1
            if not table_file.exists() or force:
                table = client.fetch_official_table(league, season, refresh=force)
                _write_json(table_file, table or [])
                stats["tables_downloaded"] += 1
    _write_json(RAW_DIR / "collection_manifest.json", {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "leagues": list(leagues), "seasons": list(seasons), "stats": stats,
    })
    return stats


def collect_incremental(client: OpenLigaDBClient, leagues: dict[str, dict] | None = None, seasons=SEASONS) -> dict[str, int]:
    """Check matchday change watermarks; retrieve only matchdays whose watermark changed."""
    from src.transform.parser import matchday_id
    stats = {"matchdays_checked": 0, "matchdays_updated": 0, "tables_updated": 0}
    leagues = leagues or LEAGUES
    for league in leagues:
        for season in seasons:
            match_file = RAW_DIR / f"{league}_{season}.json"
            table_file = RAW_DIR / f"{league}_{season}_official_table.json"
            if not match_file.exists():
                continue
            matches = json.loads(match_file.read_text(encoding="utf-8"))
            # The brief explicitly says to skip finished historical seasons.
            # Only seasons containing unfinished fixtures are polled in incremental mode.
            if matches and all(bool(m.get("matchIsFinished")) for m in matches):
                continue
            # The entire season is still active. Check every matchday watermark:
            # a completed matchday can receive a corrected result after its final
            # fixture, so filtering only unfinished groups would miss corrections.
            groups = sorted({matchday_id(match) for match in matches if matchday_id(match) is not None})
            changed = False
            for group_id in groups:
                stats["matchdays_checked"] += 1
                previous = max((m.get("lastUpdateDateTime") or "" for m in matches if matchday_id(m) == group_id), default="")
                watermark = client.fetch_last_change(league, season, group_id, refresh=True)
                if isinstance(watermark, dict):
                    watermark = watermark.get("lastChangeDateTime") or watermark.get("lastUpdateDateTime") or watermark.get("lastChangeDate")
                watermark_text = str(watermark or "")
                if watermark_text and watermark_text > previous:
                    updated = client.fetch_matchday(league, season, group_id, refresh=True) or []
                    ids = {int(m.get("matchID", -1)) for m in updated if m.get("matchID") is not None}
                    matches = [m for m in matches if int(m.get("matchID", -2)) not in ids] + updated
                    stats["matchdays_updated"] += 1
                    changed = True
            if changed:
                _write_json(match_file, matches)
                table = client.fetch_official_table(league, season, refresh=True)
                _write_json(table_file, table or [])
                stats["tables_updated"] += 1
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="OpenLigaDB raw data extraction")
    parser.add_argument("--mode", choices=["full", "incremental"], default="full")
    parser.add_argument("--force", action="store_true", help="Refresh cached full-season responses")
    parser.add_argument("--include-reference-endpoints", action="store_true", help="Also collect getavailableteams and getgoalgetters (adds API calls)")
    args = parser.parse_args()
    client = OpenLigaDBClient()
    result = collect_full(client, force=args.force, include_reference_endpoints=args.include_reference_endpoints) if args.mode == "full" else collect_incremental(client)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
