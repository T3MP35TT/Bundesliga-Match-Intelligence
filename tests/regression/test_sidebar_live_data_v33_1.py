from pathlib import Path

import pandas as pd

from app_pages.sidebar_live import capture_sidebar_page, sidebar_metrics_for_workspace, _SESSION_STATE_FALLBACK

ROOT = Path(__file__).resolve().parents[2]


def capture(section, slug, namespace):
    _SESSION_STATE_FALLBACK.clear()
    store = {}
    capture_sidebar_page(section, f"analysis_pages/{slug}.py", namespace, store)
    return sidebar_metrics_for_workspace(section, store)


def test_home_sidebar_uses_project_guide_information():
    metrics = capture("🏠  Home", "0_Home", {"NAVIGATION_TARGETS": [1, 2, 3, 4, 5]})
    assert any(item["label"] == "Competitions" and "2. Bundesliga" in item["value"] for item in metrics)
    assert any(item["label"] == "Forecast engine" and "Monte Carlo" in item["value"] for item in metrics)


def test_executive_sidebar_reads_live_competition_totals_and_leader():
    ns = {
        "completed": 118, "fixtures": 306, "goals": 411, "gpm": 3.48,
        "leader": pd.Series({"team_name": "Borussia Dortmund", "points": 30}),
        "leader_gap": 1,
        "title_pick": pd.Series({"team_name": "FC Bayern München", "p_title": 0.28}),
    }
    metrics = capture("📌  Executive Overview", "1_Executive_Overview", ns)
    values = {item["label"]: item["value"] for item in metrics}
    assert values["Scored fixtures"] == "118 / 306"
    assert values["Goals recorded"] == "411"
    assert values["Table leader"] == "Borussia Dortmund"
    assert values["Model title favourite"] == "FC Bayern München"


def test_league_explorer_combines_standings_and_selected_matchday_data():
    store = {}
    table_ns = {
        "league": "BL1", "league_names": {"BL1": "1. Bundesliga"}, "season": 2026,
        "table": pd.DataFrame([
            {"team_name": "Borussia Dortmund", "points": 30, "played": 13, "rank": 1},
            {"team_name": "FC Bayern München", "points": 29, "played": 14, "rank": 2},
        ]),
        "leader": pd.Series({"team_name": "Borussia Dortmund", "points": 30}),
        "completed_matches": 118, "snapshot": 13, "table_view": "Full",
    }
    fixture_ns = {
        "selected_day": 14,
        "total_round": pd.DataFrame({"match_id": [1, 2, 3]}),
        "round_completed": pd.DataFrame({"match_id": [1]}),
        "upcoming_count": 2, "round_goals": 4,
    }
    capture_sidebar_page("🏆  League Explorer", "2_Time_Machine_Table.py", table_ns, store)
    capture_sidebar_page("🏆  League Explorer", "13_Matchday_Fixtures.py", fixture_ns, store)
    metrics = sidebar_metrics_for_workspace("🏆  League Explorer", store)
    values = {item["label"]: item["value"] for item in metrics}
    assert values["Table leader"] == "Borussia Dortmund"
    assert values["Matches played"] == "118"
    assert values["Selected matchday"] == "MD 14"
    assert values["Completed"] == "1"


def test_prediction_sidebar_shows_match_probabilities_and_season_outlook():
    store = {}
    predictor = {
        "league": "BL1", "league_names": {"BL1": "1. Bundesliga"},
        "home_name": "Borussia Dortmund", "away_name": "RB Leipzig",
        "p_home": 0.48, "p_draw": 0.25, "p_away": 0.27,
        "lambda_home": 1.7, "lambda_away": 1.2,
    }
    race = {
        "title_pick": pd.Series({"team_name": "FC Bayern München", "p_title": 0.44}),
        "top4_pick": pd.Series({"team_name": "Borussia Dortmund", "p_top4": 0.82}),
        "bottom_pick": pd.Series({"team_name": "FC Schalke 04", "p_relegation": 0.71}),
    }
    capture_sidebar_page("🎯  Predictions & Scenarios", "4_Match_Predictor.py", predictor, store)
    capture_sidebar_page("🎯  Predictions & Scenarios", "5_Title_Race.py", race, store)
    metrics = sidebar_metrics_for_workspace("🎯  Predictions & Scenarios", store)
    values = {item["label"]: item["value"] for item in metrics}
    assert values["Selected matchup"] == "Borussia Dortmund vs RB Leipzig"
    assert values["1X2 probabilities"] == "48.0% / 25.0% / 27.0%"
    assert values["Title favourite"] == "FC Bayern München"
    assert values["Top-four favourite"] == "Borussia Dortmund"


def test_player_sidebar_shows_selected_player_and_goal_contributions():
    metrics = capture("⚽  Players", "11_Player_Statistics", {
        "selected_name": "P. Schick", "team_title": "Bayer 04 Leverkusen",
        "stats": pd.Series({"recorded_goals": 13, "penalties": 1, "matches_with_goal": 11}),
        "season_scorers": pd.DataFrame([{"player_name": "P. Schick", "goals": 13}]),
    })
    values = {item["label"]: item["value"] for item in metrics}
    assert values["Selected player"] == "P. Schick"
    assert values["Recorded goals"] == "13"
    assert values["Scoring matches"] == "11"
    assert values["Season top scorer"] == "P. Schick"


def test_research_sidebar_shows_model_and_data_health_metrics():
    store = {}
    capture_sidebar_page("📊  Research Workbench", "7_Model_Report_Card.py", {
        "test_brier": 0.6153, "base_brier": 0.6509, "test_acc": 0.4818,
        "sample_size": 4284, "delta": 5.5,
    }, store)
    capture_sidebar_page("📊  Research Workbench", "8_Data_Health.py", {
        "run_summary": pd.Series({"runs": 30, "successful": 28, "failed": 2}),
        "dq_summary": pd.Series({"checks": 120, "passed_checks": 110, "failed_errors": 2, "failed_warnings": 8}),
    }, store)
    metrics = sidebar_metrics_for_workspace("📊  Research Workbench", store)
    values = {item["label"]: item["value"] for item in metrics}
    assert values["Test Brier score"] == "0.6153"
    assert values["Test accuracy"] == "48.2%"
    assert values["ETL runs"] == "30"
    assert values["Quality checks"] == "120"
    assert values["Failed ERROR checks"] == "2"


def test_sidebar_live_extraction_handles_missing_or_empty_page_results():
    assert capture("📌  Executive Overview", "1_Executive_Overview", {}) == []
    _SESSION_STATE_FALLBACK.clear()
    store = {}
    capture_sidebar_page("🏆  League Explorer", "2_Time_Machine_Table.py", {"table": pd.DataFrame()}, store)
    assert sidebar_metrics_for_workspace("🏆  League Explorer", store) == []


def test_entrypoint_collects_data_before_rendering_sidebar_context():
    source = (ROOT / "app.py").read_text(encoding="utf-8")
    assert 'st.session_state["_bmi_sidebar_page_data"] = {}' in source
    assert "capture_sidebar_page(" in source
    assert source.index("runpy.run_path(str(script_path))") < source.index("_render_sidebar_context(selected)")
    assert "sidebar_metrics_for_workspace(" in source


def test_embedded_section_pages_are_captured_after_their_execution():
    source = (ROOT / "sections/common.py").read_text(encoding="utf-8")
    assert "from app_pages.sidebar_live import capture_sidebar_page" in source
    assert source.count("capture_sidebar_page(") == 1
    assert source.count("page_namespace = runpy.run_path(str(script_path))") == 1
    assert "active=(label == active_label)" in source


def test_sidebar_live_data_stays_read_only_and_does_not_add_queries():
    source = (ROOT / "app_pages/sidebar_live.py").read_text(encoding="utf-8")
    assert "query_df(" not in source
    assert "create_engine(" not in source
    assert "pd.read_sql" not in source


def test_live_sidebar_values_have_dedicated_styles():
    css = (ROOT / "app_pages/common.py").read_text(encoding="utf-8")
    for selector in (".bmi-sidebar-live", ".bmi-sidebar-live-row", ".bmi-sidebar-live-row strong", ".bmi-sidebar-live-row small"):
        assert selector in css
