from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[2]
SOURCE = (ROOT / "analysis_pages" / "1_Executive_Overview.py").read_text(encoding="utf-8")


def test_executive_page_is_league_wide_not_a_club_card_portfolio():
    assert "LEAGUE EXECUTIVE INTELLIGENCE" in SOURCE
    assert "Competition health & sporting performance" in SOURCE
    assert "bmi-manager-grid" not in SOURCE
    assert "Manager’s overview" not in SOURCE
    assert 'exec_tabs = st.tabs(exec_tab_labels, key="bmi_executive_overview_tabs", on_change="rerun")' in SOURCE
    assert 'capture_tab_selection("bmi_executive_overview_tabs", exec_tab_labels)' in SOURCE


def test_executive_page_covers_five_league_management_views():
    for label in (
        "Competition pulse", "Competitive balance", "Club & player performance",
        "Matchday operations", "Historical context & governance",
    ):
        assert label in SOURCE
    for label in (
        "Competition performance", "Complete league table", "Attack vs defence",
        "Player productivity", "Upcoming fixtures", "Data confidence & pipeline status",
    ):
        assert label in SOURCE


def test_executive_page_uses_confirmed_database_sources_and_no_fake_commercial_metrics():
    for source in (
        "fact_match", "fact_goal", "mart_team_season", "mart_season_summary",
        "sim_results", "model_prediction", "etl_run_log", "dq_results",
    ):
        assert source in SOURCE
    assert "commercial revenue" in SOURCE.lower()
    assert "sponsorship" in SOURCE.lower()
    assert "attendance" not in SOURCE.lower()


def test_executive_page_labels_simulations_as_probabilistic_and_separate_from_actuals():
    assert "Monte Carlo model" in SOURCE
    assert "Probabilities are estimates, not guarantees" in SOURCE
    assert "Actual completed results remain authoritative" in SOURCE


def test_executive_page_is_valid_python_and_does_not_hide_the_main_dashboard_in_an_expander():
    ast.parse(SOURCE)
    assert "with st.expander(\"League analytics" not in SOURCE
    assert "st.expander(\"Full archive season comparison\"" in SOURCE


def test_matchday_fixture_chart_uses_a_noncolliding_melt_value_name():
    # The source query already has a total-count column named "fixtures".
    # pandas.DataFrame.melt forbids using an existing column as value_name.
    assert 'value_name="fixture_count"' in SOURCE
    assert 'y="fixture_count"' in SOURCE

    import pandas as pd

    matchday_status = pd.DataFrame({
        "matchday": [1, 2],
        "fixtures": [9, 9],
        "completed": [9, 6],
        "unfinished": [0, 3],
    })
    chart_data = matchday_status.melt(
        id_vars="matchday",
        value_vars=["completed", "unfinished"],
        var_name="status",
        value_name="fixture_count",
    )
    assert chart_data["fixture_count"].tolist() == [9, 6, 0, 3]
