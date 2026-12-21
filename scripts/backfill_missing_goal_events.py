"""Try to recover missing historical goal events from OpenLigaDB.

This is a safe, staged backfill. It never overwrites data/raw season files and
never writes to PostgreSQL. API responses and candidate goal events are saved
separately for review before any merge into the canonical dataset.

Run from the project root:
    .\\.venv\\Scripts\\python.exe scripts\\backfill_missing_goal_events.py
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.quality.goal_event_audit import select_final_result  # noqa: E402

DEFAULT_LEAGUES = ("bl1", "bl2")
DEFAULT_SEASONS = tuple(range(2010, 2026))


def _int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _matches_from_payload(payload: Any) -> list[dict[str, Any]]:
    """Normalise OpenLigaDB season/group arrays and single-match responses."""
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        if payload.get("matchID") is not None:
            return [payload]
        nested = payload.get("matches")
        if isinstance(nested, list):
            return [item for item in nested if isinstance(item, dict)]
    return []


def _find_match(payload: Any, match_id: int) -> dict[str, Any] | None:
    for match in _matches_from_payload(payload):
        if _int(match.get("matchID")) == match_id:
            return match
    return None


def _goal_events(match: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not match:
        return []
    goals = match.get("goals")
    return [event for event in goals if isinstance(event, dict)] if isinstance(goals, list) else []


def _metadata_completeness(match: dict[str, Any]) -> int:
    """Count populated event fields to choose the richer response on ties."""
    score = 0
    for event in _goal_events(match):
        score += sum(
            value not in (None, "", 0)
            for value in (
                event.get("matchMinute"),
                event.get("goalGetterName"),
                event.get("goalGetterID"),
                event.get("scoringTeamId"),
                event.get("scoreTeam1"),
                event.get("scoreTeam2"),
                event.get("goalID"),
            )
        )
    return score


def _final_score(match: dict[str, Any] | None) -> tuple[int | None, int | None]:
    if not match:
        return None, None
    result = select_final_result(match)
    if result is None:
        return None, None
    return _int(result.get("pointsTeam1")), _int(result.get("pointsTeam2"))


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)


def _write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def discover_missing_goal_matches(
    raw_dir: Path,
    leagues: tuple[str, ...] = DEFAULT_LEAGUES,
    seasons: tuple[int, ...] = DEFAULT_SEASONS,
) -> list[dict[str, Any]]:
    """Find finished, non-goalless matches whose local goals list is empty."""
    targets: list[dict[str, Any]] = []

    for league in leagues:
        for season in seasons:
            source_file = raw_dir / f"{league}_{season}.json"
            if not source_file.exists():
                continue

            payload = json.loads(source_file.read_text(encoding="utf-8"))
            matches = _matches_from_payload(payload)

            for match in matches:
                if not match.get("matchIsFinished"):
                    continue

                final = select_final_result(match)
                if final is None:
                    continue

                home_score = _int(final.get("pointsTeam1"))
                away_score = _int(final.get("pointsTeam2"))
                if home_score is None or away_score is None:
                    continue

                # A 0-0 match with no events is complete. Do not request it.
                if home_score + away_score == 0:
                    continue

                if _goal_events(match):
                    continue

                group = match.get("group") or {}
                targets.append({
                    "league": league,
                    "season": season,
                    "match_id": _int(match.get("matchID")),
                    "group_order_id": _int(
                        group.get("groupOrderID") or group.get("groupOrderId")
                    ),
                    "source_file": source_file.name,
                    "match_date": match.get("matchDateTimeUTC") or match.get("matchDateTime"),
                    "home_team": (match.get("team1") or {}).get("teamName"),
                    "away_team": (match.get("team2") or {}).get("teamName"),
                    "local_final_home": home_score,
                    "local_final_away": away_score,
                })

    return sorted(targets, key=lambda row: (row["league"], row["season"], row["match_id"] or -1))


def recover_missing_goal_events(
    client: Any,
    raw_dir: Path,
    output_dir: Path,
    leagues: tuple[str, ...] = DEFAULT_LEAGUES,
    seasons: tuple[int, ...] = DEFAULT_SEASONS,
    *,
    include_match_id: bool = True,
    refresh_responses: bool = False,
) -> dict[str, Any]:
    """Try season and matchday endpoints; optionally try individual match IDs.

    Successful API payloads are checkpointed and reused on restart unless
    ``refresh_responses`` is requested. Raw source files and PostgreSQL are
    never modified.
    """
    targets = discover_missing_goal_matches(raw_dir, leagues, seasons)
    recovery_dir = raw_dir.parent / "processed" / "goal_event_recovery" / "api_recovery"
    response_dir = recovery_dir / "responses"
    response_dir.mkdir(parents=True, exist_ok=True)

    # Per-match state is retained while progressively trying more specific endpoints.
    states: dict[int, dict[str, Any]] = {}
    for target in targets:
        match_id = target["match_id"]
        if match_id is None:
            continue
        states[match_id] = {
            "target": target,
            "best_match": None,
            "best_source": "",
            "best_rank": (-1, -1),
            "attempts": [],
            "errors": [],
        }

    request_counts = Counter()
    season_cache: dict[tuple[str, int], Any] = {}
    group_cache: dict[tuple[str, int, int], Any] = {}

    def request(path: str, save_path: Path, stage: str) -> Any:
        # Reuse successful responses from a previous run. This makes Ctrl+C
        # safe and avoids repeating requests already completed.
        if save_path.exists() and not refresh_responses:
            try:
                payload = json.loads(save_path.read_text(encoding="utf-8"))
                request_counts[f"{stage}_checkpoint_hits"] += 1
                print(f"[CHECKPOINT] {path}", flush=True)
                return payload
            except (json.JSONDecodeError, OSError):
                pass

        print(f"[REQUEST] {path}", flush=True)
        try:
            payload = client.get_json(path, use_cache=False)
            _write_json(save_path, payload)
            request_counts[stage] += 1
            print(f"[SAVED] {path}", flush=True)
            return payload
        except Exception as exc:  # A failed lookup should not stop other matches.
            request_counts[f"{stage}_errors"] += 1
            print(f"[ERROR] {path}: {type(exc).__name__}: {exc}", flush=True)
            return {"_recovery_error": f"{type(exc).__name__}: {exc}"}

    def consider(match_id: int, match: dict[str, Any] | None, source: str) -> None:
        if match is None:
            return
        state = states[match_id]
        goals = _goal_events(match)
        rank = (len(goals), _metadata_completeness(match))
        state["attempts"].append(f"{source}: {len(goals)} events")
        if rank > state["best_rank"]:
            state["best_match"] = match
            state["best_source"] = source
            state["best_rank"] = rank

    # 1. Refresh each affected league-season once.
    affected_seasons = sorted({(t["league"], t["season"]) for t in targets})
    print(f"[STAGE 1/3] Season endpoints: {len(affected_seasons)} requests", flush=True)
    for index, (league, season) in enumerate(affected_seasons, start=1):
        print(f"[SEASON {index}/{len(affected_seasons)}] {league} {season}", flush=True)
        endpoint = f"getmatchdata/{league}/{season}"
        payload = request(
            endpoint,
            response_dir / "season" / f"{league}_{season}.json",
            "season_endpoint",
        )
        season_cache[(league, season)] = payload

        for target in targets:
            if target["league"] == league and target["season"] == season:
                match_id = target["match_id"]
                if match_id in states:
                    if isinstance(payload, dict) and payload.get("_recovery_error"):
                        states[match_id]["errors"].append(payload["_recovery_error"])
                    else:
                        consider(match_id, _find_match(payload, match_id), "season_endpoint")

    # 2. For matches still empty, refresh each relevant matchday once.
    pending = [
        state["target"] for state in states.values()
        if not _goal_events(state["best_match"])
    ]
    affected_groups = sorted({
        (t["league"], t["season"], t["group_order_id"])
        for t in pending if t["group_order_id"] is not None
    })

    print(f"[STAGE 2/3] Matchday endpoints: {len(affected_groups)} requests", flush=True)
    for index, (league, season, group_id) in enumerate(affected_groups, start=1):
        print(f"[MATCHDAY {index}/{len(affected_groups)}] {league} {season} {group_id}", flush=True)
        endpoint = f"getmatchdata/{league}/{season}/{group_id}"
        payload = request(
            endpoint,
            response_dir / "matchday" / f"{league}_{season}_{group_id}.json",
            "matchday_endpoint",
        )
        group_cache[(league, season, group_id)] = payload

        for target in pending:
            if (
                target["league"] == league
                and target["season"] == season
                and target["group_order_id"] == group_id
            ):
                match_id = target["match_id"]
                if match_id in states:
                    if isinstance(payload, dict) and payload.get("_recovery_error"):
                        states[match_id]["errors"].append(payload["_recovery_error"])
                    else:
                        consider(match_id, _find_match(payload, match_id), "matchday_endpoint")

    # 3. Individual match lookups are opt-in. A full run can otherwise issue
    # one request per remaining match and take many minutes.
    pending_ids = [
        match_id for match_id, state in states.items()
        if not _goal_events(state["best_match"])
    ]

    if include_match_id:
        print(
            f"[STAGE] Individual match endpoint: {len(pending_ids)} remaining matches",
            flush=True,
        )
        for index, match_id in enumerate(pending_ids, start=1):
            print(f"[MATCH ID {index}/{len(pending_ids)}] {match_id}", flush=True)
            endpoint = f"getmatchdata/{match_id}"
            payload = request(
                endpoint,
                response_dir / "match_id" / f"{match_id}.json",
                "match_id_endpoint",
            )
            if isinstance(payload, dict) and payload.get("_recovery_error"):
                states[match_id]["errors"].append(payload["_recovery_error"])
            else:
                consider(match_id, _find_match(payload, match_id), "match_id_endpoint")
    else:
        request_counts["match_id_endpoint_skipped"] = len(pending_ids)
        print(
            f"[SKIP] {len(pending_ids)} individual match lookups skipped. "
            "Use --include-match-id to enable this slower stage.",
            flush=True,
        )

    result_rows: list[dict[str, Any]] = []
    recovered_matches: list[dict[str, Any]] = []
    event_rows: list[dict[str, Any]] = []

    for match_id, state in sorted(states.items()):
        target = state["target"]
        best_match = state["best_match"]
        goals = _goal_events(best_match)
        api_home, api_away = _final_score(best_match)

        if goals:
            status = "API_RETURNED_GOAL_EVENTS"
            source = state["best_source"]
            recovered_matches.append({
                "retrieved_from": source,
                "local_match": target,
                "api_match": best_match,
            })
        elif state["errors"]:
            status = "NO_EVENTS_RETURNED_API_ERRORS_OCCURRED"
            source = ""
        else:
            status = "NO_GOAL_EVENTS_RETURNED_BY_ANY_ENDPOINT"
            source = state["best_source"]

        expected_local = target["local_final_home"] + target["local_final_away"]
        api_expected = (
            api_home + api_away
            if api_home is not None and api_away is not None else None
        )

        result_rows.append({
            **target,
            "local_goal_event_count": 0,
            "api_lookup_status": status,
            "best_api_endpoint": source,
            "api_goal_event_count": len(goals),
            "api_final_home": api_home,
            "api_final_away": api_away,
            "local_expected_goal_count": expected_local,
            "api_expected_goal_count": api_expected,
            "api_event_count_minus_local_expected": len(goals) - expected_local,
            "api_goal_ids": ";".join(str(g.get("goalID")) for g in goals),
            "endpoint_attempts": " | ".join(state["attempts"]),
        })

        for event in goals:
            event_rows.append({
                "match_id": match_id,
                "league": target["league"],
                "season": target["season"],
                "retrieved_from": source,
                "goal_id": event.get("goalID"),
                "minute": event.get("matchMinute"),
                "scorer_name": event.get("goalGetterName"),
                "scorer_id": event.get("goalGetterID"),
                "scoring_team_id": event.get("scoringTeamId"),
                "score_team1": event.get("scoreTeam1"),
                "score_team2": event.get("scoreTeam2"),
                "is_own_goal": event.get("isOwnGoal"),
                "is_penalty": event.get("isPenalty"),
                "raw_event_json": json.dumps(event, ensure_ascii=False),
            })

    results_path = output_dir / "goal_event_api_recovery_results.csv"
    events_path = output_dir / "goal_event_api_recovery_events.csv"
    candidates_path = recovery_dir / "recovered_match_candidates.json"
    summary_path = output_dir / "goal_event_api_recovery_summary.txt"

    result_fields = [
        "league", "season", "match_id", "group_order_id", "source_file",
        "match_date", "home_team", "away_team", "local_final_home",
        "local_final_away", "local_goal_event_count", "api_lookup_status",
        "best_api_endpoint", "api_goal_event_count", "api_final_home",
        "api_final_away", "local_expected_goal_count", "api_expected_goal_count",
        "api_event_count_minus_local_expected", "api_goal_ids", "endpoint_attempts",
    ]
    event_fields = [
        "match_id", "league", "season", "retrieved_from", "goal_id",
        "minute", "scorer_name", "scorer_id", "scoring_team_id",
        "score_team1", "score_team2", "is_own_goal", "is_penalty",
        "raw_event_json",
    ]
    _write_csv(results_path, result_rows, result_fields)
    _write_csv(events_path, event_rows, event_fields)
    _write_json(candidates_path, {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "note": "Candidate API responses only. Not merged into canonical raw data or PostgreSQL.",
        "matches": recovered_matches,
    })

    status_counts = Counter(row["api_lookup_status"] for row in result_rows)
    summary_lines = [
        "OPENLIGADB MISSING GOAL EVENT RECOVERY",
        "=" * 45,
        f"Local missing-event matches checked: {len(targets)}",
        f"Matches with goal events returned by API: {len(recovered_matches)}",
        f"Events returned by API: {len(event_rows)}",
        "",
        "ENDPOINT REQUEST COUNTS",
    ]
    summary_lines.extend(f"{name}: {count}" for name, count in request_counts.items())
    summary_lines += ["", "RESULTS"]
    summary_lines.extend(f"{name}: {count}" for name, count in status_counts.items())
    summary_lines += [
        "",
        "The original data/raw season files were not modified.",
        "PostgreSQL was not modified.",
        "Recovered API responses are staged separately for review.",
        f"Candidate payload: {candidates_path}",
        f"Result CSV: {results_path}",
        f"Event CSV: {events_path}",
    ]
    summary_path.write_text("\n".join(summary_lines) + "\n", encoding="utf-8")

    return {
        "targets": len(targets),
        "recovered_matches": len(recovered_matches),
        "recovered_events": len(event_rows),
        "status_counts": dict(status_counts),
        "request_counts": dict(request_counts),
        "results_path": results_path,
        "events_path": events_path,
        "candidates_path": candidates_path,
        "summary_path": summary_path,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Try to retrieve missing historical goal events from OpenLigaDB."
    )
    parser.add_argument("--leagues", nargs="+", default=list(DEFAULT_LEAGUES))
    parser.add_argument("--seasons", nargs="+", type=int, default=list(DEFAULT_SEASONS))
    parser.add_argument(
        "--include-match-id", action="store_true",
        help="Also call the individual match endpoint for every unresolved match (slow).",
    )
    parser.add_argument(
        "--refresh-responses", action="store_true",
        help="Ignore saved recovery responses and fetch them again.",
    )
    args = parser.parse_args()

    from src.extract.client import OpenLigaDBClient

    client = OpenLigaDBClient()
    result = recover_missing_goal_events(
        client=client,
        raw_dir=ROOT / "data" / "raw",
        output_dir=ROOT / "reports" / "data_quality",
        leagues=tuple(args.leagues),
        seasons=tuple(args.seasons),
        include_match_id=args.include_match_id,
        refresh_responses=args.refresh_responses,
    )

    print("\n===== OPENLIGADB GOAL EVENT RECOVERY COMPLETE =====")
    print("Missing-event matches checked:", result["targets"])
    print("Matches where API returned goal events:", result["recovered_matches"])
    print("Goal events returned:", result["recovered_events"])
    print("\nAPI status:")
    for status, count in result["status_counts"].items():
        print(f"{status}: {count}")
    print("\nRequest counts:")
    for endpoint, count in result["request_counts"].items():
        print(f"{endpoint}: {count}")
    print("\nFILES CREATED")
    print(result["results_path"])
    print(result["events_path"])
    print(result["candidates_path"])
    print(result["summary_path"])
    print("\nOriginal raw JSON and PostgreSQL were not modified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
