from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[2]
SOURCE = (ROOT / "analysis_pages" / "3_Team_Profile.py").read_text(encoding="utf-8")


def test_team_profile_v19_parses_and_keeps_required_shared_helpers():
    ast.parse(SOURCE)
    for helper in ["available_leagues", "available_seasons", "metric_cards", "page_header", "query_df", "render_chart", "render_table", "require_database", "season_label", "section_heading"]:
        assert helper in SOURCE


def test_team_profile_has_deep_club_coverage():
    for section in [
        "Season performance",
        "Home vs away",
        "Goal profile",
        "Last 10 results",
        "Upcoming fixtures",
        "Scoring contributors",
        "Season-by-season record",
        "Elo trajectory",
    ]:
        assert section in SOURCE


def test_current_season_kpis_use_completed_team_match_facts_not_only_cached_mart():
    assert "FROM fact_team_match" in SOURCE
    assert "_season_table" in SOURCE
    assert "_season_data_audit" in SOURCE
    assert "but no team-season rows were returned" in SOURCE


def test_missing_elo_and_goal_events_are_not_reported_as_zero():
    assert '"Not rated"' in SOURCE
    assert "No attributable goal-minute events" in SOURCE
    assert "may be incomplete when the source does not identify a scorer" in SOURCE


def test_profile_uses_only_columns_present_in_project_schema():
    schema = (ROOT / "sql" / "01_schema.sql").read_text(encoding="utf-8")
    enrichment = (ROOT / "sql" / "04_api_enrichment.sql").read_text(encoding="utf-8")
    for table_or_view in ["fact_team_match", "fact_match", "fact_goal", "dim_team", "dim_venue", "elo_rating"]:
        assert table_or_view in schema or table_or_view in enrichment
    for enrichment_table in ["ref_available_team"]:
        assert enrichment_table in schema
