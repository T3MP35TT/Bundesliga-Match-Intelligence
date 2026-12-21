from datetime import datetime, timezone
import pandas as pd
import pytest


@pytest.fixture
def sample_match_json():
    return {
        "matchID": 700001,
        "matchDateTimeUTC": "2024-08-16T18:30:00Z",
        "lastUpdateDateTime": "2024-08-16T20:30:00Z",
        "matchIsFinished": True,
        "group": {"groupOrderID": 1, "groupName": "1. Spieltag"},
        "team1": {"teamId": 10, "teamName": "Home FC", "shortName": "HOME", "teamIconUrl": None},
        "team2": {"teamId": 20, "teamName": "Away FC", "shortName": "AWAY", "teamIconUrl": None},
        "location": {"locationID": 3, "locationCity": "Berlin", "locationStadium": "Example Arena"},
        "numberOfViewers": None,
        # Deliberately reversed order: the parser must use resultTypeID, not array position.
        "matchResults": [
            {"resultName": "Endergebnis", "pointsTeam1": 2, "pointsTeam2": 0, "resultOrderID": 2, "resultTypeID": 2},
            {"resultName": "Halbzeit", "pointsTeam1": 0, "pointsTeam2": 0, "resultOrderID": 1, "resultTypeID": 1},
        ],
        "goals": [
            {"goalID": 1, "matchMinute": 61, "goalGetterID": 100, "goalGetterName": "A Player", "scoreTeam1": 1, "scoreTeam2": 0, "isPenalty": False, "isOwnGoal": False, "isOvertime": False},
            {"goalID": 2, "matchMinute": 88, "goalGetterID": 101, "goalGetterName": "B Player", "scoreTeam1": 2, "scoreTeam2": 0, "isPenalty": True, "isOwnGoal": False, "isOvertime": False},
        ],
    }


@pytest.fixture
def sample_matches_df():
    return pd.DataFrame([
        {"match_id": 1, "league_shortcut": "bl1", "season_start_year": 2024, "matchday": 1,
         "kickoff_utc": datetime(2024, 8, 1, tzinfo=timezone.utc), "home_team_id": 1, "away_team_id": 2,
         "home_goals_ft": 2, "away_goals_ft": 0, "is_finished": True},
        {"match_id": 2, "league_shortcut": "bl1", "season_start_year": 2024, "matchday": 1,
         "kickoff_utc": datetime(2024, 8, 2, tzinfo=timezone.utc), "home_team_id": 3, "away_team_id": 1,
         "home_goals_ft": 1, "away_goals_ft": 1, "is_finished": True},
        {"match_id": 3, "league_shortcut": "bl1", "season_start_year": 2024, "matchday": 2,
         "kickoff_utc": datetime(2024, 8, 8, tzinfo=timezone.utc), "home_team_id": 2, "away_team_id": 3,
         "home_goals_ft": 0, "away_goals_ft": 1, "is_finished": True},
        {"match_id": 4, "league_shortcut": "bl1", "season_start_year": 2024, "matchday": 3,
         "kickoff_utc": datetime(2024, 8, 15, tzinfo=timezone.utc), "home_team_id": 1, "away_team_id": 3,
         "home_goals_ft": None, "away_goals_ft": None, "is_finished": False},
    ])
