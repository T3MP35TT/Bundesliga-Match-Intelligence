"""Regression checks for descriptive headers across all dashboard pages."""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_section_wrapper_passes_its_description_to_shared_page_header():
    source = (ROOT / "sections" / "common.py").read_text(encoding="utf-8")
    assert "page_header(title, subtitle, eyebrow)" in source
    assert "page_header(title, \"\", eyebrow)" not in source


def test_embedded_pages_keep_their_own_descriptions_in_compact_headings():
    source = (ROOT / "app_pages" / "common.py").read_text(encoding="utf-8")
    assert "section_heading(title, subtitle)" in source
    assert "section_heading(title)" not in source


def test_all_section_banners_have_distinct_nonempty_descriptions():
    expected = {
        "league_explorer.py": "Explore Bundesliga standings, club form, team profiles and upcoming fixtures",
        "predictions_scenarios.py": "Compare match forecasts, expected goals, team form and full-season simulations",
        "players_matches.py": "Discover player profiles, verified roles, goal contributions and scoring trends",
        "research_workbench.py": "Evaluate model accuracy and probability calibration, monitor data quality",
    }
    for filename, phrase in expected.items():
        source = (ROOT / "sections" / filename).read_text(encoding="utf-8")
        assert phrase in source


def test_every_analytical_page_header_has_a_nonempty_subtitle():
    pages = sorted((ROOT / "analysis_pages").glob("*.py"))
    assert len(pages) == 14
    for page in pages:
        tree = ast.parse(page.read_text(encoding="utf-8"))
        calls = [
            node for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "page_header"
        ]
        assert calls, f"{page.name} has no shared page header"
        for call in calls:
            assert len(call.args) >= 2, f"{page.name} header has no subtitle argument"
            subtitle = call.args[1]
            assert isinstance(subtitle, ast.Constant) and isinstance(subtitle.value, str)
            assert subtitle.value.strip(), f"{page.name} has an empty page description"


def test_header_descriptions_remain_escaped_and_compact_layout_is_unchanged():
    source = (ROOT / "app_pages" / "common.py").read_text(encoding="utf-8")
    assert "html.escape(str(subtitle))" in source
    assert "bmi-embedded-head" in source
    assert "_build_page_header_markup(title, subtitle, eyebrow)" in source
