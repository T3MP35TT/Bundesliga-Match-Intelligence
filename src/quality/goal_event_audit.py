"""Read-only quality audit for OpenLigaDB goal events.

This module flags suspicious source records. It never removes, repairs, or
rewrites source matches or goal events.
"""
from __future__ import annotations

from collections import Counter
from typing import Any

from src.transform.parser import _goal_minute, _int, _select_result


def select_final_result(match: dict[str, Any]) -> dict[str, Any] | None:
    """Use the same full-time/extra-time/penalty selection as the ETL parser."""
    results = match.get("matchResults") or []
    final = _select_result(
        results, 2,
        ("endergebnis", "endstand", "final", "full time", "full-time"),
        ("After90Minutes",),
    )
    if final is None:
        final = _select_result(results, 3, (), ("AfterExtraTime",))
    if final is None:
        final = _select_result(results, 4, (), ("AfterPenalties",))
    return final


def _score(event: dict[str, Any]) -> tuple[int | None, int | None]:
    return _int(event.get("scoreTeam1")), _int(event.get("scoreTeam2"))


def _score_total(score: tuple[int | None, int | None]) -> int | None:
    if score[0] is None or score[1] is None:
        return None
    return score[0] + score[1]


def _scorer_name(event: dict[str, Any]) -> str:
    return str(event.get("goalGetterName") or "").strip()


def _strict_empty_placeholder(event: dict[str, Any]) -> bool:
    return (
        event.get("matchMinute") is None
        and not _scorer_name(event)
        and _int(event.get("goalGetterID")) in (None, 0)
        and _int(event.get("scoringTeamId")) is None
        and _score(event) in ((0, 0), (None, None))
    )


def _has_superseding_counterpart(
    event: dict[str, Any], goals: list[dict[str, Any]]
) -> bool:
    scorer_id = _int(event.get("goalGetterID"))
    minute = _int(event.get("matchMinute"))
    if scorer_id in (None, 0) or minute is None or _score(event) != (0, 0):
        return False

    for other in goals:
        if other is event:
            continue
        other_score = _score(other)
        if (
            _int(other.get("goalGetterID")) == scorer_id
            and _int(other.get("matchMinute")) == minute
            and (_score_total(other_score) or 0) > 0
        ):
            return True
    return False


def classify_goal_event(
    event: dict[str, Any],
    goals: list[dict[str, Any]],
    final_home: int,
    final_away: int,
    score_state_counts: Counter,
    duplicate_goal_ids: set[int],
    home_team_id: int | None,
    away_team_id: int | None,
) -> tuple[str, str]:
    """Return a cautious review label and explanation for one raw goal event."""
    reasons: list[str] = []
    goal_id = _int(event.get("goalID"))
    score = _score(event)
    minute = _int(event.get("matchMinute"))
    scorer_name = _scorer_name(event)
    scorer_id = _int(event.get("goalGetterID"))
    scoring_team_id = _int(event.get("scoringTeamId"))

    if goal_id is None:
        reasons.append("missing goal ID")
    elif goal_id in duplicate_goal_ids:
        reasons.append("goal ID occurs more than once in this match")

    if _strict_empty_placeholder(event):
        reasons.append("empty untimed event with no scorer, team, or score")

    if _has_superseding_counterpart(event, goals):
        reasons.append("same scorer ID and minute also have a positive-score event")

    if score == (0, 0) and (scorer_name or scorer_id not in (None, 0)):
        reasons.append("named scorer recorded with a 0-0 score state")

    if score[0] is None or score[1] is None:
        reasons.append("running score is incomplete")
    elif score[0] < 0 or score[1] < 0:
        reasons.append("running score contains a negative value")
    elif score[0] > final_home or score[1] > final_away:
        reasons.append("running score exceeds the selected final result")

    if score[0] is not None and score[1] is not None:
        if score_state_counts[score] > 1:
            reasons.append("running score state is repeated within the match")

    if minute is None:
        reasons.append("goal minute is missing")
    if not scorer_name or scorer_id in (None, 0):
        reasons.append("scorer information is missing")
    if scoring_team_id is None:
        reasons.append("scoring team is missing")
    elif scoring_team_id not in {home_team_id, away_team_id}:
        reasons.append("scoring team ID does not match either fixture team")

    # A status is a review label, not an automatic instruction to discard a row.
    if goal_id is None or goal_id in duplicate_goal_ids:
        status = "GOAL_ID_REVIEW"
    elif _strict_empty_placeholder(event):
        status = "EMPTY_PLACEHOLDER_CANDIDATE"
    elif _has_superseding_counterpart(event, goals):
        status = "SUPERSEDED_EVENT_CANDIDATE"
    elif score == (0, 0) and (scorer_name or scorer_id not in (None, 0)):
        status = "NAMED_ZERO_ZERO_EVENT_REVIEW"
    elif score[0] is not None and score[1] is not None and (
        score[0] > final_home or score[1] > final_away
    ):
        if minute is None and not scorer_name and scorer_id in (None, 0):
            status = "UNTIMED_EXCESS_SCORE_SNAPSHOT_REVIEW"
        else:
            status = "SCORE_EXCEEDS_FINAL_REVIEW"
    elif score[0] is not None and score[1] is not None and score_state_counts[score] > 1:
        status = "DUPLICATE_SCORE_STATE_REVIEW"
    elif score[0] is None or score[1] is None:
        status = "MISSING_SCORE_STATE_REVIEW"
    elif minute is None or not scorer_name or scorer_id in (None, 0) or scoring_team_id is None:
        status = "INCOMPLETE_EVENT_METADATA_REVIEW"
    else:
        status = "STRUCTURALLY_CONSISTENT_CANDIDATE"

    return status, "; ".join(dict.fromkeys(reasons))


def audit_match(
    match: dict[str, Any], league: str, season: int, source_file: str = ""
) -> tuple[dict[str, Any], list[dict[str, Any]]] | None:
    """Audit one finished match. Return None when no usable final score exists."""
    if not match.get("matchIsFinished"):
        return None

    final = select_final_result(match)
    if final is None:
        return None

    final_home = _int(final.get("pointsTeam1"))
    final_away = _int(final.get("pointsTeam2"))
    if final_home is None or final_away is None:
        return None

    goals_raw = match.get("goals")
    goals = goals_raw if isinstance(goals_raw, list) else []
    expected_goals = final_home + final_away
    event_count = len(goals)
    difference = event_count - expected_goals

    home = match.get("team1") or {}
    away = match.get("team2") or {}
    home_team_id = _int(home.get("teamId"))
    away_team_id = _int(away.get("teamId"))

    goal_ids = [_int(event.get("goalID")) for event in goals]
    id_counts = Counter(goal_id for goal_id in goal_ids if goal_id is not None)
    duplicate_goal_ids = {goal_id for goal_id, count in id_counts.items() if count > 1}

    score_state_counts = Counter(
        _score(event) for event in goals
        if None not in _score(event)
    )

    event_rows: list[dict[str, Any]] = []
    for event in goals:
        status, reasons = classify_goal_event(
            event=event,
            goals=goals,
            final_home=final_home,
            final_away=final_away,
            score_state_counts=score_state_counts,
            duplicate_goal_ids=duplicate_goal_ids,
            home_team_id=home_team_id,
            away_team_id=away_team_id,
        )
        score_home, score_away = _score(event)
        event_rows.append({
            "source_file": source_file,
            "league": league,
            "season": season,
            "match_id": _int(match.get("matchID")),
            "goal_id": _int(event.get("goalID")),
            "goal_minute": _goal_minute(event.get("matchMinute")),
            "scorer_name": event.get("goalGetterName"),
            "scorer_id": _int(event.get("goalGetterID")),
            "scoring_team_id": _int(event.get("scoringTeamId")),
            "score_home_after": score_home,
            "score_away_after": score_away,
            "is_own_goal": bool(event.get("isOwnGoal")),
            "is_penalty": bool(event.get("isPenalty")),
            "is_overtime": bool(event.get("isOvertime")),
            "event_quality_status": status,
            "review_reasons": reasons,
        })

    # Compare the last timed score snapshot with the selected final result.
    # It is a review signal only; it does not replace the source result.
    timed_events = [
        ( _goal_minute(event.get("matchMinute")), _int(event.get("goalID")), _score(event))
        for event in goals
        if _goal_minute(event.get("matchMinute")) is not None
        and None not in _score(event)
    ]
    last_timed_score = None
    if timed_events:
        last_timed_score = max(
            timed_events,
            key=lambda item: (item[0], item[1] if item[1] is not None else -1),
        )[2]

    last_timed_matches_final = (
        None if last_timed_score is None
        else last_timed_score == (final_home, final_away)
    )

    # A finished 0-0 draw with an empty goal list is complete and valid.
    # Do not classify it as missing goal data: no goals were scored.
    if expected_goals == 0 and event_count == 0:
        count_status = "VALID_ZERO_ZERO_NO_GOAL_EVENTS"
    elif event_count == 0 and expected_goals > 0:
        count_status = "SCORING_MATCH_WITH_NO_EVENTS"
    elif event_count < expected_goals:
        count_status = "FEWER_EVENTS_THAN_FINAL_GOALS"
    elif event_count > expected_goals:
        count_status = "MORE_EVENTS_THAN_FINAL_GOALS"
    else:
        count_status = "EVENT_COUNT_MATCHES_FINAL_SCORE"

    match_row = {
        "source_file": source_file,
        "league": league,
        "season": season,
        "match_id": _int(match.get("matchID")),
        "match_date": match.get("matchDateTimeUTC") or match.get("matchDateTime"),
        "matchday": (match.get("group") or {}).get("groupOrderID"),
        "home_team": home.get("teamName"),
        "away_team": away.get("teamName"),
        "home_team_id": home_team_id,
        "away_team_id": away_team_id,
        "source_final_home": final_home,
        "source_final_away": final_away,
        "expected_goal_events": expected_goals,
        "raw_goal_event_count": event_count,
        "event_count_difference": difference,
        "is_valid_goalless_match": expected_goals == 0 and event_count == 0,
        "count_status": count_status,
        "last_timed_goal_score": (
            f"{last_timed_score[0]}-{last_timed_score[1]}"
            if last_timed_score is not None else ""
        ),
        "last_timed_score_matches_final": last_timed_matches_final,
        "final_result_review_candidate": last_timed_matches_final is False,
        "duplicate_goal_id_count": sum(count - 1 for count in id_counts.values() if count > 1),
        "duplicate_score_state_extra_count": sum(
            count - 1 for count in score_state_counts.values() if count > 1
        ),
        "events_with_incomplete_metadata": sum(
            row["event_quality_status"] == "INCOMPLETE_EVENT_METADATA_REVIEW"
            for row in event_rows
        ),
        "events_flagged_for_review": sum(
            row["event_quality_status"] != "STRUCTURALLY_CONSISTENT_CANDIDATE"
            for row in event_rows
        ),
    }
    return match_row, event_rows
