"""Update legacy navigation assertions to the V18.1 page ownership contract.

This patches only two specific test functions. It does not change application code,
production data, database schema, or unrelated tests.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path


def replace_function(path: Path, function_name: str, replacement: str) -> None:
    if not path.is_file():
        raise FileNotFoundError(f"Required regression test file is missing: {path}")
    source = path.read_text(encoding="utf-8")
    pattern = re.compile(
        rf"(?ms)^def {re.escape(function_name)}\([^\n]*\):\n.*?(?=^def |\Z)"
    )
    match = pattern.search(source)
    if not match:
        # Idempotent execution: if the new contract is already present, leave it alone.
        if replacement.strip() in source:
            return
        raise RuntimeError(f"Could not find expected legacy test function {function_name} in {path}")
    updated = source[: match.start()] + replacement.rstrip() + "\n\n" + source[match.end() :]
    path.write_text(updated, encoding="utf-8", newline="\n")


def patch_project(root: Path) -> None:
    professional = root / "tests" / "test_dashboard_professional_design.py"
    enrichment = root / "tests" / "test_data_enrichment_contract.py"

    replace_function(
        professional,
        "test_four_section_pages_use_real_tabs_and_preserve_original_analysis_pages",
        '''def test_four_section_pages_use_real_tabs_and_preserve_original_analysis_pages():
    expected = {
        "league_explorer.py": [
            "2_Time_Machine_Table.py",
            "10_Club_Directory.py",
            "3_Team_Profile.py",
            "9_Historical_Match_Explorer.py",
            "13_Matchday_Fixtures.py",
        ],
        "predictions_scenarios.py": [
            "4_Match_Predictor.py",
            "5_Title_Race.py",
            "6_Home_Advantage_Lab.py",
        ],
        "players_matches.py": ["11_Player_Statistics.py"],
        "research_workbench.py": [
            "7_Model_Report_Card.py",
            "8_Data_Health.py",
            "12_SQL_Lab.py",
        ],
    }
    for section, pages in expected.items():
        source = (ROOT / "sections" / section).read_text(encoding="utf-8")
        assert "render_section(" in source
        for page in pages:
            assert page in source

    league = (ROOT / "sections" / "league_explorer.py").read_text(encoding="utf-8")
    players = (ROOT / "sections" / "players_matches.py").read_text(encoding="utf-8")
    assert "9_Historical_Match_Explorer.py" in league
    assert "13_Matchday_Fixtures.py" in league
    assert "9_Historical_Match_Explorer.py" not in players
    assert "13_Matchday_Fixtures.py" not in players''',
    )

    replace_function(
        enrichment,
        "test_matchday_fixture_tab_is_in_existing_five_section_navigation",
        '''def test_matchday_fixture_page_belongs_to_league_explorer_and_uses_match_result_facts():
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
    assert "result_stage_count" in source''',
    )

    # Verify the new contract before returning successfully.
    professional_text = professional.read_text(encoding="utf-8")
    enrichment_text = enrichment.read_text(encoding="utf-8")
    for token in (
        '"league_explorer.py": [',
        '"players_matches.py": ["11_Player_Statistics.py"]',
        '"13_Matchday_Fixtures.py"',
    ):
        if token not in professional_text:
            raise RuntimeError(f"Updated professional-design contract is missing: {token}")
    if "test_matchday_fixture_page_belongs_to_league_explorer_and_uses_match_result_facts" not in enrichment_text:
        raise RuntimeError("Updated data-enrichment navigation contract is missing")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", required=True)
    args = parser.parse_args()
    root = Path(args.project_root).resolve()
    patch_project(root)
    print("PASS: legacy navigation tests now enforce League Explorer ownership for match pages and player-only Players section.")


if __name__ == "__main__":
    main()
