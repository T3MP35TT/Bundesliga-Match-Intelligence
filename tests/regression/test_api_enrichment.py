from src.transform.parser import parse_match, parse_match_results, parse_result_type_catalog, parse_season


def test_match_parser_retains_group_league_timezone_and_team_identity(sample_match_json):
    sample_match_json["leagueId"] = 4500
    sample_match_json["leagueName"] = "1. Bundesliga 2024/25"
    sample_match_json["leagueSeason"] = 2024
    sample_match_json["timeZoneID"] = "W. Europe Standard Time"
    sample_match_json["group"].update({"groupID": 9981, "groupName": "1. Spieltag"})
    sample_match_json["team1"].update({"teamGroupName": "Germany", "tla": "HOM", "wikidataId": "Q123"})

    match, teams, _, _ = parse_match(sample_match_json, "bl1", 2024)

    assert match["source_league_id"] == 4500
    assert match["source_league_name"] == "1. Bundesliga 2024/25"
    assert match["group_id"] == 9981
    assert match["group_name"] == "1. Spieltag"
    assert match["timezone_id"] == "W. Europe Standard Time"
    home = next(row for row in teams if row["team_id"] == 10)
    assert home["tla"] == "HOM"
    assert home["wikidata_id"] == "Q123"
    assert home["team_group_name"] == "Germany"


def test_result_type_kind_selects_regular_time_score_and_preserves_every_stage(sample_match_json):
    sample_match_json["matchResults"] = [
        {"resultID": 1, "resultName": "Half time", "pointsTeam1": 1, "pointsTeam2": 0,
         "resultOrderID": 1, "resultTypeID": 1, "resultTypeKind": "HalfTime"},
        {"resultID": 2, "resultName": "After 90 minutes", "pointsTeam1": 1, "pointsTeam2": 1,
         "resultOrderID": 2, "resultTypeID": 2, "resultTypeKind": "After90Minutes"},
        {"resultID": 3, "resultName": "After extra time", "pointsTeam1": 2, "pointsTeam2": 1,
         "resultOrderID": 3, "resultTypeID": 3, "resultTypeKind": "AfterExtraTime"},
        {"resultID": 4, "resultName": "After penalties", "pointsTeam1": 5, "pointsTeam2": 4,
         "resultOrderID": 4, "resultTypeID": 4, "resultTypeKind": "AfterPenalties"},
    ]

    match, _, _, _ = parse_match(sample_match_json, "bl1", 2024)
    stages = parse_match_results(sample_match_json)

    assert (match["home_goals_ht"], match["away_goals_ht"]) == (1, 0)
    assert (match["home_goals_ft"], match["away_goals_ft"]) == (1, 1)
    assert [row["result_type_kind"] for row in stages] == [
        "HalfTime", "After90Minutes", "AfterExtraTime", "AfterPenalties"
    ]
    assert stages[-1]["home_points"] == 5


def test_legacy_unknown_result_kind_still_falls_back_to_semantic_name(sample_match_json):
    sample_match_json["matchResults"][0]["resultTypeKind"] = "Unknown"
    sample_match_json["matchResults"][1]["resultTypeKind"] = "Unknown"
    match, _, _, _ = parse_match(sample_match_json, "bl1", 2024)
    assert (match["home_goals_ft"], match["away_goals_ft"]) == (2, 0)
    assert (match["home_goals_ht"], match["away_goals_ht"]) == (0, 0)


def test_parse_season_builds_matchday_and_competition_reference_rows(sample_match_json):
    sample_match_json["leagueId"] = 4500
    sample_match_json["leagueName"] = "1. Bundesliga 2024/25"
    sample_match_json["leagueSeason"] = 2024
    sample_match_json["group"].update({"groupID": 9981, "groupName": "1. Spieltag"})
    parsed = parse_season([sample_match_json], "bl1", 2024)

    assert parsed["groups"] == [{
        "league_shortcut": "bl1", "season_start_year": 2024,
        "group_order_id": 1, "group_id": 9981,
        "group_name": "1. Spieltag", "raw_record": sample_match_json["group"],
    }]
    assert parsed["competition_season"][0]["source_league_id"] == 4500
    assert parsed["match_results"]
    assert parsed["result_types"] == []  # only getresulttypes defines global ID-to-kind mappings


def test_goal_comment_is_preserved(sample_match_json):
    sample_match_json["goals"][0]["comment"] = "Late winning goal"
    _, _, _, goals = parse_match(sample_match_json, "bl1", 2024)
    assert goals[0]["event_comment"] == "Late winning goal"


def test_global_result_type_catalog_is_parsed_without_inference_from_match_instances():
    parsed = parse_result_type_catalog([
        {"id": 1, "name": "Half Time", "kind": "HalfTime"},
        {"id": 2, "name": "After 90 minutes", "kind": "After90Minutes"},
        {"id": 3, "name": "After extra time", "kind": "AfterExtraTime"},
        {"id": 4, "name": "After penalties", "kind": "AfterPenalties"},
        {"name": "Invalid row", "kind": "Unknown"},
    ])
    assert [row["result_type_kind"] for row in parsed] == [
        "HalfTime", "After90Minutes", "AfterExtraTime", "AfterPenalties"
    ]


def test_result_stage_order_is_not_replaced_when_source_order_is_zero():
    match = {
        "matchID": 100,
        "matchResults": [{"resultOrderID": 0, "resultName": "After 90 minutes", "pointsTeam1": 2, "pointsTeam2": 1}],
    }
    stages = parse_match_results(match)
    assert stages[0]["result_order_id"] == 0


def test_supplemental_result_type_collection_is_cache_first_and_writes_catalog(tmp_path, monkeypatch):
    import json
    from src.extract import supplemental_endpoints

    monkeypatch.setattr(supplemental_endpoints, "RAW_DIR", tmp_path)

    class FakeClient:
        def __init__(self):
            self.calls = 0
        def fetch_result_types(self, *, refresh=False):
            self.calls += 1
            return [{"id": 1, "name": "Half time", "kind": "HalfTime"}]

    client = FakeClient()
    first = supplemental_endpoints.collect_result_types(client)
    second = supplemental_endpoints.collect_result_types(client)
    saved = json.loads((tmp_path / "_reference" / "result_types.json").read_text(encoding="utf-8"))

    assert first["result_types_downloaded"] == 1
    assert second["result_types_skipped"] == 1
    assert client.calls == 1
    assert saved[0]["kind"] == "HalfTime"
