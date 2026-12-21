from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_live_sidebar_rows_stack_labels_values_and_details():
    css = (ROOT / "app_pages" / "common.py").read_text(encoding="utf-8")
    assert "V33.2: narrow sidebar live rows use a stacked layout" in css
    assert "flex-direction:column !important" in css
    assert "align-items:stretch !important" in css
    assert "text-align:left !important" in css


def test_live_sidebar_long_values_can_wrap_without_collapsing_labels():
    css = (ROOT / "app_pages" / "common.py").read_text(encoding="utf-8")
    assert "width:100% !important" in css
    assert "max-width:100% !important" in css
    assert "min-width:0 !important" in css
    assert "white-space:normal !important" in css
    assert "overflow-wrap:anywhere !important" in css


def test_sidebar_live_markup_hierarchy_remains_label_value_detail():
    app = (ROOT / "app.py").read_text(encoding="utf-8")
    assert 'f\'<span>{html.escape(item["label"])}</span>\'' in app
    assert 'f\'<strong>{html.escape(item["value"])}</strong>\'' in app
    assert 'f\'<small>{html.escape(item.get("detail", ""))}</small>\'' in app
