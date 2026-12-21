from datetime import datetime, timezone
import pandas as pd
from src.analytics.standings import calculate_standings


def test_standings_are_hand_calculated(sample_matches_df):
    table = calculate_standings(sample_matches_df)
    # Team 1: win + draw = 4 points, 3 GF, 1 GA.
    team1 = table.loc[table.team_id == 1].iloc[0]
    assert team1.points == 4
    assert team1.gf == 3
    assert team1.ga == 1
    # Team 3: win + draw = 4 points; GD=+1, GF=2.
    team3 = table.loc[table.team_id == 3].iloc[0]
    assert team3.points == 4
    assert team3.gd == 1


def test_unfinished_match_is_not_counted(sample_matches_df):
    table = calculate_standings(sample_matches_df)
    assert table.played.sum() == 6


def test_standings_empty():
    cols = ["is_finished", "home_goals_ft", "away_goals_ft", "home_team_id", "away_team_id"]
    table = calculate_standings(pd.DataFrame(columns=cols))
    assert table.empty


def test_exact_standings_ties_share_rank():
    matches = pd.DataFrame([
        {"match_id": 1, "home_team_id": 1, "away_team_id": 2, "home_goals_ft": 1, "away_goals_ft": 0, "is_finished": True},
        {"match_id": 2, "home_team_id": 3, "away_team_id": 4, "home_goals_ft": 1, "away_goals_ft": 0, "is_finished": True},
        {"match_id": 3, "home_team_id": 2, "away_team_id": 1, "home_goals_ft": 1, "away_goals_ft": 0, "is_finished": True},
        {"match_id": 4, "home_team_id": 4, "away_team_id": 3, "home_goals_ft": 1, "away_goals_ft": 0, "is_finished": True},
    ])
    table = calculate_standings(matches)
    # All four teams are 3 points, one goal for, one against: exact tie, shared rank 1.
    assert set(table["rank"]) == {1}


def test_time_machine_excludes_postponed_fixture_played_after_selected_round(sample_matches_df):
    from src.analytics.standings import matches_as_of_matchday

    matches = sample_matches_df.copy()
    matches["matchday"] = [1, 2, 1, 3]
    matches["kickoff_utc"] = pd.to_datetime([
        "2024-08-01T15:30:00Z", "2024-08-02T15:30:00Z",
        "2024-08-10T15:30:00Z", "2024-08-20T15:30:00Z",
    ], utc=True)
    matches.loc[matches.match_id == 3, "home_goals_ft"] = 9
    matches.loc[matches.match_id == 3, "away_goals_ft"] = 0
    as_of = matches_as_of_matchday(matches, 2)
    assert set(as_of.match_id) == {1, 2}


def test_time_machine_caps_earlier_round_cutoff_before_next_round(sample_matches_df):
    from src.analytics.standings import matchday_cutoff, matches_as_of_matchday

    matches = sample_matches_df.copy()
    matches["matchday"] = [1, 2, 1, 3]
    matches["kickoff_utc"] = pd.to_datetime([
        "2024-08-01T15:30:00Z", "2024-08-02T15:30:00Z",
        "2024-08-10T15:30:00Z", "2024-08-20T15:30:00Z",
    ], utc=True)
    cutoff = matchday_cutoff(matches, 1)
    assert cutoff == pd.Timestamp("2024-08-02T15:29:59.999999Z")
    as_of = matches_as_of_matchday(matches, 1)
    assert set(as_of.match_id) == {1}
