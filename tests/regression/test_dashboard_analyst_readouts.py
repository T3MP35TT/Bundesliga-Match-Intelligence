from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[2]


def source(name: str) -> str:
    return (ROOT / "analysis_pages" / name).read_text(encoding="utf-8")


def test_shared_analyst_readout_and_definition_components_exist():
    common = (ROOT / "app_pages" / "common.py").read_text(encoding="utf-8")
    assert "def analysis_panel(" in common
    assert "def definition_strip(" in common
    assert ".bmi-analysis-panel" in common
    assert ".bmi-analysis-item" in common
    assert "html.escape" in common


def test_every_analysis_view_uses_compact_data_first_shared_components():
    pages = sorted((ROOT / "analysis_pages").glob("*.py"))
    assert len(pages) == 14
    for page in pages:
        text = page.read_text(encoding="utf-8")
        assert "page_header(" in text, page.name
        assert "section_heading(" in text, page.name
        ast.parse(text)


def test_overview_compares_selected_season_with_weighted_archive_baseline():
    text = source("1_Executive_Overview.py")
    assert "archive_goals" in text
    assert "archive_home" in text
    assert "Scoring rank" in text
    assert "match-weighted archive average" in text


def test_standings_explains_table_cutline_attack_defence_and_points_per_match():
    text = source("2_Time_Machine_Table.py")
    assert 'table["PPG"]' in text
    assert "top-four cut line" in text
    assert "Strongest attack" in text
    assert "Best defence" in text


def test_standings_selects_leader_after_deriving_points_per_game():
    text = source("2_Time_Machine_Table.py")
    assert text.index('table["PPG"]') < text.index("leader = table.iloc[0]")
    assert "float(leader.PPG)" in text


def test_title_race_uses_state_classification_instead_of_explanatory_panels():
    text = source("5_Title_Race.py")
    tree = ast.parse(text)
    imported = {
        alias.name
        for node in tree.body
        if isinstance(node, ast.ImportFrom) and node.module == "app_pages.race_status"
        for alias in node.names
    }
    assert "classify_race_view" in imported
    assert "Season finished ·" in text
    assert "Historical replay" in text
    assert "Season in progress · model forecast" in text
    assert "Final league table" in text
    assert "analysis_panel(" not in text
    assert "definition_strip(" not in text


def test_team_profile_is_data_first_and_shows_form_rating_and_venue_split():
    text = source("3_Team_Profile.py")
    assert "recent_wins" in text
    assert "venue_gap" in text
    assert 'section_heading("Last 10 results"' in text
    assert "bmi-profile-hero" in text
    assert "Season focus" in text


def test_predictor_adds_recent_form_head_to_head_and_expected_goals_context():
    text = source("4_Match_Predictor.py")
    assert "WITH ranked AS" in text
    assert "Recent head-to-head record" in text
    assert "Expected scoring profile" in text


def test_season_outlook_distinguishes_final_results_from_saved_forecasts():
    text = source("5_Title_Race.py")
    assert "classify_race_view" in text
    assert "final_results" in text
    assert "historical_replay" in text
    assert "season_projection" in text or "season_projection" in (ROOT / "app_pages" / "race_status.py").read_text(encoding="utf-8")
    assert "What did the saved simulation say at the final matchday?" in text
    assert "Follow one club through the season" in text
    assert "title_mass" not in text
    assert "probability movement" not in text


def test_home_advantage_compares_periods_without_unavailable_attendance_fields():
    text = source("6_Home_Advantage_Lab.py")
    assert "prev_rate" in text
    assert "highlighted_home" in text
    assert "after_rate" in text
    assert "attendance" not in text.lower()


def test_model_report_card_explains_brier_accuracy_and_calibration():
    text = source("7_Model_Report_Card.py")
    assert "What the backtest says" in text
    assert "Brier score evaluates the full probability vector" in text
    assert '"Calibration"' in text


def test_data_health_explains_error_warning_and_source_coverage_implications():
    text = source("8_Data_Health.py")
    assert "How to interpret the current data-health status" in text
    assert "Goal-event count mismatches" in text
    assert '"WARN"' in text


def test_historical_match_explorer_has_explicit_open_actions_and_match_centre():
    text = source("9_Historical_Match_Explorer.py")
    assert 'if st.button(' in text and '"Open"' in text
    assert "match_archive_open_v19_2_" in text
    centre = (ROOT / "app_pages" / "match_centre.py").read_text(encoding="utf-8")
    assert "render_match_centre(" in text
    assert "How the score changed" in centre
    assert "match_archive_selected_id" in text
    assert 'on_select="rerun"' not in text


def test_club_directory_shows_selectable_clubs_and_profile_before_league_context():
    text = source("10_Club_Directory.py")
    assert "club_directory_selected" in text
    assert "club_pick_" in text
    assert "bmi-profile-hero" in text
    assert "table_vs_elo_rank" in text
    assert text.index('section_heading("Clubs")') < text.index('section_heading("League context")')


def test_player_statistics_discloses_filtered_scorer_concentration_and_data_limits():
    text = source("11_Player_Statistics.py")
    assert "top_five_share" in text
    assert "current minimum-goal filter" in text
    assert "not per-90 rates" in text


def test_sql_lab_has_exercise_specific_explanations_and_caveats():
    text = source("12_SQL_Lab.py")
    # V28 stored exercise guidance in a `guidance` mapping. V29 moved the
    # learning objective and SQL concepts into EXERCISE_META while adding
    # the football-results renderer. Accept either supported implementation.
    if 'guidance = {' in text:
        assert '"14": ("Calculate rolling five-match form"' in text
        assert '"18"' not in text
    else:
        assert 'EXERCISE_META = {' in text
        assert '"14": ("Advanced", "WINDOW FRAME · PARTITION BY", "Calculate rolling five-match points in chronological order.")' in text
        assert '"18"' not in text


def test_matchday_fixtures_uses_date_grouped_official_style_cards_and_opens_match_centre():
    text = source("13_Matchday_Fixtures.py")
    assert "fixture_selected_match_id" in text
    assert 'st.button("Open"' in text
    assert "local_date_label" in text and "local_time" in text
    assert "home_icon" in text and "away_icon" in text
    assert "ref_available_group" in text and "fact_match_result" in text
    centre = (ROOT / "app_pages" / "match_centre.py").read_text(encoding="utf-8")
    assert "render_match_centre(" in text
    assert "Official result stages" in centre
    assert "recorded_goal_events" in text
    assert 'on_select="rerun"' not in text
