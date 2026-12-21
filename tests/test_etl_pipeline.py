"""MAIN PROJECT TEST SUITE: parser and ETL data-shape checks."""
from __future__ import annotations

from src.transform.parser import parse_match, parse_season, _goal_minute


def test_parser_extracts_match_team_venue_and_goal_records(sample_match_json):
    match, teams, venues, goals = parse_match(sample_match_json, "bl1", 2024)
    assert match["match_id"] == 700001
    assert (match["home_goals_ft"], match["away_goals_ft"]) == (2, 0)
    assert len(teams) == 2
    assert len(venues) == 1
    assert len(goals) == 2


def test_season_parser_deduplicates_match_ids(sample_match_json):
    parsed = parse_season([sample_match_json, sample_match_json], "bl1", 2024)
    assert len(parsed["matches"]) == 1
    assert len(parsed["goals"]) == 2


def test_legacy_stoppage_time_is_normalized():
    assert _goal_minute(901) == 91
    assert _goal_minute(907) == 97
    assert _goal_minute(None) is None
