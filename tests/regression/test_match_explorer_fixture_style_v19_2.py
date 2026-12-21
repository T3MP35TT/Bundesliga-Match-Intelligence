from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAGE = ROOT / "analysis_pages" / "9_Historical_Match_Explorer.py"


def test_match_explorer_uses_the_matchday_date_grouped_fixture_presentation():
    source = PAGE.read_text(encoding="utf-8")
    tree = ast.parse(source)

    assert "fixtures_with_local_time" in source
    assert '"Asia/Kolkata"' in source
    assert '"local_date", "local_day", "local_date_label"' in source
    assert "bmi-md-date" in source
    assert "bmi-md-team" in source and "bmi-md-crest" in source
    assert 'home_icon' in source and 'away_icon' in source
    assert '"FULL TIME"' in source and '"SCHEDULED"' in source
    assert "page_size = 12" in source
    assert '"match_archive_open_v19_2_{match_id}"' in source
    assert "render_match_centre(" in source
    assert "render_match_selector(" not in source

    # The page remains a regular Streamlit page, not a generated static fixture image.
    assert any(isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "button" for node in ast.walk(tree))


def test_match_explorer_preserves_filters_and_uses_score_data_for_result_counts():
    source = PAGE.read_text(encoding="utf-8")

    for required in (
        '"Competition"', '"Season"', '"Club"', '"Matchday"', '"Result"',
        '"Search teams"', '"Home win"', '"Draw"', '"Away win"', '"Not completed"',
        "completed_mask(filtered)", "filtered.recorded_goal_events", 'filtered.loc[filtered_complete, "total_goals"]',
    ):
        assert required in source

    assert "match_archive_selected_id" in source
    assert "st.session_state[state_key] = match_id" in source
