import importlib.util
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
PARSER_PATH = PROJECT_ROOT / "src" / "transform" / "parser.py"
SPEC = importlib.util.spec_from_file_location("goal_minute_parser_under_test", PARSER_PATH)
PARSER = importlib.util.module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
SPEC.loader.exec_module(PARSER)
parse_match = PARSER.parse_match


def _parse_one_goal(raw_minute):
    match = {
        "matchID": 10578,
        "matchDateTimeUTC": "2011-02-21T19:15:00Z",
        "team1": {"teamId": 107, "teamName": "Home"},
        "team2": {"teamId": 1, "teamName": "Away"},
        "goals": [{
            "goalID": 4441,
            "matchMinute": raw_minute,
            "goalGetterID": 1340,
            "goalGetterName": "Schäffler",
            "scoringTeamId": 107,
            "scoreTeam1": 1,
            "scoreTeam2": 0,
            "isOvertime": False,
        }],
    }
    return parse_match(match, "bl2", 2010)[3][0]["minute"]


def test_legacy_90_plus_one_minute_is_normalized():
    assert _parse_one_goal(901) == 91


def test_legacy_added_time_is_normalized_in_both_halves():
    assert _parse_one_goal(451) == 46
    assert _parse_one_goal(459) == 54
    assert _parse_one_goal(902) == 92
    assert _parse_one_goal(910) == 100


def test_normal_goal_minutes_are_unchanged():
    assert _parse_one_goal(90) == 90
    assert _parse_one_goal(96) == 96


def test_missing_goal_minute_remains_null():
    assert _parse_one_goal(None) is None


def test_legacy_injury_time_upper_boundary_and_invalid_values_are_not_hidden():
    assert _parse_one_goal(940) == 130
    assert _parse_one_goal(941) == 941
    assert _parse_one_goal(900) == 900
