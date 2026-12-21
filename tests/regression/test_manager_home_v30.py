from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[2]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_home_is_a_project_introduction_and_reproducibility_guide():
    source = read("analysis_pages/0_Home.py")
    ast.parse(source)
    assert 'page_header(' in source and '"Home"' in source
    for concept in (
        "Project guide", "How to launch", "Pipeline & models", "Project structure",
        "Reproducibility", "docker compose up -d --build", "http://localhost:8501",
        "--models-only", "--from-raw", "--seed 42", "OpenLigaDB", "PostgreSQL",
        "Elo", "Monte Carlo", "data/raw/", "reports/", "tests/",
    ):
        assert concept in source
    assert "available_leagues()" not in source
    assert "FROM fact_match" not in source


def test_home_shortcuts_route_to_existing_workspace_sections():
    home = read("analysis_pages/0_Home.py")
    app = read("app.py")
    for destination in (
        '📌  Executive Overview',
        '🏆  League Explorer',
        '🎯  Predictions & Scenarios',
        '⚽  Players',
        '📊  Research Workbench',
    ):
        assert destination in home and destination in app
    assert 'st.session_state["bmi_main_navigation"] = label' in home


def test_executive_overview_is_a_league_wide_competition_briefing():
    source = read("analysis_pages/1_Executive_Overview.py")
    ast.parse(source)
    for concept in (
        "LEAGUE EXECUTIVE INTELLIGENCE", "Competition health & sporting performance",
        "Competition pulse", "Competitive balance", "Club & player performance",
        "Matchday operations", "Historical context & governance", "mart_team_season",
        "mart_season_summary", "sim_results", "fact_goal", "etl_run_log", "dq_results",
    ):
        assert concept in source
    assert "bmi-manager-grid" not in source
    assert "Manager’s overview" not in source
    assert 'with st.expander("League analytics and historical deep dive", expanded=False)' not in source


def test_home_page_is_first_route_and_executive_overview_remains_separate():
    app = read("app.py")
    assert app.index('"🏠  Home"') < app.index('"📌  Executive Overview"')
    assert 'DEFAULT_SECTION = "🏠  Home"' in app
    assert "analysis_pages/0_Home.py" in app
    assert "analysis_pages/1_Executive_Overview.py" in app
