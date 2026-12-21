from pathlib import Path
import ast
import html


def _source():
    return Path("app_pages/common.py").read_text(encoding="utf-8")


def test_page_title_uses_larger_heavier_editorial_type():
    source = _source()
    assert "font-size: clamp(2.45rem, 3vw, 3.15rem);" in source
    assert "font-weight: 950;" in source
    assert "line-height: 1.02;" in source
    assert "letter-spacing: -.052em;" in source


def test_page_header_has_stronger_vertical_presence_and_accent():
    source = _source()
    assert "min-height: 138px;" in source
    assert "width: 54px;" in source
    assert ".bmi-page-title::after" in source
    assert "linear-gradient(90deg, #f05a60, #d71920)" in source


def test_page_title_remains_responsive_on_tablet_and_mobile():
    source = _source()
    assert "@media (max-width: 1050px)" in source
    assert "@media (max-width: 650px)" in source
    assert ".bmi-page-title { font-size: 1.85rem; line-height: 1.08; }" in source


def test_shared_markup_still_escapes_and_renders_the_page_title_once():
    parsed = ast.parse(_source())
    function = next(
        node for node in parsed.body
        if isinstance(node, ast.FunctionDef) and node.name == "_build_page_header_markup"
    )
    namespace = {"html": html}
    exec(compile(ast.Module(body=[function], type_ignores=[]), "app_pages/common.py", "exec"), namespace)
    markup = namespace["_build_page_header_markup"]("League Explorer", "", "COMPETITION INTELLIGENCE")
    assert markup.count('class="bmi-page-title"') == 1
    assert "League Explorer" in markup
    assert markup.count("<div") == markup.count("</div>")
    assert "bmi-pagehead-mark" in markup
