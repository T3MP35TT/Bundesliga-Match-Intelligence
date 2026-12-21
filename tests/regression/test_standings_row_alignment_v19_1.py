from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
PAGE = PROJECT_ROOT / "analysis_pages" / "2_Time_Machine_Table.py"


def _source() -> str:
    return PAGE.read_text(encoding="utf-8")


def test_club_marker_and_club_details_share_one_flex_row():
    source = _source()
    assert '.bmi-v18-team-cell{display:flex;align-items:center;' in source
    assert '<td><div class="bmi-v18-team-cell">{zone_html}{club}</div></td>' in source


def test_zone_marker_is_a_fixed_width_flex_item_not_a_separate_block():
    source = _source()
    assert '.bmi-v18-zone{flex:0 0 4px;width:4px;height:26px;' in source
    assert 'vertical-align:middle;margin-right:8px' not in source


def test_standings_renderer_and_data_columns_are_preserved():
    source = _source()
    assert 'def _render_table(table: pd.DataFrame, view: str) -> None:' in source
    assert 'record.get("team_name")' in source
    assert 'record.get("icon_url")' in source
    assert 'bmi-v18-points' in source
