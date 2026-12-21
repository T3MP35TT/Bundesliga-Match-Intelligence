from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_league_explorer_owns_both_match_pages():
    source = (ROOT / "sections" / "league_explorer.py").read_text(encoding="utf-8")
    assert '"Match Explorer", "analysis_pages/9_Historical_Match_Explorer.py"' in source
    assert '"Matchday & Fixtures", "analysis_pages/13_Matchday_Fixtures.py"' in source


def test_players_section_is_player_only():
    source = (ROOT / "sections" / "players_matches.py").read_text(encoding="utf-8")
    assert '"Player Statistics", "analysis_pages/11_Player_Statistics.py"' in source
    assert "analysis_pages/9_Historical_Match_Explorer.py" not in source
    assert "analysis_pages/13_Matchday_Fixtures.py" not in source


def test_legacy_professional_design_expectations_are_migrated():
    source = (ROOT / "tests" / "regression" / "test_dashboard_professional_design.py").read_text(encoding="utf-8")
    assert '"league_explorer.py": [' in source
    assert '"players_matches.py": ["11_Player_Statistics.py"]' in source
    assert '"13_Matchday_Fixtures.py"' in source


def test_legacy_data_enrichment_expectation_is_migrated():
    source = (ROOT / "tests" / "regression" / "test_data_enrichment_contract.py").read_text(encoding="utf-8")
    assert "test_matchday_fixture_page_belongs_to_league_explorer_and_uses_match_result_facts" in source
    assert 'AS "result_stage_count"' in source


def test_fixture_page_retains_result_stage_fact_contract():
    source = (ROOT / "analysis_pages" / "13_Matchday_Fixtures.py").read_text(encoding="utf-8")
    assert "fact_match_result" in source
    assert 'AS "result_stage_count"' in source
    assert '"Stages"' in source
    assert "result_stage_count" in source
