from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_api_client_has_no_artificial_daily_budget():
    source = (ROOT / "src" / "extract" / "client.py").read_text(encoding="utf-8")
    config = (ROOT / "src" / "config.py").read_text(encoding="utf-8")
    assert "API_DAILY_BUDGET" not in source
    assert "DailyBudgetExceeded" not in source
    assert "API_DAILY_BUDGET" not in config


def test_additive_migration_preserves_facts_and_adds_result_group_tables():
    source = (ROOT / "sql" / "04_api_enrichment.sql").read_text(encoding="utf-8")
    for token in (
        "ALTER TABLE fact_match ADD COLUMN IF NOT EXISTS group_name",
        "CREATE TABLE IF NOT EXISTS fact_match_result",
        "CREATE TABLE IF NOT EXISTS ref_result_type",
        "CREATE TABLE IF NOT EXISTS ref_available_group",
        "CREATE TABLE IF NOT EXISTS ref_competition_season",
    ):
        assert token in source
    assert "DROP TABLE" not in source
    assert "TRUNCATE" not in source


def test_player_page_reconciles_api_scorer_snapshot_with_goal_events():
    source = (ROOT / "analysis_pages" / "11_Player_Statistics.py").read_text(encoding="utf-8")
    assert "event_scorers" in source
    assert "api_reported_goals" in source
    assert "event_minus_api" in source
    assert "API scorer totals vs recorded goal events" in source


def test_matchday_fixture_page_belongs_to_league_explorer_and_uses_match_result_facts():
    league_section = (ROOT / "sections" / "league_explorer.py").read_text(encoding="utf-8")
    player_section = (ROOT / "sections" / "players_matches.py").read_text(encoding="utf-8")
    page = ROOT / "analysis_pages" / "13_Matchday_Fixtures.py"
    assert page.is_file()

    assert "Matchday & Fixtures" in league_section
    assert "Match Explorer" in league_section
    assert "13_Matchday_Fixtures.py" not in player_section
    assert "9_Historical_Match_Explorer.py" not in player_section
    assert "Player Statistics" in player_section

    source = page.read_text(encoding="utf-8")
    assert "ref_available_group" in source
    assert "fact_match_result" in source
    assert 'AS "result_stage_count"' in source
    assert '"Stages"' in source
    assert "result_stage_count" in source

def test_club_directory_uses_existing_team_identity_fields():
    source = (ROOT / "analysis_pages" / "10_Club_Directory.py").read_text(encoding="utf-8")
    assert "wikidata_id" in source
    assert "team_group_name" in source
    assert "Club code" in source
    assert "wikidata.org/wiki/" in source


def test_supplemental_collector_is_opt_in_and_does_not_force_full_history_refresh():
    source = (ROOT / "src" / "extract" / "supplemental_endpoints.py").read_text(encoding="utf-8")
    assert "--result-types" in source
    assert "--groups" in source
    assert "--force" in source
    assert "fetch_season" not in source


def test_api_pacing_observes_request_spacing_and_live_fair_use_without_daily_quota():
    source = (ROOT / "src" / "config.py").read_text(encoding="utf-8")
    assert "max(1.0" in source
    assert "max(30.0" in source
    assert "API_DAILY_BUDGET" not in source


def test_current_maintenance_scripts_bootstrap_the_project_root():
    for name in ("apply_schema.py", "load_reference_data.py", "apply_api_enrichment.py"):
        path = ROOT / "scripts" / name
        assert path.is_file(), f"Missing current maintenance script: {name}"
        source = path.read_text(encoding="utf-8")
        assert "Path(__file__).resolve().parents[1]" in source
        assert "sys.path.insert(0, str(ROOT))" in source

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "python -m src.pipeline" in readme
    assert "--from-raw" in readme


def test_api_documentation_does_not_claim_an_unsupported_numeric_quota():
    config = (ROOT / "src" / "config.py").read_text(encoding="utf-8").lower()
    readme = (ROOT / "README.md").read_text(encoding="utf-8").lower()
    guide = (ROOT / "docs" / "api_enrichment_v10.md").read_text(encoding="utf-8").lower()
    assert "60 requests per minute" not in config + readme + guide
    assert "no artificial daily" in readme
    assert "30–60 seconds per league" in readme
