from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[2]


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_shared_page_and_section_descriptions_are_rendered():
    common = read("app_pages/common.py")
    assert "bmi-page-subtitle" in common
    assert "subtitle_html" in common
    assert "bmi-section-subtitle" in common
    assert "html.escape(str(subtitle))" in common


def test_data_insight_panel_renders_supporting_evidence_and_footnote():
    common = read("app_pages/common.py")
    assert "bmi-analysis-list" in common
    assert "bmi-analysis-item" in common
    assert "bmi-analysis-foot" in common
    assert "for item in bullets if item" in common


def test_v27_theme_has_responsive_matchday_cards_and_more_visual_hierarchy():
    common = read("app_pages/common.py")
    assert "V27 · football intelligence design system" in common
    assert ".bmi-fixture-card" in common
    assert ".bmi-prob-track" in common
    assert ".bmi-season-mode-panel" in common
    assert "@media (max-width:650px)" in common


def test_season_outlook_uses_saved_simulations_and_non_mutating_manager_scenarios():
    page = read("analysis_pages/5_Title_Race.py")
    ast.parse(page)
    assert "classify_race_view(" in page
    assert "FROM sim_results" in page
    assert "Compare the race" in page
    assert "Follow one club through the season" in page
    assert "Manager mode · change the next result" in page
    assert "forced_results=" in page
    assert "no match result or database record was changed" in page


def test_data_health_reports_latest_quality_run_window_not_all_historical_failures():
    page = read("analysis_pages/8_Data_Health.py")
    ast.parse(page)
    assert "latest_source_run" in page
    assert "latest_model_run" in page
    assert "latest_quality_runs" in page
    assert "JOIN latest_quality_runs" in page
    assert "Across the full ETL history" in page


def test_all_analysis_pages_still_parse_after_shared_ui_changes():
    pages = sorted((ROOT / "analysis_pages").glob("*.py"))
    assert len(pages) == 14
    for path in pages:
        ast.parse(path.read_text(encoding="utf-8"))
