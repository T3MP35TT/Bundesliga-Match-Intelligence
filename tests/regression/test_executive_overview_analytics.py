from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = (ROOT / "analysis_pages" / "1_Executive_Overview.py").read_text(encoding="utf-8")


def test_overview_keeps_archive_wide_context_and_selected_season_filter():
    assert '"overview_league"' in SOURCE
    assert '"overview_season"' in SOURCE
    assert "mart_season_summary" in SOURCE
    assert "Matches in archive" in SOURCE
    assert "League performance trends" in SOURCE


def test_overview_includes_matchday_and_result_analytics():
    assert "Scoring by matchday" in SOURCE
    assert "GROUP BY matchday ORDER BY matchday" in SOURCE
    assert "Result distribution" in SOURCE
    assert "home_wins" in SOURCE and "draws" in SOURCE and "away_wins" in SOURCE


def test_overview_includes_match_scoring_patterns_and_timing():
    assert "Goals per match distribution" in SOURCE
    assert "Home vs away scoreline matrix" in SOURCE
    assert "px.imshow(" in SOURCE
    assert "Goal timing" in SOURCE
    assert "FROM fact_goal g" in SOURCE
    assert "Unknown" in SOURCE


def test_overview_includes_club_attack_defence_and_full_standings():
    assert "Club performance map" in SOURCE
    assert "Attack vs defence" in SOURCE
    assert "px.scatter(" in SOURCE
    assert "mart_team_season" in SOURCE
    assert "Complete league table" in SOURCE
    assert "Points race" in SOURCE


def test_overview_includes_fixture_spotlights_without_unavailable_attendance():
    assert "Highest-scoring matches" in SOURCE
    assert "Largest winning margins" in SOURCE
    assert "attendance" not in SOURCE.lower()
    assert "Stadium attendance coverage" not in SOURCE


def test_overview_uses_database_backed_visuals_not_static_sample_values():
    assert "query_df(" in SOURCE
    assert "render_chart(" in SOURCE
    assert "render_table(" in SOURCE
    assert "go.Figure()" in SOURCE
    assert "px.pie(" in SOURCE
    assert "px.bar(" in SOURCE
    assert "px.area(" in SOURCE
    assert "px.line(" in SOURCE
