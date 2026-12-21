"""MAIN PROJECT TEST SUITE: dashboard and Streamlit page checks."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_streamlit_dashboard_entrypoint_and_pages_exist():
    assert (ROOT / "app.py").is_file()
    pages = sorted((ROOT / "analysis_pages").glob("*.py"))
    assert len([page for page in pages if page.name != "__init__.py"]) >= 10
    assert (ROOT / "app_pages" / "common.py").is_file()


def test_dashboard_python_pages_compile():
    files = [ROOT / "app.py"]
    files.extend((ROOT / "analysis_pages").glob("*.py"))
    files.extend((ROOT / "app_pages").glob("*.py"))
    files = [path for path in files if path.is_file()]
    assert files
    for path in files:
        compile(path.read_text(encoding="utf-8"), str(path), "exec")


def test_dashboard_has_research_and_prediction_workspaces():
    app = (ROOT / "app.py").read_text(encoding="utf-8")
    for label in ("Executive Overview", "Predictions", "Research Workbench"):
        assert label.casefold() in app.casefold()
    assert (ROOT / "analysis_pages" / "12_SQL_Lab.py").is_file()
    assert (ROOT / "analysis_pages" / "4_Match_Predictor.py").is_file()
