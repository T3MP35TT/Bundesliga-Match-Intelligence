import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _source(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_entrypoint_clears_stale_embedded_context_before_rendering_any_page():
    source = _source("app.py")
    reset = 'st.session_state.pop("_bmi_embedded_page", None)'
    assert reset in source
    assert source.index(reset) < source.index("inject_global_styles()")
    assert source.index(reset) < source.index("runpy.run_path(str(script_path))")


def test_entrypoint_clears_embedded_context_after_page_execution_even_on_rerun_exit():
    source = _source("app.py")
    tree = ast.parse(source)
    run_call = None
    for node in ast.walk(tree):
        if isinstance(node, ast.Try):
            calls = [n for n in ast.walk(node) if isinstance(n, ast.Call)]
            if any(
                isinstance(c.func, ast.Attribute)
                and c.func.attr == "run_path"
                for c in calls
            ):
                run_call = node
                break
    assert run_call is not None, "Selected page execution must be protected by try/finally"
    assert run_call.finalbody
    final_source = "\n".join(
        ast.get_source_segment(source, statement) or ""
        for statement in run_call.finalbody
    )
    assert "_render_sidebar_context" in final_source


def test_section_renderer_still_marks_only_embedded_child_pages_and_restores_context():
    source = _source("sections/common.py")
    assert 'st.session_state["_bmi_embedded_page"] = True' in source
    tree = ast.parse(source)
    child_runner = next(
        node for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == "_run_child_page"
    )
    protected_runs = [node for node in ast.walk(child_runner) if isinstance(node, ast.Try)]
    assert len(protected_runs) == 1
    final_source = "\n".join(
        ast.get_source_segment(source, statement) or ""
        for statement in protected_runs[0].finalbody
    )
    assert 'st.session_state.pop("_bmi_embedded_page", None)' in final_source
    assert 'st.session_state["_bmi_sidebar_capture_enabled"] = previous_capture' in final_source


def test_shared_header_uses_compact_heading_with_description_for_embedded_child_pages():
    source = _source("app_pages/common.py")
    assert 'st.session_state.get("_bmi_embedded_page", False)' in source
    assert "section_heading(title, subtitle)" in source
    assert "_build_page_header_markup(title, subtitle, eyebrow)" in source
