from pathlib import Path

import pandas as pd

from app_pages.match_centre_logic import enrich_goal_events, goal_minute_label

ROOT = Path(__file__).resolve().parents[2]


def _events():
    return pd.DataFrame([
        {"goal_id": 1, "minute": 8, "scorer_name": "Home scorer", "scoring_team_id": 10,
         "score_home_after": 1, "score_away_after": 0, "is_penalty": False,
         "is_own_goal": False, "is_overtime": False, "event_comment": None},
        {"goal_id": 2, "minute": 31, "scorer_name": "Away scorer", "scoring_team_id": 20,
         "score_home_after": 1, "score_away_after": 1, "is_penalty": True,
         "is_own_goal": False, "is_overtime": False, "event_comment": None},
        {"goal_id": 3, "minute": 77, "scorer_name": "Home scorer", "scoring_team_id": 10,
         "score_home_after": 2, "score_away_after": 1, "is_penalty": False,
         "is_own_goal": False, "is_overtime": True, "event_comment": "late winner"},
    ])


def test_goal_events_are_credited_using_source_team_ids_and_markers():
    result = enrich_goal_events(_events(), home_team_id=10, away_team_id=20)
    assert result.scoring_side.tolist() == ["Home", "Away", "Home"]
    assert result.event_type.tolist() == ["Goal", "Penalty", "Goal"]
    assert result.score_after.tolist() == ["1–0", "1–1", "2–1"]
    assert "added time" in result.iloc[2].minute_label


def test_missing_team_ids_use_running_score_deltas_without_guessing():
    events = _events()
    events["scoring_team_id"] = None
    result = enrich_goal_events(events, home_team_id=10, away_team_id=20)
    assert result.scoring_side.tolist() == ["Home", "Away", "Home"]


def test_incomplete_running_score_does_not_invent_scoring_side():
    events = _events().iloc[[1]].copy()
    events["scoring_team_id"] = None
    result = enrich_goal_events(events, home_team_id=10, away_team_id=20)
    assert result.scoring_side.tolist() == ["Unknown"]
    assert result.score_after.tolist() == ["1–1"]


def test_minute_label_handles_missing_and_added_time():
    assert goal_minute_label({"minute": None, "is_overtime": False}) == "Minute unavailable"
    assert goal_minute_label({"minute": 90, "is_overtime": True}) == "90′ · added time"


def test_both_fixture_pages_use_shared_visual_match_centre():
    explorer = (ROOT / "analysis_pages" / "9_Historical_Match_Explorer.py").read_text(encoding="utf-8")
    matchday = (ROOT / "analysis_pages" / "13_Matchday_Fixtures.py").read_text(encoding="utf-8")
    helper = (ROOT / "app_pages" / "match_centre.py").read_text(encoding="utf-8")
    assert "render_match_centre(" in explorer
    assert "render_match_centre(" in matchday
    assert "bmi-mc-shell" in helper and "bmi-mc-scoreline" in helper
    assert "Goal timeline" in helper and "Match records" in helper
    assert "fact_goal" in helper and "fact_match_result" in helper
    assert "possession" in helper.lower()  # explicit data-availability caveat


def test_visuals_use_only_source_recorded_match_metrics():
    helper = (ROOT / "app_pages" / "match_centre.py").read_text(encoding="utf-8").lower()
    assert "shots" in helper and "possession" in helper and "corners" in helper
    assert "not displayed" in helper
    assert "scorer_name" in helper and "score_home_after" in helper
