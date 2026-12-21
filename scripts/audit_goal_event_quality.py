"""Generate a read-only goal-event quality audit from local raw JSON files.

Run from the project root:
    .\\.venv\\Scripts\\python.exe scripts\\audit_goal_event_quality.py
"""
from __future__ import annotations

import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.quality.goal_event_audit import audit_match  # noqa: E402

RAW_DIR = ROOT / "data" / "raw"
OUTPUT_DIR = ROOT / "reports" / "data_quality"
LEAGUES = ("bl1", "bl2")
SEASONS = range(2010, 2026)


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    match_rows: list[dict] = []
    event_rows: list[dict] = []
    season_stats: dict[tuple[str, int], Counter] = defaultdict(Counter)
    missing_files: list[str] = []
    skipped_matches = 0

    for league in LEAGUES:
        for season in SEASONS:
            path = RAW_DIR / f"{league}_{season}.json"
            if not path.exists():
                missing_files.append(str(path.relative_to(ROOT)))
                continue

            payload = json.loads(path.read_text(encoding="utf-8"))
            raw_matches = payload if isinstance(payload, list) else payload.get("matches", [])
            stats = season_stats[(league, season)]

            for raw in raw_matches:
                result = audit_match(raw, league, season, path.name)
                if result is None:
                    skipped_matches += 1
                    continue

                match_row, rows = result
                match_rows.append(match_row)
                event_rows.extend(rows)

                stats["finished_matches"] += 1
                stats[match_row["count_status"]] += 1
                stats["raw_goal_event_records"] += len(rows)
                stats["expected_goals_from_final_scores"] += match_row["expected_goal_events"]
                stats["event_count_difference"] += match_row["event_count_difference"]
                stats["matches_with_final_result_review_candidate"] += int(
                    match_row["final_result_review_candidate"]
                )
                stats["duplicate_goal_id_records"] += match_row["duplicate_goal_id_count"]
                stats["duplicate_score_state_extra_records"] += match_row["duplicate_score_state_extra_count"]

    status_counts = Counter(row["event_quality_status"] for row in event_rows)
    season_rows = []
    for (league, season), stats in sorted(season_stats.items()):
        row = {"league": league, "season": season}
        row.update(dict(stats))
        season_rows.append(row)

    write_csv(OUTPUT_DIR / "goal_event_quality_matches.csv", match_rows)
    write_csv(OUTPUT_DIR / "goal_event_quality_events.csv", event_rows)
    write_csv(OUTPUT_DIR / "goal_event_quality_seasons.csv", season_rows)

    summary_path = OUTPUT_DIR / "goal_event_quality_summary.txt"
    with summary_path.open("w", encoding="utf-8") as handle:
        handle.write("BUNDESLIGA GOAL-EVENT QUALITY AUDIT\n")
        handle.write("=" * 44 + "\n\n")
        handle.write(f"Finished matches audited: {len(match_rows)}\n")
        handle.write(f"Raw goal-event records audited: {len(event_rows)}\n")
        handle.write(f"Matches skipped (unfinished or no usable final result): {skipped_matches}\n")
        handle.write("\nEVENT CLASSIFICATIONS\n")
        for status, count in status_counts.most_common():
            handle.write(f"{status}: {count}\n")
        handle.write("\nMATCH COUNT STATUS\n")
        for status, count in Counter(row["count_status"] for row in match_rows).most_common():
            handle.write(f"{status}: {count}\n")
        handle.write("\nNo source records were changed. No database writes were made.\n")

    print("\n===== GOAL-EVENT QUALITY AUDIT COMPLETE =====")
    print("Finished matches audited:", len(match_rows))
    print("Goal-event records audited:", len(event_rows))
    print("Skipped matches:", skipped_matches)

    print("\nEVENT CLASSIFICATIONS")
    for status, count in status_counts.most_common():
        print(f"{status}: {count}")

    print("\nFILES CREATED")
    for filename in (
        "goal_event_quality_matches.csv",
        "goal_event_quality_events.csv",
        "goal_event_quality_seasons.csv",
        "goal_event_quality_summary.txt",
    ):
        print(OUTPUT_DIR / filename)

    if missing_files:
        print("\nMISSING RAW FILES")
        for name in missing_files:
            print(name)
        return 1

    print("\nOriginal JSON and PostgreSQL were not modified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
