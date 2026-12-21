from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_entrypoint_has_six_controlled_navigation_destinations_including_home():
    source = (ROOT / "app.py").read_text(encoding="utf-8")
    assert "st.sidebar.button(" in source
    assert "_set_active_navigation" in source
    assert "st.sidebar.radio(" not in source
    assert "NAVIGATION = {" in source
    assert "runpy.run_path(str(script_path))" in source
    assert "st.navigation(" not in source
    assert '"🏠  Home"' in source
    assert '"📌  Executive Overview"' in source
    assert '"🏆  League Explorer"' in source
    assert '"🎯  Predictions & Scenarios"' in source
    assert '"⚽  Players"' in source
    assert '"📊  Research Workbench"' in source
    assert 'icon="#"' not in source
    assert not (ROOT / "pages").exists()


def test_league_explorer_groups_standings_clubs_team_profile_and_match_pages():
    source = (ROOT / "sections" / "league_explorer.py").read_text(encoding="utf-8")
    assert '"Standings", "analysis_pages/2_Time_Machine_Table.py"' in source
    assert '"Clubs", "analysis_pages/10_Club_Directory.py"' in source
    assert '"Team Profile", "analysis_pages/3_Team_Profile.py"' in source
    assert '"Match Explorer", "analysis_pages/9_Historical_Match_Explorer.py"' in source
    assert '"Matchday & Fixtures", "analysis_pages/13_Matchday_Fixtures.py"' in source


def test_predictions_section_groups_match_prediction_season_outlook_and_home_advantage():
    source = (ROOT / "sections" / "predictions_scenarios.py").read_text(encoding="utf-8")
    assert '"Match Predictor", "analysis_pages/4_Match_Predictor.py"' in source
    assert '"Season Outlook", "analysis_pages/5_Title_Race.py"' in source
    assert '"Home Advantage", "analysis_pages/6_Home_Advantage_Lab.py"' in source


def test_players_and_research_sections_keep_all_assignment_capabilities():
    players = (ROOT / "sections" / "players_matches.py").read_text(encoding="utf-8")
    research = (ROOT / "sections" / "research_workbench.py").read_text(encoding="utf-8")
    assert '"Player Statistics", "analysis_pages/11_Player_Statistics.py"' in players
    assert '"Match Explorer", "analysis_pages/9_Historical_Match_Explorer.py"' not in players
    assert '"Matchday & Fixtures", "analysis_pages/13_Matchday_Fixtures.py"' not in players
    assert '"Model Performance", "analysis_pages/7_Model_Report_Card.py"' in research
    assert '"Data Health", "analysis_pages/8_Data_Health.py"' in research
    assert '"SQL Lab", "analysis_pages/12_SQL_Lab.py"' in research


def test_section_tabs_execute_existing_page_scripts_without_rewriting_them():
    source = (ROOT / "sections" / "common.py").read_text(encoding="utf-8")
    assert "st.tabs(" in source
    assert "runpy.run_path(str(script_path))" in source
    assert 'st.session_state["_bmi_embedded_page"] = True' in source
    assert "finally:" in source
    assert "if len(tabs) > 1" in source
    pages = sorted((ROOT / "analysis_pages").glob("*.py"))
    assert len(pages) == 14
    assert all("page_header(" in page.read_text(encoding="utf-8") for page in pages)


def test_embedded_page_headers_are_compact_inside_section_tabs():
    source = (ROOT / "app_pages" / "common.py").read_text(encoding="utf-8")
    assert 'st.session_state.get("_bmi_embedded_page", False)' in source
    assert "bmi-embedded-head" in source
    assert "def sidebar_brand()" in source
    assert "bmi-nav-label" in source


def test_shared_theme_and_responsive_charts_remain_intact():
    source = (ROOT / "app_pages" / "common.py").read_text(encoding="utf-8")
    config = (ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8")
    assert 'template="plotly_white"' in source
    assert 'width="stretch"' in source
    assert 'base = "light"' in config
    assert ".bmi-kpi" in source
    assert "@media (max-width: 1050px)" in source


def test_season_manager_mode_is_integrated_and_does_not_mutate_match_results():
    source = (ROOT / "analysis_pages" / "5_Title_Race.py").read_text(encoding="utf-8")
    assert "Manager mode · change the next result" in source
    assert "Simulate this season scenario" in source
    assert "forced_results=" in source
    assert "no match result or database record was changed" in source
