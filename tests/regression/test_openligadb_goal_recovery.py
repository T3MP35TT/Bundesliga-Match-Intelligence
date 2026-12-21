from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scripts.backfill_missing_goal_events import (
    discover_missing_goal_matches,
    recover_missing_goal_events,
)


def make_match(match_id: int, home: int, away: int, goals=None, *, finished=True, group=4):
    return {
        "matchID": match_id,
        "matchIsFinished": finished,
        "matchDateTimeUTC": "2025-01-01T15:30:00Z",
        "group": {"groupOrderID": group},
        "team1": {"teamId": 1, "teamName": "Home"},
        "team2": {"teamId": 2, "teamName": "Away"},
        "matchResults": [{
            "resultName": "Endergebnis",
            "resultTypeKind": "After90Minutes",
            "pointsTeam1": home,
            "pointsTeam2": away,
            "resultOrderID": 1,
        }],
        "goals": [] if goals is None else goals,
    }


def goal(goal_id=10):
    return {
        "goalID": goal_id,
        "matchMinute": 20,
        "goalGetterID": 100,
        "goalGetterName": "Scorer",
        "scoringTeamId": 1,
        "scoreTeam1": 1,
        "scoreTeam2": 0,
    }


class FakeClient:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def get_json(self, path, *, use_cache=True):
        self.calls.append(path)
        value = self.responses.get(path, [])
        if isinstance(value, Exception):
            raise value
        return value


def write_raw(raw_dir: Path, matches):
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / "bl1_2024.json").write_text(
        json.dumps(matches), encoding="utf-8"
    )


def test_discovery_skips_0_0_draw_and_includes_scoring_match_without_events(tmp_path):
    raw_dir = tmp_path / "raw"
    write_raw(raw_dir, [
        make_match(1, 0, 0),
        make_match(2, 1, 0),
        make_match(3, 2, 0, [goal()]),
        make_match(4, 1, 0, finished=False),
    ])

    targets = discover_missing_goal_matches(raw_dir, ("bl1",), (2024,))

    assert [row["match_id"] for row in targets] == [2]


def test_season_endpoint_recovers_events_without_fallback_calls(tmp_path):
    raw_dir = tmp_path / "raw"
    output_dir = tmp_path / "reports"
    local = make_match(2, 1, 0)
    write_raw(raw_dir, [local])

    api_match = make_match(2, 1, 0, [goal(99)])
    client = FakeClient({"getmatchdata/bl1/2024": [api_match]})

    result = recover_missing_goal_events(
        client, raw_dir, output_dir, ("bl1",), (2024,)
    )

    assert result["targets"] == 1
    assert result["recovered_matches"] == 1
    assert result["recovered_events"] == 1
    assert client.calls == ["getmatchdata/bl1/2024"]
    assert (raw_dir.parent / "processed/goal_event_recovery/api_recovery/recovered_match_candidates.json").exists()
    assert (raw_dir / "bl1_2024.json").read_text(encoding="utf-8") == json.dumps([local])


def test_matchday_endpoint_is_used_when_season_endpoint_has_no_events(tmp_path):
    raw_dir = tmp_path / "raw"
    output_dir = tmp_path / "reports"
    write_raw(raw_dir, [make_match(2, 1, 0, group=4)])

    api_match = make_match(2, 1, 0, [goal(99)], group=4)
    client = FakeClient({
        "getmatchdata/bl1/2024": [make_match(2, 1, 0, group=4)],
        "getmatchdata/bl1/2024/4": [api_match],
    })

    result = recover_missing_goal_events(
        client, raw_dir, output_dir, ("bl1",), (2024,)
    )

    assert result["recovered_matches"] == 1
    assert result["status_counts"]["API_RETURNED_GOAL_EVENTS"] == 1
    assert client.calls == ["getmatchdata/bl1/2024", "getmatchdata/bl1/2024/4"]


def test_single_match_endpoint_is_last_fallback(tmp_path):
    raw_dir = tmp_path / "raw"
    output_dir = tmp_path / "reports"
    write_raw(raw_dir, [make_match(2, 1, 0, group=4)])

    api_match = make_match(2, 1, 0, [goal(99)], group=4)
    client = FakeClient({
        "getmatchdata/bl1/2024": [make_match(2, 1, 0, group=4)],
        "getmatchdata/bl1/2024/4": [make_match(2, 1, 0, group=4)],
        "getmatchdata/2": api_match,
    })

    result = recover_missing_goal_events(
        client, raw_dir, output_dir, ("bl1",), (2024,)
    )

    assert result["recovered_matches"] == 1
    assert result["recovered_events"] == 1
    assert client.calls == [
        "getmatchdata/bl1/2024",
        "getmatchdata/bl1/2024/4",
        "getmatchdata/2",
    ]


def test_no_api_events_are_reported_without_modifying_raw(tmp_path):
    raw_dir = tmp_path / "raw"
    output_dir = tmp_path / "reports"
    local = make_match(2, 1, 0)
    write_raw(raw_dir, [local])
    original = (raw_dir / "bl1_2024.json").read_text(encoding="utf-8")

    client = FakeClient({
        "getmatchdata/bl1/2024": [make_match(2, 1, 0)],
        "getmatchdata/bl1/2024/4": [make_match(2, 1, 0)],
        "getmatchdata/2": make_match(2, 1, 0),
    })

    result = recover_missing_goal_events(
        client, raw_dir, output_dir, ("bl1",), (2024,)
    )

    assert result["recovered_matches"] == 0
    assert result["recovered_events"] == 0
    assert result["status_counts"]["NO_GOAL_EVENTS_RETURNED_BY_ANY_ENDPOINT"] == 1
    assert (raw_dir / "bl1_2024.json").read_text(encoding="utf-8") == original


def test_api_errors_are_reported_and_other_stages_continue(tmp_path):
    raw_dir = tmp_path / "raw"
    output_dir = tmp_path / "reports"
    write_raw(raw_dir, [make_match(2, 1, 0, group=4)])

    client = FakeClient({
        "getmatchdata/bl1/2024": RuntimeError("temporary API failure"),
        "getmatchdata/bl1/2024/4": [make_match(2, 1, 0)],
        "getmatchdata/2": RuntimeError("not found"),
    })

    result = recover_missing_goal_events(
        client, raw_dir, output_dir, ("bl1",), (2024,)
    )

    assert result["status_counts"]["NO_EVENTS_RETURNED_API_ERRORS_OCCURRED"] == 1
    assert result["request_counts"]["season_endpoint_errors"] == 1
    assert result["request_counts"]["match_id_endpoint_errors"] == 1


def test_default_fast_recovery_skips_individual_match_requests(tmp_path):
    raw_dir = tmp_path / "raw"
    output_dir = tmp_path / "reports"
    write_raw(raw_dir, [make_match(2, 1, 0, group=4)])

    client = FakeClient({
        "getmatchdata/bl1/2024": [make_match(2, 1, 0, group=4)],
        "getmatchdata/bl1/2024/4": [make_match(2, 1, 0, group=4)],
        "getmatchdata/2": [make_match(2, 1, 0, [goal(99)], group=4)],
    })

    result = recover_missing_goal_events(
        client, raw_dir, output_dir, ("bl1",), (2024,), include_match_id=False
    )

    assert result["recovered_matches"] == 0
    assert client.calls == ["getmatchdata/bl1/2024", "getmatchdata/bl1/2024/4"]
    assert result["request_counts"]["match_id_endpoint_skipped"] == 1


def test_successful_api_responses_are_reused_after_restart(tmp_path):
    raw_dir = tmp_path / "raw"
    output_dir = tmp_path / "reports"
    write_raw(raw_dir, [make_match(2, 1, 0)])

    api_match = make_match(2, 1, 0, [goal(99)])
    first_client = FakeClient({"getmatchdata/bl1/2024": [api_match]})
    first = recover_missing_goal_events(
        first_client, raw_dir, output_dir, ("bl1",), (2024,), include_match_id=False
    )
    assert first["recovered_events"] == 1
    assert len(first_client.calls) == 1

    second_client = FakeClient({})
    second = recover_missing_goal_events(
        second_client, raw_dir, output_dir, ("bl1",), (2024,), include_match_id=False
    )
    assert second["recovered_events"] == 1
    assert second_client.calls == []
    assert second["request_counts"]["season_endpoint_checkpoint_hits"] == 1
