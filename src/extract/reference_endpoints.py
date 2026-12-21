"""Collect only season-scoped team and goal-getter references (no match reload)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.config import LEAGUES, RAW_DIR, SEASONS
from src.extract.client import OpenLigaDBClient


def _write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value or [], ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def collect_reference_endpoints(client: OpenLigaDBClient, *, force: bool = False,
                                raw_dir: Path = RAW_DIR) -> dict[str, int]:
    """Fetch only getavailableteams/getgoalgetters; existing files are cache hits."""
    counts = {"available_teams_downloaded": 0, "goal_getters_downloaded": 0,
              "files_skipped": 0, "seasons_seen": 0}
    for league in LEAGUES:
        for season in SEASONS:
            counts["seasons_seen"] += 1
            target_dir = Path(raw_dir) / league / str(season)
            for filename, key, method in (
                ("available_teams.json", "available_teams_downloaded", client.fetch_available_teams),
                ("goal_getters.json", "goal_getters_downloaded", client.fetch_goal_getters),
            ):
                target = target_dir / filename
                if target.exists() and not force:
                    counts["files_skipped"] += 1
                    continue
                payload = method(league, season, refresh=force)
                _write_json(target, payload)
                counts[key] += 1
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Collect only OpenLigaDB team and goal-getter reference endpoints")
    parser.add_argument("--force", action="store_true", help="Refresh existing reference JSON files")
    args = parser.parse_args()
    result = collect_reference_endpoints(OpenLigaDBClient(), force=args.force)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
