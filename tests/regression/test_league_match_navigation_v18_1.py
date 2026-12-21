from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _source(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_match_explorer_and_matchday_fixtures_belong_to_league_explorer():
    league = _source("sections/league_explorer.py")
    assert '"Match Explorer", "analysis_pages/9_Historical_Match_Explorer.py"' in league
    assert '"Matchday & Fixtures", "analysis_pages/13_Matchday_Fixtures.py"' in league


def test_players_section_contains_only_player_statistics():
    players = _source("sections/players_matches.py")
    assert '"Player Statistics", "analysis_pages/11_Player_Statistics.py"' in players
    assert "analysis_pages/9_Historical_Match_Explorer.py" not in players
    assert "analysis_pages/13_Matchday_Fixtures.py" not in players
    assert '"League Explorer"' not in players


def test_league_explorer_keeps_standings_clubs_and_team_profile():
    league = _source("sections/league_explorer.py")
    assert '"Standings", "analysis_pages/2_Time_Machine_Table.py"' in league
    assert '"Clubs", "analysis_pages/10_Club_Directory.py"' in league
    assert '"Team Profile", "analysis_pages/3_Team_Profile.py"' in league


def test_official_fixture_rows_expose_result_stage_counts():
    page = _source("analysis_pages/13_Matchday_Fixtures.py")
    assert "fact_match_result" in page
    assert 'AS "result_stage_count"' in page
    assert 'stage_column = ("Stages", "Stages", .48)' in page
    assert "match.result_stage_count" in page
    assert 'st.button("Open"' in page


def test_existing_section_renderer_still_owns_tab_execution():
    source = _source("sections/common.py")
    assert "st.tabs(" in source
    assert "runpy.run_path(str(script_path))" in source
    assert "if len(tabs) > 1" in source
    assert "len(tabs) > 1" in source
    assert "on_change=\"rerun\"" in source
    assert 'st.session_state["_bmi_embedded_page"] = True' in source


def test_top_level_navigation_names_the_player_only_section_accurately():
    app = _source("app.py")
    assert '"⚽  Players"' in app
    assert '"⚽  Players & Matches"' not in app
