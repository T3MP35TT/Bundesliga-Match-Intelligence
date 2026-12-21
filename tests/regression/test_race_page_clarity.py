from pathlib import Path

from app_pages.race_status import classify_race_view

ROOT = Path(__file__).resolve().parents[2]


def test_completed_last_snapshot_is_final_results_not_a_forecast():
    assert classify_race_view(306, 306, 34, 34) == "final_results"


def test_completed_season_earlier_snapshot_is_historical_replay():
    assert classify_race_view(306, 306, 20, 34) == "historical_replay"


def test_incomplete_season_is_a_projection():
    assert classify_race_view(306, 240, 25, 34) == "season_projection"


def test_missing_fixture_count_does_not_claim_a_completed_season():
    assert classify_race_view(0, 0, 0, 0) == "season_projection"


def test_page_uses_plain_language_and_clear_final_state():
    source = (ROOT / "analysis_pages" / "5_Title_Race.py").read_text(encoding="utf-8")
    assert '"Season Outlook"' in source
    assert "Season finished ·" in source
    assert "This is the final result, not a prediction." in source
    assert "Historical replay" in source
    assert "Season in progress · model forecast" in source


def test_page_keeps_all_three_simulation_outcomes():
    source = (ROOT / "analysis_pages" / "5_Title_Race.py").read_text(encoding="utf-8")
    assert '("p_title", "Title probability")' in source
    assert '("p_top4", "Top-four probability")' in source
    assert '("p_relegation", "Relegation probability")' in source


def test_final_season_view_uses_actual_final_table_and_suppresses_live_language():
    source = (ROOT / "analysis_pages" / "5_Title_Race.py").read_text(encoding="utf-8")
    assert "FROM mart_team_season" in source
    assert "Final league table" in source
    assert "What did the saved simulation say at the final matchday?" in source


def test_club_trajectory_defaults_to_title_favourite_not_alphabetical_first():
    source = (ROOT / "analysis_pages" / "5_Title_Race.py").read_text(encoding="utf-8")
    assert "preferred = str(title_pick.team_name)" in source
    assert "team_names.index(preferred)" in source


def test_all_chance_charts_have_full_width_responsive_height():
    source = (ROOT / "analysis_pages" / "5_Title_Race.py").read_text(encoding="utf-8")
    assert "height=max(430, 28 * len(chart))" in source
    assert 'race_tabs = st.tabs(race_tab_labels, key="bmi_season_outlook_tabs", on_change="rerun")' in source
    assert 'capture_tab_selection("bmi_season_outlook_tabs", race_tab_labels)' in source
