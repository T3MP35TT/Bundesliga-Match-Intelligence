from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_dashboard_navigation_has_a_dedicated_home_and_executive_destination():
    source = (ROOT / "app.py").read_text(encoding="utf-8")
    assert '"🏠  Home": "analysis_pages/0_Home.py"' in source
    assert '"📌  Executive Overview": "analysis_pages/1_Executive_Overview.py"' in source
    assert 'DEFAULT_SECTION = "🏠  Home"' in source
    assert 'if st.session_state.get("bmi_main_navigation") not in NAVIGATION:' in source
    assert "st.sidebar.button(" in source
    assert "on_click=_set_active_navigation" in source
    assert "st.sidebar.radio(" not in source
    assert "runpy.run_path(str(script_path))" in source


def test_navigation_keeps_every_existing_workspace_section():
    source = (ROOT / "app.py").read_text(encoding="utf-8")
    for label in (
        "🏠  Home",
        "📌  Executive Overview",
        "🏆  League Explorer",
        "🎯  Predictions & Scenarios",
        "⚽  Players",
        "📊  Research Workbench",
    ):
        assert label in source
    assert source.count('"analysis_pages/') + source.count('"sections/') == 6
