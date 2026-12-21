from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[2]


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_club_directory_places_selectable_clubs_and_selected_profile_before_league_comparison():
    source = read("analysis_pages/10_Club_Directory.py")
    assert "club_pick_" in source
    assert "club_directory_selected" in source
    assert "bmi-profile-hero" in source
    assert source.index('section_heading("Clubs")') < source.index('section_heading("Season performance")')
    assert source.index('section_heading("Goal contributors")') < source.index('section_heading("League context")')


def test_club_profile_contains_season_record_recent_fixtures_scorers_and_archive_trend():
    source = read("analysis_pages/10_Club_Directory.py")
    for phrase in ["mart_team_season", "fact_team_match", "fact_goal", "Historical league performance", "Recent matches"]:
        assert phrase in source


def test_team_profile_shows_selected_club_identity_and_profile_metrics_before_charts():
    source = read("analysis_pages/3_Team_Profile.py")
    assert "bmi-profile-hero" in source
    assert "Season focus" in source
    assert source.index("bmi-profile-hero") < source.index('section_heading("Elo trajectory')
    assert "Scoring contributors" in source
    assert "Home vs away" in source


def test_match_explorer_uses_explicit_open_actions_and_opens_match_centre():
    source = read("analysis_pages/9_Historical_Match_Explorer.py")
    # Current Match Explorer renders its explicit per-row Open action directly;
    # it no longer delegates to the legacy render_match_selector helper.
    assert 'if st.button(' in source and '"Open"' in source
    assert "match_archive_open_v19_2_" in source
    assert "match_archive_selected_id" in source
    centre = read("app_pages/match_centre.py")
    assert "render_match_centre(" in source
    assert "bmi-mc-shell" in centre
    assert "How the score changed" in centre
    assert "Goal-by-goal story" in centre
    assert "Official result stages" in centre
    assert "Attendance" not in source
    assert 'on_select="rerun"' not in source


def test_matchday_fixtures_uses_date_grouped_open_actions_for_fixture_details():
    source = read("analysis_pages/13_Matchday_Fixtures.py")
    assert 'st.button("Open"' in source
    assert "local_date_label" in source and "fixture_selected_match_id" in source
    centre = read("app_pages/match_centre.py")
    assert "render_match_centre(" in source
    assert "Goal timeline" in centre
    assert "Official result stages" in centre
    assert "attendance" not in source.lower()
    assert 'on_select="rerun"' not in source


def test_global_theme_uses_pill_subtabs_and_card_style_sidebar_without_radio_dots():
    source = read("app_pages/common.py")
    assert '[data-testid="stTabs"] [data-baseweb="tab"][aria-selected="true"]' in source
    assert '[data-testid="stSidebar"] [data-testid="stButton"]' in source
    assert '[data-baseweb="radio"]' not in source
    assert ".bmi-profile-hero" in source
    assert ".bmi-match-scoreline" in source


def test_shared_headings_and_insights_suppress_generic_copy():
    source = read("app_pages/common.py")
    assert 'section_heading(title, subtitle)' in source
    assert "Legacy compatibility shim" in source
    assert "Show one concise data-derived insight" in source


def test_unavailable_attendance_is_not_reintroduced_in_any_fixture_or_home_advantage_view():
    for relative in [
        "analysis_pages/1_Executive_Overview.py",
        "analysis_pages/6_Home_Advantage_Lab.py",
        "analysis_pages/9_Historical_Match_Explorer.py",
        "analysis_pages/13_Matchday_Fixtures.py",
    ]:
        source = read(relative).lower()
        assert "attendance" not in source, relative


def test_all_analytical_pages_still_parse_and_keep_shared_page_headers():
    pages = sorted((ROOT / "analysis_pages").glob("*.py"))
    assert len(pages) == 14
    for page in pages:
        source = page.read_text(encoding="utf-8")
        assert "page_header(" in source, page.name
        ast.parse(source)
