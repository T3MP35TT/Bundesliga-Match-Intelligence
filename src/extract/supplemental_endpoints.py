"""Optional OpenLigaDB metadata endpoint collector (no historical match reload)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from src.config import LEAGUES, RAW_DIR, SEASONS
from src.extract.client import OpenLigaDBClient


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload if payload is not None else [], ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def collect_result_types(client: OpenLigaDBClient, *, force: bool = False) -> dict[str, int]:
    target = RAW_DIR / "_reference" / "result_types.json"
    if target.exists() and not force:
        return {"result_types_downloaded": 0, "result_types_skipped": 1}
    payload = client.fetch_result_types(refresh=force)
    _write_json(target, payload)
    return {"result_types_downloaded": len(payload or []), "result_types_skipped": 0}


def collect_available_groups(
    client: OpenLigaDBClient, *, force: bool = False,
    leagues: dict[str, dict] | None = None, seasons=SEASONS,
) -> dict[str, int]:
    leagues = leagues or LEAGUES
    counts = {"groups_downloaded": 0, "seasons_skipped": 0}
    for league in leagues:
        for season in seasons:
            target = RAW_DIR / league / str(season) / "available_groups.json"
            if target.exists() and not force:
                counts["seasons_skipped"] += 1
                continue
            payload = client.fetch_available_groups(league, season, refresh=force)
            _write_json(target, payload)
            counts["groups_downloaded"] += len(payload or [])
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Collect supplemental OpenLigaDB metadata without refreshing matches")
    parser.add_argument("--result-types", action="store_true", help="Fetch the one global getresulttypes catalogue")
    parser.add_argument("--groups", action="store_true", help="Fetch missing getavailablegroups snapshots for configured Bundesliga seasons")
    parser.add_argument("--force", action="store_true", help="Refresh target metadata files")
    args = parser.parse_args()
    if not args.result_types and not args.groups:
        parser.error("Select --result-types and/or --groups")
    client = OpenLigaDBClient()
    report: dict[str, int] = {}
    if args.result_types:
        report.update(collect_result_types(client, force=args.force))
    if args.groups:
        report.update(collect_available_groups(client, force=args.force))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
