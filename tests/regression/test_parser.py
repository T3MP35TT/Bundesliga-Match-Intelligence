from src.transform.parser import parse_match, parse_season, parse_official_table, matchday_id, _parse_datetime


def test_parser_uses_result_type_not_array_position(sample_match_json):
    match, _, _, _ = parse_match(sample_match_json, "bl1", 2024)
    assert match["home_goals_ft"] == 2
    assert match["away_goals_ft"] == 0
    assert match["home_goals_ht"] == 0
    assert match["away_goals_ht"] == 0


def test_parser_preserves_zero_and_missing_attendance(sample_match_json):
    sample_match_json["numberOfViewers"] = 0
    match, _, _, _ = parse_match(sample_match_json, "bl1", 2024)
    assert match["attendance"] == 0
    sample_match_json["numberOfViewers"] = None
    match, _, _, _ = parse_match(sample_match_json, "bl1", 2024)
    assert match["attendance"] is None


def test_parser_flattens_team_venue_and_goals(sample_match_json):
    match, teams, venues, goals = parse_match(sample_match_json, "bl1", 2024)
    assert len(teams) == 2
    assert len(venues) == 1
    assert len(goals) == 2
    assert goals[1]["is_penalty"] is True
    assert goals[1]["score_home_after"] == 2


def test_parse_season_deduplicates_ids(sample_match_json):
    parsed = parse_season([sample_match_json, sample_match_json], "bl1", 2024)
    assert len(parsed["matches"]) == 1
    assert len(parsed["teams"]) == 2
    assert len(parsed["goals"]) == 2


def test_matchday_id(sample_match_json):
    assert matchday_id(sample_match_json) == 1


def test_parser_rejects_missing_kickoff(sample_match_json):
    sample_match_json["matchDateTimeUTC"] = None
    sample_match_json["matchDateTime"] = None
    try:
        parse_match(sample_match_json, "bl1", 2024)
    except ValueError as exc:
        assert "kickoff" in str(exc)
    else:
        raise AssertionError("Expected missing kickoff to fail explicitly")


def test_official_table_parser():
    rows = [{"teamInfoId": 10, "points": 70, "rank": 1, "matches": 34,
             "goals": 80, "opponentGoals": 25, "won": 22, "draw": 4, "lost": 8}]
    parsed = parse_official_table(rows, "bl1", 2024)
    assert parsed[0]["team_id"] == 10
    assert parsed[0]["official_points"] == 70
    assert parsed[0]["official_goals_against"] == 25


def test_parser_does_not_silently_drop_goal_without_id(sample_match_json):
    sample_match_json["goals"][0]["goalID"] = None
    try:
        parse_match(sample_match_json, "bl1", 2024)
    except ValueError as exc:
        assert "goalID" in str(exc)
    else:
        raise AssertionError("Expected missing goalID to fail explicitly")


def test_official_table_parser_marks_all_zero_snapshot_unusable():
    rows = [
        {"teamInfoId": 80, "points": 0, "matches": 0, "won": 0, "draw": 0,
         "lost": 0, "goals": 0, "opponentGoals": 0, "goalDiff": 0},
        {"teamInfoId": 23, "points": 0, "matches": 0, "won": 0, "draw": 0,
         "lost": 0, "goals": 0, "opponentGoals": 0, "goalDiff": 0},
    ]
    parsed = parse_official_table(rows, "bl2", 2010)
    assert len(parsed) == 2
    assert all(row["official_data_status"] == "SOURCE_UNUSABLE_ALL_ZERO" for row in parsed)
    assert all(row["official_points"] == 0 for row in parsed)  # raw source value preserved


def test_official_table_parser_keeps_populated_snapshot_valid_and_rank_optional():
    rows = [{
        "teamInfoId": 10, "points": 70, "matches": 34, "won": 22,
        "draw": 4, "lost": 8, "goals": 80, "opponentGoals": 25,
        "goalDiff": 55,
    }]
    parsed = parse_official_table(rows, "bl1", 2024)
    assert parsed[0]["official_data_status"] == "VALID"
    # The documented OpenLigaDB table response does not include a rank field.
    assert parsed[0]["official_rank"] is None


def test_goal_schema_fields_keep_source_team_and_reconstruction_flag(sample_match_json):
    sample_match_json["goals"][0]["scoringTeamId"] = 10
    sample_match_json["goals"][0]["scoreTeam1"] = None
    sample_match_json["goals"][0]["scoreTeam2"] = None
    _, _, _, goals = parse_match(sample_match_json, "bl1", 2024)
    assert goals[0]["scoring_team_id"] == 10
    assert goals[0]["score_home_after"] == 1
    assert goals[0]["score_away_after"] == 0
    assert goals[0]["score_is_reconstructed"] is True


def test_goal_score_is_not_invented_without_known_scoring_team(sample_match_json):
    sample_match_json["goals"][0]["scoringTeamId"] = None
    sample_match_json["goals"][0]["scoreTeam1"] = None
    sample_match_json["goals"][0]["scoreTeam2"] = None
    _, _, _, goals = parse_match(sample_match_json, "bl1", 2024)
    assert goals[0]["score_home_after"] is None
    assert goals[0]["score_away_after"] is None
    assert goals[0]["score_is_reconstructed"] is False


def test_naive_german_local_kickoff_converts_to_utc_with_dst(sample_match_json):
    sample_match_json["matchDateTimeUTC"] = None
    sample_match_json["matchDateTime"] = "2024-08-16T20:30:00"
    sample_match_json["timeZoneID"] = "W. Europe Standard Time"
    match, _, _, _ = parse_match(sample_match_json, "bl1", 2024)
    assert match["kickoff_utc"].isoformat() == "2024-08-16T18:30:00+00:00"


def test_naive_timestamp_without_timezone_is_not_assumed_utc():
    assert _parse_datetime("2024-08-16T20:30:00") is None
