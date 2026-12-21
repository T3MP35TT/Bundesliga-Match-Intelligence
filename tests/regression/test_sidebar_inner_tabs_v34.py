from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path
from types import ModuleType

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]


def test_every_visible_tab_group_is_keyed_and_reruns_on_selection():
    tab_sources = [
        ROOT / "sections" / "common.py",
        ROOT / "analysis_pages" / "0_Home.py",
        ROOT / "analysis_pages" / "1_Executive_Overview.py",
        ROOT / "analysis_pages" / "4_Match_Predictor.py",
        ROOT / "analysis_pages" / "5_Title_Race.py",
        ROOT / "analysis_pages" / "6_Home_Advantage_Lab.py",
        ROOT / "analysis_pages" / "11_Player_Statistics.py",
        ROOT / "app_pages" / "match_centre.py",
    ]
    all_keys = []
    for path in tab_sources:
        source = path.read_text(encoding="utf-8")
        calls = re.findall(r"st\.tabs\(.*?\)", source, flags=re.DOTALL)
        assert calls, f"No tracked tab group found in {path.name}"
        for call in calls:
            assert 'on_change="rerun"' in call, f"Tab group does not trigger a rerun: {path.name}"
            key_match = re.search(r'key=(?:f)?["\']([^"\']+)', call)
            if key_match:
                all_keys.append(key_match.group(1))
            else:
                assert "key=tab_key" in call, f"Tab group has no stable key: {path.name}"
                all_keys.append("<section-wrapper-derived-key>")
    fixed_keys = [key for key in all_keys if key != "<section-wrapper-derived-key>"]
    assert len(fixed_keys) == len(set(fixed_keys)), "Fixed tab widget keys must be unique across the app"
    wrapper = (ROOT / "sections" / "common.py").read_text(encoding="utf-8")
    assert 'tab_key = "bmi_section_"' in wrapper, "Section tabs must derive their keys from their workspace title"


def test_tab_selection_helper_publishes_outer_and_inner_views(monkeypatch):
    fake_streamlit = ModuleType("streamlit")
    fake_streamlit.session_state = {
        "section_tab": "Clubs",
        "inner_tab": "Team Profile",
        "_bmi_sidebar_capture_enabled": True,
    }
    monkeypatch.setitem(sys.modules, "streamlit", fake_streamlit)
    module_path = ROOT / "app_pages" / "sidebar_tabs.py"
    spec = importlib.util.spec_from_file_location("sidebar_tabs_v34_test", module_path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)

    assert module.capture_tab_selection("section_tab", ["Standings", "Clubs"], scope="section") == "Clubs"
    assert fake_streamlit.session_state["_bmi_sidebar_primary_tab"] == "Clubs"
    assert fake_streamlit.session_state["_bmi_sidebar_inner_tab"] is None

    assert module.capture_tab_selection("inner_tab", ["Team Profile", "Fixtures"], scope="inner") == "Team Profile"
    assert fake_streamlit.session_state["_bmi_sidebar_primary_tab"] == "Clubs"
    assert fake_streamlit.session_state["_bmi_sidebar_inner_tab"] == "Team Profile"


def test_inactive_outer_tab_cannot_overwrite_active_sidebar_context(monkeypatch):
    fake_streamlit = ModuleType("streamlit")
    fake_streamlit.session_state = {
        "section_tab": "Standings",
        "inner_tab": "Goal timeline",
        "_bmi_sidebar_capture_enabled": False,
        "_bmi_sidebar_primary_tab": "Standings",
        "_bmi_sidebar_inner_tab": None,
    }
    monkeypatch.setitem(sys.modules, "streamlit", fake_streamlit)
    module_path = ROOT / "app_pages" / "sidebar_tabs.py"
    spec = importlib.util.spec_from_file_location("sidebar_tabs_v34_inactive_test", module_path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)

    module.capture_tab_selection("inner_tab", ["Match overview", "Goal timeline"])
    assert fake_streamlit.session_state["_bmi_sidebar_primary_tab"] == "Standings"
    assert fake_streamlit.session_state["_bmi_sidebar_inner_tab"] is None


def test_match_predictor_sidebar_values_follow_inner_tab():
    from app_pages.sidebar_live import _metrics_for_page

    namespace = {
        "home_name": "Borussia Dortmund",
        "away_name": "FC Bayern München",
        "league_title": "1. Bundesliga",
        "season_title": "2026/27",
        "p_home": 0.48,
        "p_draw": 0.25,
        "p_away": 0.27,
        "lambda_home": 1.7,
        "lambda_away": 1.2,
        "markets": {"Both teams score": 0.58},
        "form": pd.DataFrame({"result": ["W", "D", "L", "W"]}),
        "h2h": pd.DataFrame({"match_id": [1, 2, 3]}),
        "heat": pd.DataFrame([[0.10, 0.18], [0.22, 0.12]], index=[0, 1], columns=[0, 1]),
        "scenario_bonus": 75,
        "s_home": 0.52,
        "s_draw": 0.24,
        "s_away": 0.24,
    }

    forecast = _metrics_for_page("4_Match_Predictor", namespace, "Match forecast")
    form = _metrics_for_page("4_Match_Predictor", namespace, "Recent form & H2H")
    goals = _metrics_for_page("4_Match_Predictor", namespace, "Goals & scorelines")
    scenario = _metrics_for_page("4_Match_Predictor", namespace, "What-if scenario")

    assert any(row["label"] == "1X2 probabilities" for row in forecast)
    assert any(row["label"] == "Head-to-head matches" for row in form)
    assert any(row["label"] == "Most likely scoreline" for row in goals)
    assert any(row["label"] == "Scenario home advantage" for row in scenario)


def test_title_race_sidebar_changes_to_selected_probability_outcome():
    from app_pages.sidebar_live import _metrics_for_page

    simulation = pd.DataFrame({
        "team_name": ["Club A", "Club B"],
        "p_title": [0.7, 0.2],
        "p_top4": [0.9, 0.8],
        "p_relegation": [0.01, 0.03],
        "expected_points": [75.0, 68.0],
        "n_sims": [10000, 10000],
    })
    namespace = {"simulation": simulation, "day": 20}

    title = _metrics_for_page("5_Title_Race", namespace, "Win the title")
    top_four = _metrics_for_page("5_Title_Race", namespace, "Finish top four")
    bottom = _metrics_for_page("5_Title_Race", namespace, "Finish bottom three")
    assert title[0]["label"] == "Title favourite"
    assert top_four[0]["label"] == "Top-four favourite"
    assert bottom[0]["label"] == "Highest bottom-three risk"


def test_match_centre_publishes_selected_match_metrics_for_nested_tabs():
    source = (ROOT / "app_pages" / "match_centre.py").read_text(encoding="utf-8")
    assert 'key=f"{key_prefix}_detail_tabs", on_change="rerun"' in source
    assert "publish_sidebar_metrics(match_sidebar_rows)" in source
    assert '"Selected match"' in source


def test_streamlit_minimum_supports_stateful_tabs():
    requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert "streamlit>=1.55,<2" in requirements


def test_sidebar_displays_current_nested_view_and_uses_active_page_metrics():
    app = (ROOT / "app.py").read_text(encoding="utf-8")
    live = (ROOT / "app_pages" / "sidebar_live.py").read_text(encoding="utf-8")
    assert 'active_record.get("inner_tab")' in app
    assert "CURRENT VIEW" in app
    assert "_bmi_sidebar_inner_tab" in live
    assert 'store["_active"] = record' in live
    assert 'active.get("metrics", [])' in live


def test_match_centre_metrics_are_specific_to_selected_detail_tab():
    source = (ROOT / "app_pages" / "match_centre.py").read_text(encoding="utf-8")
    assert 'match_active_tab = capture_tab_selection(' in source
    assert 'if match_active_tab == "Goal timeline"' in source
    assert 'elif match_active_tab == "Match records"' in source
    assert "publish_sidebar_metrics(match_sidebar_rows)" in source


def test_executive_overview_sidebar_payload_changes_for_each_inner_tab():
    from app_pages.sidebar_live import _metrics_for_page

    table = pd.DataFrame([
        {"team_name": "Club A", "points": 30, "goals_for_per_match": 2.2, "goals_against_per_match": 0.8},
        {"team_name": "Club B", "points": 27, "goals_for_per_match": 1.9, "goals_against_per_match": 1.0},
    ])
    namespace = {
        "completed": 100, "fixtures": 306, "goals": 320, "gpm": 3.2,
        "leader": pd.Series({"team_name": "Club A", "points": 30}), "leader_gap": 3,
        "team_table": table,
        "scorers": pd.DataFrame([{"player_name": "Player A", "goals": 12}]),
        "matchday_status": pd.DataFrame({"matchday": [1, 2], "completed": [9, 8], "unfinished": [0, 1]}),
        "archive_goals": 2.9, "scoring_delta": 0.3,
        "dq": pd.Series({"failed_errors": 2}),
        "event_quality": pd.Series({"goal_events": 100, "missing_minutes": 10}),
        "title_pick": pd.Series({"team_name": "Club A", "p_title": .62}),
        "top4_pick": pd.Series({"team_name": "Club B", "p_top4": .78}),
    }
    views = {
        "Competition pulse": "Scored fixtures",
        "Competitive balance": "Observed table leader",
        "Club & player performance": "Best attack",
        "Matchday operations": "Completed fixtures",
        "Historical context & governance": "Archive scoring baseline",
    }
    for tab, expected_label in views.items():
        rows = _metrics_for_page("1_Executive_Overview", namespace, tab)
        assert any(row["label"] == expected_label for row in rows), tab


def test_sidebar_record_tracks_the_active_inner_tab_and_replaces_stale_metrics(monkeypatch):
    fake_streamlit = ModuleType("streamlit")
    fake_streamlit.session_state = {
        "_bmi_sidebar_active_section": "🎯  Predictions & Scenarios",
        "_bmi_sidebar_capture_enabled": True,
        "_bmi_sidebar_primary_tab": "Match Predictor",
        "_bmi_sidebar_inner_tab": "Recent form & H2H",
    }
    monkeypatch.setitem(sys.modules, "streamlit", fake_streamlit)
    from app_pages import sidebar_live

    store = {}
    namespace = {
        "home_name": "Borussia Dortmund", "away_name": "FC Bayern München",
        "form": pd.DataFrame({"result": ["W", "D", "L", "W"]}),
        "h2h": pd.DataFrame({"match_id": [1, 2, 3]}),
        "p_home": .48, "p_draw": .25, "p_away": .27,
        "lambda_home": 1.7, "lambda_away": 1.2,
    }
    sidebar_live.capture_sidebar_page(
        "🎯  Predictions & Scenarios", "4_Match_Predictor.py", namespace, store
    )
    first = sidebar_live.sidebar_metrics_for_workspace("🎯  Predictions & Scenarios", store)
    assert store["_active"]["inner_tab"] == "Recent form & H2H"
    assert any(row["label"] == "Head-to-head matches" for row in first)

    fake_streamlit.session_state["_bmi_sidebar_inner_tab"] = "Goals & scorelines"
    sidebar_live.capture_sidebar_page(
        "🎯  Predictions & Scenarios", "4_Match_Predictor.py", namespace, store
    )
    second = sidebar_live.sidebar_metrics_for_workspace("🎯  Predictions & Scenarios", store)
    assert store["_active"]["inner_tab"] == "Goals & scorelines"
    assert any(row["label"] == "Expected total goals" for row in second)
    assert not any(row["label"] == "Head-to-head matches" for row in second)
