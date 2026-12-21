import ast
import html
from pathlib import Path


def _load_header_builder():
    source = Path("app_pages/common.py").read_text(encoding="utf-8")
    parsed = ast.parse(source)
    function = next(
        node for node in parsed.body
        if isinstance(node, ast.FunctionDef) and node.name == "_build_page_header_markup"
    )
    isolated = ast.Module(body=[function], type_ignores=[])
    namespace = {"html": html}
    exec(compile(isolated, "app_pages/common.py", "exec"), namespace)
    return namespace["_build_page_header_markup"]


_build_page_header_markup = _load_header_builder()


def test_header_without_subtitle_is_a_single_contiguous_html_fragment():
    markup = _build_page_header_markup("League Explorer", "", "COMPETITION INTELLIGENCE")

    assert "\n" not in markup
    assert markup.startswith('<div class="bmi-pagehead">')
    assert markup.endswith("</div>")
    assert '<div class="bmi-pagehead-mark">BM</div>' in markup
    assert "</div><div class=\"bmi-pagehead-mark\">BM</div></div>" in markup
    assert markup.count("<div") == markup.count("</div>")
    assert "bmi-page-subtitle" not in markup


def test_header_with_subtitle_keeps_all_elements_in_the_same_fragment():
    markup = _build_page_header_markup(
        "Match Predictor", "Compare both clubs", "PREDICTIVE ANALYTICS"
    )

    assert "\n" not in markup
    assert '<div class="bmi-page-subtitle">Compare both clubs</div>' in markup
    assert '<div class="bmi-pagehead-mark">1X2</div>' in markup
    assert markup.count("<div") == markup.count("</div>")


def test_header_escapes_user_facing_text():
    markup = _build_page_header_markup("A < B", "x & y", "R&D")

    assert "A &lt; B" in markup
    assert "x &amp; y" in markup
    assert "R&amp;D" in markup


def test_title_card_has_extra_top_spacing():
    source = Path("app_pages/common.py").read_text(encoding="utf-8")
    assert "margin: .72rem 0 1.35rem;" in source
