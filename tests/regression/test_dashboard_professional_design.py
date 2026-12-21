from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[2]


def test_shared_dashboard_theme_has_editorial_header_kpis_and_responsive_layout():
    source = (ROOT / "app_pages" / "common.py").read_text(encoding="utf-8")
    assert ".bmi-pagehead" in source
    assert ".bmi-kpi" in source
    assert ".bmi-nav-label" in source
    assert "@media (max-width: 1050px)" in source
    assert 'template="plotly_white"' in source
    assert 'width="stretch"' in source
    assert "def insight_callout" in source


def test_six_destination_navigation_keeps_home_and_executive_overview_separate():
    app = (ROOT / "app.py").read_text(encoding="utf-8")
    assert "st.sidebar.button(" in app
    assert "_set_active_navigation" in app
    assert "st.sidebar.radio(" not in app
    assert "NAVIGATION = {" in app
    assert app.count('"analysis_pages/') + app.count('"sections/') == 6
    assert "st.navigation" not in app
    assert "runpy.run_path" in app
    assert not (ROOT / "pages").exists()
    assert 'icon="#"' not in app


def test_all_original_analytical_pages_are_preserved_and_use_shared_headers():
    pages = sorted((ROOT / "analysis_pages").glob("*.py"))
    assert len(pages) == 14
    for page in pages:
        source = page.read_text(encoding="utf-8")
        assert "page_header(" in source, page.name
        ast.parse(source)


def test_four_section_pages_use_real_tabs_and_preserve_original_analysis_pages():
    expected = {
        "league_explorer.py": [
            "2_Time_Machine_Table.py",
            "10_Club_Directory.py",
            "3_Team_Profile.py",
            "9_Historical_Match_Explorer.py",
            "13_Matchday_Fixtures.py",
        ],
        "predictions_scenarios.py": [
            "4_Match_Predictor.py",
            "5_Title_Race.py",
            "6_Home_Advantage_Lab.py",
        ],
        "players_matches.py": ["11_Player_Statistics.py"],
        "research_workbench.py": [
            "7_Model_Report_Card.py",
            "8_Data_Health.py",
            "12_SQL_Lab.py",
        ],
    }
    for section, pages in expected.items():
        source = (ROOT / "sections" / section).read_text(encoding="utf-8")
        assert "render_section(" in source
        for page in pages:
            assert page in source

    league = (ROOT / "sections" / "league_explorer.py").read_text(encoding="utf-8")
    players = (ROOT / "sections" / "players_matches.py").read_text(encoding="utf-8")
    assert "9_Historical_Match_Explorer.py" in league
    assert "13_Matchday_Fixtures.py" in league
    assert "9_Historical_Match_Explorer.py" not in players
    assert "13_Matchday_Fixtures.py" not in players

def test_match_predictor_and_title_race_analytics_are_not_removed():
    predictor = (ROOT / "analysis_pages" / "4_Match_Predictor.py").read_text(encoding="utf-8")
    race = (ROOT / "analysis_pages" / "5_Title_Race.py").read_text(encoding="utf-8")
    home = (ROOT / "analysis_pages" / "6_Home_Advantage_Lab.py").read_text(encoding="utf-8")
    assert "Scoreline probability matrix" in predictor
    assert '"p_title", "Title probability"' in race
    assert '"p_top4", "Top-four probability"' in race
    assert '"p_relegation", "Relegation probability"' in race
    assert "attendance" not in home.lower()


def test_all_four_tabs_are_labelled_and_embedded_headers_are_compact():
    source = (ROOT / "sections" / "common.py").read_text(encoding="utf-8")
    common = (ROOT / "app_pages" / "common.py").read_text(encoding="utf-8")
    assert "tab_contexts = st.tabs" in source
    assert 'st.session_state["_bmi_embedded_page"] = True' in source
    assert 'st.session_state.get("_bmi_embedded_page", False)' in common
    assert "section_heading(title, subtitle)" in common
