from src.quality.goal_event_audit import audit_match


def _match(final_home, final_away, goals, match_id=1):
    return {
        "matchID": match_id,
        "matchIsFinished": True,
        "matchDateTimeUTC": "2024-01-01T15:30:00Z",
        "team1": {"teamId": 10, "teamName": "Home"},
        "team2": {"teamId": 20, "teamName": "Away"},
        "matchResults": [{
            "resultName": "Endergebnis",
            "resultTypeKind": "After90Minutes",
            "resultTypeID": 2,
            "pointsTeam1": final_home,
            "pointsTeam2": final_away,
        }],
        "goals": goals,
    }


def _goal(goal_id, minute, scorer_id, scorer, team, home, away, **extra):
    return {
        "goalID": goal_id,
        "matchMinute": minute,
        "goalGetterID": scorer_id,
        "goalGetterName": scorer,
        "scoringTeamId": team,
        "scoreTeam1": home,
        "scoreTeam2": away,
        "isOwnGoal": False,
        **extra,
    }


def test_audit_preserves_and_flags_empty_placeholder():
    goals = [
        _goal(1, 12, 100, "Scorer", 10, 1, 0),
        _goal(2, None, 0, "", None, 0, 0),
    ]
    match, events = audit_match(_match(1, 0, goals), "bl1", 2024)
    assert match["raw_goal_event_count"] == 2
    assert len(events) == 2
    assert events[1]["event_quality_status"] == "EMPTY_PLACEHOLDER_CANDIDATE"


def test_same_scorer_same_minute_zero_zero_record_is_flagged():
    goals = [
        _goal(1, 52, 2006, "Joselu", None, 0, 0),
        _goal(2, 52, 2006, "Joselu", 10, 1, 0),
    ]
    _, events = audit_match(_match(1, 0, goals), "bl1", 2024)
    assert events[0]["event_quality_status"] == "SUPERSEDED_EVENT_CANDIDATE"
    assert events[1]["event_quality_status"] == "STRUCTURALLY_CONSISTENT_CANDIDATE"


def test_duplicate_running_score_states_are_flagged():
    goals = [
        _goal(1, 15, 100, "First", 10, 1, 0),
        _goal(2, None, 0, "", 10, 1, 0),
    ]
    _, events = audit_match(_match(1, 0, goals), "bl1", 2024)
    assert all(row["event_quality_status"] == "DUPLICATE_SCORE_STATE_REVIEW" for row in events)


def test_source_final_result_conflict_is_reported_not_corrected():
    goals = [
        _goal(1, 4, 18515, "M. Halstenberg", 10, 1, 0),
        _goal(2, 90, 20356, "A. Grimaldi", 20, 1, 1),
    ]
    match, events = audit_match(_match(0, 0, goals, 72632), "bl2", 2024)
    assert match["source_final_home"] == 0
    assert match["source_final_away"] == 0
    assert match["final_result_review_candidate"] is True
    assert match["last_timed_goal_score"] == "1-1"
    assert len(events) == 2
    assert all(row["event_quality_status"] == "SCORE_EXCEEDS_FINAL_REVIEW" for row in events)


def test_unfinished_matches_are_not_included():
    match = _match(0, 0, [])
    match["matchIsFinished"] = False
    assert audit_match(match, "bl1", 2024) is None


def test_finished_zero_zero_draw_without_goal_events_is_valid():
    match, events = audit_match(_match(0, 0, []), "bl1", 2024)

    assert match["count_status"] == "VALID_ZERO_ZERO_NO_GOAL_EVENTS"
    assert match["is_valid_goalless_match"] is True
    assert match["expected_goal_events"] == 0
    assert match["raw_goal_event_count"] == 0
    assert match["event_count_difference"] == 0
    assert match["final_result_review_candidate"] is False
    assert events == []


def test_finished_draw_with_goals_but_no_goal_records_is_incomplete():
    match, events = audit_match(_match(1, 1, []), "bl1", 2024)

    assert match["count_status"] == "SCORING_MATCH_WITH_NO_EVENTS"
    assert match["is_valid_goalless_match"] is False
    assert match["expected_goal_events"] == 2
    assert match["raw_goal_event_count"] == 0
    assert events == []
