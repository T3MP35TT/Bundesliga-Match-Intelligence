"""Offline integrity audit for the bundled OpenLigaDB raw responses.

This script never calls the API and never modifies source files. It checks the
32 assignment-season match/table responses and reports provider data gaps
separately from structural failures.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DEFAULT_LEAGUES = ("bl1", "bl2")
DEFAULT_SEASONS = tuple(range(2010, 2026))
FINAL_RESULT_NAMES = ("endergebnis", "endstand", "final", "full time", "full-time")
FINAL_RESULT_KINDS = {"after90minutes", "afterextratime", "afterpenalties"}
OFFICIAL_STAT_FIELDS = ("points", "matches", "won", "draw", "lost", "goals", "opponentGoals", "goalDiff")


def _read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8-sig") as handle:
        return json.load(handle)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _int(value: Any) -> int | None:
    try:
        return int(value) if value is not None and str(value).strip() != "" else None
    except (TypeError, ValueError):
        return None


def _final_score(match: dict[str, Any]) -> tuple[int | None, int | None]:
    results = [row for row in (match.get("matchResults") or []) if isinstance(row, dict)]
    # Match the project's parser contract: semantic kind/name before legacy IDs.
    kind_rows = [
        row for row in results
        if str(row.get("resultTypeKind") or "").casefold().replace("_", "") in FINAL_RESULT_KINDS
    ]
    named_rows = [
        row for row in results
        if any(token in str(row.get("resultName") or "").casefold().replace("-", " ") for token in FINAL_RESULT_NAMES)
    ]
    candidates = kind_rows or named_rows or [row for row in results if _int(row.get("resultTypeID")) in (2, 3, 4)]
    if not candidates:
        return None, None
    selected = max(
        candidates,
        key=lambda row: (
            _int(row.get("resultOrderID")) if _int(row.get("resultOrderID")) is not None else -1,
            _int(row.get("resultID")) if _int(row.get("resultID")) is not None else -1,
        ),
    ) if kind_rows else min(
        candidates,
        key=lambda row: (
            _int(row.get("resultOrderID")) if _int(row.get("resultOrderID")) is not None else 10**9,
            _int(row.get("resultID")) if _int(row.get("resultID")) is not None else 10**9,
        ),
    )
    return _int(selected.get("pointsTeam1")), _int(selected.get("pointsTeam2"))


def _inspect_season(raw_dir: Path, league: str, season: int,
                    expected_matches: int, expected_teams: int,
                    expected_appearances: int) -> dict[str, Any]:
    match_path = raw_dir / f"{league}_{season}.json"
    table_path = raw_dir / f"{league}_{season}_official_table.json"
    issues: list[str] = []
    result: dict[str, Any] = {
        "league": league, "season": season,
        "match_file": match_path.exists(), "official_table_file": table_path.exists(),
        "matches": 0, "finished_matches": 0, "teams": 0,
        "team_appearances_min": None, "team_appearances_max": None,
        "duplicate_match_ids": 0, "finished_matches_without_final_score": 0,
        "raw_goal_events": 0, "scoring_matches_without_goal_events": 0,
        "zero_zero_matches_without_goal_events": 0,
        "official_table_rows": 0, "official_table_status": "MISSING",
        "match_sha256": None, "official_table_sha256": None,
        "status": "FAIL", "issues": issues,
    }
    if not match_path.exists():
        issues.append(f"Missing raw match response: {match_path.name}")
        return result
    if not table_path.exists():
        issues.append(f"Missing official-table response: {table_path.name}")

    try:
        matches = _read_json(match_path)
        if not isinstance(matches, list):
            raise ValueError("The season response is not a JSON list")
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        issues.append(f"Could not read match response: {exc}")
        return result

    match_ids: list[int] = []
    appearances: Counter[int] = Counter()
    raw_goals = 0
    no_events_scoring = 0
    no_events_zero_zero = 0
    finished = 0
    missing_final = 0
    for match in matches:
        if not isinstance(match, dict):
            issues.append("Match response contains a non-object item")
            continue
        match_id = _int(match.get("matchID"))
        if match_id is not None:
            match_ids.append(match_id)
        home_id = _int((match.get("team1") or {}).get("teamId"))
        away_id = _int((match.get("team2") or {}).get("teamId"))
        if home_id is not None:
            appearances[home_id] += 1
        if away_id is not None:
            appearances[away_id] += 1
        goals = match.get("goals") or []
        if isinstance(goals, list):
            raw_goals += len(goals)
        else:
            issues.append(f"Match {match_id} has a non-list goals field")
            goals = []
        if bool(match.get("matchIsFinished")):
            finished += 1
            home_score, away_score = _final_score(match)
            if home_score is None or away_score is None:
                missing_final += 1
            elif not goals:
                if home_score + away_score == 0:
                    no_events_zero_zero += 1
                else:
                    no_events_scoring += 1

    duplicates = len(match_ids) - len(set(match_ids))
    team_ids = set(appearances)
    result.update({
        "matches": len(matches), "finished_matches": finished,
        "teams": len(team_ids),
        "team_appearances_min": min(appearances.values()) if appearances else None,
        "team_appearances_max": max(appearances.values()) if appearances else None,
        "duplicate_match_ids": duplicates,
        "finished_matches_without_final_score": missing_final,
        "raw_goal_events": raw_goals,
        "scoring_matches_without_goal_events": no_events_scoring,
        "zero_zero_matches_without_goal_events": no_events_zero_zero,
        "match_sha256": _sha256(match_path),
    })
    if len(matches) != expected_matches:
        issues.append(f"Expected {expected_matches} matches; found {len(matches)}")
    if finished != expected_matches:
        issues.append(f"Expected {expected_matches} finished matches; found {finished}")
    if len(team_ids) != expected_teams:
        issues.append(f"Expected {expected_teams} distinct teams; found {len(team_ids)}")
    wrong_appearances = {team: count for team, count in appearances.items() if count != expected_appearances}
    if wrong_appearances:
        issues.append(f"Expected {expected_appearances} appearances per team; found {len(wrong_appearances)} teams with different counts")
    if duplicates:
        issues.append(f"Found {duplicates} duplicate match IDs")
    if missing_final:
        issues.append(f"{missing_final} finished matches have no identifiable final score")

    if table_path.exists():
        try:
            table = _read_json(table_path)
            if not isinstance(table, list):
                raise ValueError("The official-table response is not a JSON list")
            table_ids = {_int(row.get("teamInfoId")) for row in table if isinstance(row, dict)}
            table_ids.discard(None)
            all_zero = bool(table) and all(
                not any(_int(row.get(field)) not in (None, 0) for field in OFFICIAL_STAT_FIELDS)
                for row in table if isinstance(row, dict)
            )
            result["official_table_rows"] = len(table)
            result["official_table_status"] = "SOURCE_UNUSABLE_ALL_ZERO" if all_zero else "VALID"
            result["official_table_sha256"] = _sha256(table_path)
            if len(table) != expected_teams or len(table_ids) != expected_teams:
                issues.append(f"Expected {expected_teams} official team rows; found {len(table)} rows / {len(table_ids)} IDs")
            # The known BL2 2010/11 all-zero provider snapshot is a source warning,
            # not a fabricated correction and not a structural extraction failure.
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            issues.append(f"Could not read official-table response: {exc}")

    result["status"] = "PASS" if not issues else "FAIL"
    return result


def audit_raw_data(raw_dir: Path, leagues: Iterable[str] = DEFAULT_LEAGUES,
                   seasons: Iterable[int] = DEFAULT_SEASONS, expected_matches: int = 306,
                   expected_teams: int = 18, expected_appearances: int = 34) -> dict[str, Any]:
    raw_dir = Path(raw_dir)
    leagues = tuple(leagues)
    seasons = tuple(int(season) for season in seasons)
    season_results = [
        _inspect_season(raw_dir, league, int(season), expected_matches, expected_teams, expected_appearances)
        for league in leagues for season in seasons
    ]
    json_files = sorted(raw_dir.rglob("*.json"))
    invalid_json: list[dict[str, str]] = []
    for path in json_files:
        try:
            _read_json(path)
        except (OSError, json.JSONDecodeError) as exc:
            invalid_json.append({"file": str(path.relative_to(raw_dir)), "error": str(exc)})
    reference_coverage = {}
    for league in leagues:
        for label, filename in (("available_teams", "available_teams.json"), ("goal_getters", "goal_getters.json")):
            reference_coverage[f"{league}_{label}"] = sum(
                (raw_dir / league / str(season) / filename).is_file() for season in seasons
            )
    unusable_official = [
        f"{row['league']}_{row['season']}" for row in season_results
        if row["official_table_status"] == "SOURCE_UNUSABLE_ALL_ZERO"
    ]
    structural_failures = [
        {"league": row["league"], "season": row["season"], "issues": row["issues"]}
        for row in season_results if row["status"] != "PASS"
    ]
    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": "local raw JSON only; no API calls",
        "raw_directory": (
            str(raw_dir.resolve().relative_to(ROOT.resolve()))
            if raw_dir.resolve().is_relative_to(ROOT.resolve())
            else str(raw_dir.resolve())
        ),
        "historical_scope": {"leagues": list(leagues), "seasons": list(seasons),
                             "league_seasons_expected": len(leagues) * len(seasons)},
        "historical_match_files": len(season_results),
        "historical_match_rows": sum(row["matches"] for row in season_results),
        "historical_finished_match_rows": sum(row["finished_matches"] for row in season_results),
        "historical_goal_event_rows": sum(row["raw_goal_events"] for row in season_results),
        "json_files_scanned": len(json_files),
        "invalid_json_files": invalid_json,
        "reference_file_coverage": reference_coverage,
        "unusable_official_table_snapshots": unusable_official,
        "structural_failures": structural_failures,
        "season_results": season_results,
        "status": "PASS" if not structural_failures and not invalid_json else "FAIL",
        "notes": [
            "SOURCE_UNUSABLE_ALL_ZERO is reported as an OpenLigaDB ground-truth limitation; the raw response is not changed.",
            "Missing goal events, minutes, scorer names and score-sequence defects are source-data warnings, not repaired by this audit.",
            "The 2026/27 raw season extension is excluded from the mandatory 2010/11–2025/26 historical scope.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit bundled OpenLigaDB raw files without network calls")
    parser.add_argument("--raw-dir", type=Path, default=ROOT / "data" / "raw")
    parser.add_argument("--output", type=Path, default=ROOT / "reports" / "raw_data_audit.json")
    args = parser.parse_args()
    result = audit_raw_data(args.raw_dir)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(args.output.suffix + ".tmp")
    temporary.write_text(json.dumps(result, indent=2), encoding="utf-8")
    temporary.replace(args.output)
    print(json.dumps({key: value for key, value in result.items() if key != "season_results"}, indent=2))
    if result["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
