from pathlib import Path
import ast
import re

ROOT = Path(__file__).resolve().parents[2]


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def literal_assignment(source: str, name: str):
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, ast.Assign):
            if any(isinstance(target, ast.Name) and target.id == name for target in node.targets):
                return ast.literal_eval(node.value)
    raise AssertionError(f"Assignment {name} not found")


def test_entrypoint_remains_valid_python_and_keeps_home_as_default():
    source = read("app.py")
    ast.parse(source)
    assert 'DEFAULT_SECTION = "🏠  Home"' in source
    assert 'st.session_state["bmi_main_navigation"]' in source
    assert "runpy.run_path(str(script_path))" in source


def test_sidebar_context_covers_every_existing_navigation_destination():
    source = read("app.py")
    navigation = literal_assignment(source, "NAVIGATION")
    contexts = literal_assignment(source, "SIDEBAR_CONTEXT")
    assert list(navigation) == list(contexts)
    assert len(contexts) == 6
    assert all(context["title"] and context["description"] for context in contexts.values())


def test_sidebar_context_has_relevant_topics_for_each_workspace():
    contexts = literal_assignment(read("app.py"), "SIDEBAR_CONTEXT")
    expected = {
        "🏠  Home": {"Launch", "Reproducibility"},
        "📌  Executive Overview": {"Competition pulse", "Competitive balance"},
        "🏆  League Explorer": {"Standings", "Fixtures"},
        "🎯  Predictions & Scenarios": {"Match probabilities", "Season simulations"},
        "⚽  Players": {"Player profiles", "Scoring leaders"},
        "📊  Research Workbench": {"Model report card", "SQL Lab"},
    }
    for section, topics in expected.items():
        assert topics.issubset(set(contexts[section]["areas"]))


def test_context_panel_is_rendered_after_navigation_buttons_and_before_page_execution():
    source = read("app.py")
    assert "def _render_sidebar_context(section: str)" in source
    assert "_render_sidebar_context(selected)" in source
    assert source.index("for nav_index, nav_label in enumerate(NAVIGATION):") < source.index("_render_sidebar_context(selected)")
    assert source.index("runpy.run_path(str(script_path))") < source.index("_render_sidebar_context(selected)")
    assert 'st.session_state["_bmi_sidebar_page_data"] = {}' in source
    assert "capture_sidebar_page(" in source


def test_sidebar_context_uses_html_escaping_for_rendered_copy():
    source = read("app.py")
    assert "import html" in source
    assert "html.escape(context[\"title\"])" in source
    assert "html.escape(context[\"description\"])" in source
    assert "html.escape(filter_context)" in source


def test_home_and_executive_overview_show_selected_competition_and_season():
    source = read("app.py")
    assert 'st.session_state.get("home_league")' in source
    assert 'st.session_state.get(f"home_season_{league}")' in source
    assert 'st.session_state.get("overview_league")' in source
    assert 'st.session_state.get("overview_season")' in source


def test_league_and_player_workspaces_read_their_existing_filter_state():
    source = read("app.py")
    for key in (
        "v18_table_league", "v18_table_season_", "club_league", "club_season",
        "match_league", "match_season_", "fixture_league_v18", "fixture_season_v18_",
        "player_league_v18", "player_season_v18_",
    ):
        assert key in source


def test_dynamic_context_does_not_query_the_database_or_change_page_data():
    source = read("app.py")
    assert "create_engine(" not in source
    assert "pd.read_sql" not in source
    assert "from app_pages.common import inject_global_styles, sidebar_brand" in source


def test_all_original_navigation_destinations_are_preserved():
    source = read("app.py")
    navigation = literal_assignment(source, "NAVIGATION")
    assert navigation["🏠  Home"] == "analysis_pages/0_Home.py"
    assert navigation["📌  Executive Overview"] == "analysis_pages/1_Executive_Overview.py"
    assert navigation["🏆  League Explorer"] == "sections/league_explorer.py"
    assert navigation["🎯  Predictions & Scenarios"] == "sections/predictions_scenarios.py"
    assert navigation["⚽  Players"] == "sections/players_matches.py"
    assert navigation["📊  Research Workbench"] == "sections/research_workbench.py"


def test_sidebar_buttons_are_shorter_and_tighter_than_previous_layout():
    css = read("app_pages/common.py")
    assert "height:2.62rem !important" in css
    assert "min-height:2.62rem !important" in css
    assert "padding:.32rem .68rem !important" in css
    assert "font-size:.80rem !important" in css
    assert "margin:.085rem 0 !important" in css


def test_dynamic_panel_styles_cover_hierarchy_chips_filters_and_quick_note():
    css = read("app_pages/common.py")
    for selector in (
        ".bmi-sidebar-context", ".bmi-sidebar-context-top", ".bmi-sidebar-context-title",
        ".bmi-sidebar-context-copy", ".bmi-sidebar-context-chips", ".bmi-sidebar-chip",
        ".bmi-sidebar-filter", ".bmi-sidebar-context-note",
    ):
        assert selector in css


def test_sidebar_active_navigation_styling_is_preserved():
    app = read("app.py")
    css = read("app_pages/common.py")
    assert 'type="primary" if nav_label == selected else "secondary"' in app
    assert 'button[kind="primary"]' in css
    assert "#d71920" in css


def test_sidebar_panel_has_a_compact_layout_for_short_viewports():
    css = read("app_pages/common.py")
    assert "@media (max-height:760px)" in css
    assert ".bmi-sidebar-context-note {display:none;}" in css


def test_sidebar_motion_respects_reduced_motion_preferences():
    css = read("app_pages/common.py")
    assert "@media (prefers-reduced-motion: reduce)" in css
    assert "transition:none !important" in css


def test_sidebar_panel_copy_is_specific_not_generic_for_all_workspaces():
    contexts = literal_assignment(read("app.py"), "SIDEBAR_CONTEXT")
    descriptions = {item["description"] for item in contexts.values()}
    notes = {item["note"] for item in contexts.values()}
    assert len(descriptions) == 6
    assert len(notes) == 6
