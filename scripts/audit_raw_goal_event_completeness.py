r"""Audit raw OpenLigaDB goal-event coverage without making API requests.

Run from the project root with:
    .\.venv\Scripts\python.exe scripts\audit_raw_goal_event_completeness.py

Writes match-level and league-season CSVs under reports/tables/.
"""
from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.transform.parser import parse_match  # noqa: E402

RAW_DIR = ROOT / "data" / "raw"
OUTPUT_DIR = ROOT / "reports" / "tables"
LEAGUES = ("bl1", "bl2")
SEASONS = range(2010, 2026)


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    match_rows: list[dict] = []
    season_stats: dict[tuple[str, int], dict] = defaultdict(
        lambda: {
            "league_shortcut": "",
            "season_start_year": 0,
            "matches_in_raw_file": 0,
            "finished_matches_with_score": 0,
            "raw_goal_count_mismatches": 0,
            "raw_goal_count_too_few": 0,
            "raw_goal_count_too_many": 0,
            "raw_goal_events": 0,
            "expected_goals_from_final_scores": 0,
            "events_missing_running_score": 0,
            "events_missing_minute": 0,
            "events_missing_scoring_team": 0,
            "duplicate_goal_ids": 0,
            "parse_errors": 0,
        }
    )

    missing_files: list[str] = []
    for league in LEAGUES:
        for season in SEASONS:
            path = RAW_DIR / f"{league}_{season}.json"
            if not path.exists():
                missing_files.append(str(path.relative_to(ROOT)))
                continue
            raw_matches = json.loads(path.read_text(encoding="utf-8"))
            stats = season_stats[(league, season)]
            stats["league_shortcut"] = league
            stats["season_start_year"] = season
            stats["matches_in_raw_file"] = len(raw_matches)

            for raw in raw_matches:
                match_id = raw.get("matchID")
                raw_goals = raw.get("goals") or []
                try:
                    parsed_match, _, _, parsed_goals = parse_match(raw, league, season)
                    home_ft = parsed_match.get("home_goals_ft")
                    away_ft = parsed_match.get("away_goals_ft")
                    finished = bool(parsed_match.get("is_finished"))
                    parse_error = ""
                except Exception as exc:  # Report the raw record; do not abort the audit.
                    home_ft = away_ft = None
                    finished = bool(raw.get("matchIsFinished"))
                    parsed_goals = []
                    parse_error = f"{type(exc).__name__}: {exc}"
                    stats["parse_errors"] += 1

                expected = (home_ft + away_ft) if home_ft is not None and away_ft is not None else None
                raw_count = len(raw_goals)
                parsed_count = len(parsed_goals)
                goal_ids = [g.get("goalID") for g in raw_goals if g.get("goalID") is not None]
                duplicate_ids = len(goal_ids) - len(set(goal_ids))
                missing_score = sum(
                    1 for g in raw_goals
                    if g.get("scoreTeam1") is None or g.get("scoreTeam2") is None
                )
                missing_minute = sum(1 for g in raw_goals if g.get("matchMinute") is None)
                missing_team = sum(1 for g in raw_goals if g.get("scoringTeamId") is None)

                mismatch = expected is not None and raw_count != expected
                too_few = expected is not None and raw_count < expected
                too_many = expected is not None and raw_count > expected
                if finished and expected is not None:
                    stats["finished_matches_with_score"] += 1
                    stats["expected_goals_from_final_scores"] += expected
                    stats["raw_goal_events"] += raw_count
                if mismatch:
                    stats["raw_goal_count_mismatches"] += 1
                if too_few:
                    stats["raw_goal_count_too_few"] += 1
                if too_many:
                    stats["raw_goal_count_too_many"] += 1
                stats["events_missing_running_score"] += missing_score
                stats["events_missing_minute"] += missing_minute
                stats["events_missing_scoring_team"] += missing_team
                stats["duplicate_goal_ids"] += duplicate_ids

                match_rows.append({
                    "league_shortcut": league,
                    "season_start_year": season,
                    "match_id": match_id,
                    "matchday": (raw.get("group") or {}).get("groupOrderID"),
                    "is_finished": finished,
                    "home_goals_ft": home_ft,
                    "away_goals_ft": away_ft,
                    "expected_goal_events_from_score": expected,
                    "raw_goal_event_count": raw_count,
                    "parsed_goal_event_count": parsed_count,
                    "raw_vs_parsed_event_delta": raw_count - parsed_count,
                    "raw_event_count_mismatch": mismatch,
                    "raw_event_count_too_few": too_few,
                    "raw_event_count_too_many": too_many,
                    "events_missing_running_score": missing_score,
                    "events_missing_minute": missing_minute,
                    "events_missing_scoring_team": missing_team,
                    "duplicate_goal_ids": duplicate_ids,
                    "parse_error": parse_error,
                })

    summary_rows = [season_stats[key] for key in sorted(season_stats)]
    write_csv(OUTPUT_DIR / "raw_goal_event_audit_matches.csv", match_rows)
    write_csv(OUTPUT_DIR / "raw_goal_event_audit_seasons.csv", summary_rows)

    print(f"Raw goal-event audit complete: {len(match_rows)} matches inspected.")
    print(f"Match-level report: {OUTPUT_DIR / 'raw_goal_event_audit_matches.csv'}")
    print(f"Season summary:     {OUTPUT_DIR / 'raw_goal_event_audit_seasons.csv'}")
    if missing_files:
        print("Missing raw files:")
        for name in missing_files:
            print(f"  - {name}")
    if summary_rows:
        print("\nLeague-season summary:")
        print("league season matches scored mismatches too_few too_many parse_errors")
        for row in summary_rows:
            print(
                row["league_shortcut"],
                row["season_start_year"],
                row["matches_in_raw_file"],
                row["finished_matches_with_score"],
                row["raw_goal_count_mismatches"],
                row["raw_goal_count_too_few"],
                row["raw_goal_count_too_many"],
                row["parse_errors"],
            )
    return 1 if missing_files else 0


if __name__ == "__main__":
    raise SystemExit(main())
