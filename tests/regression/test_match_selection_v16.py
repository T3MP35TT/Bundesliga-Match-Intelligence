from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
MODULE_PATH = ROOT / "app_pages" / "match_selection.py"

@pytest.fixture
def match_selection(monkeypatch):
    """Load the UI helper with a temporary Streamlit stub and restore imports."""
    fake_streamlit_module = types.ModuleType("streamlit")
    monkeypatch.setitem(sys.modules, "streamlit", fake_streamlit_module)
    spec = importlib.util.spec_from_file_location("match_selection_under_test", MODULE_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


class _RerunRequested(Exception):
    pass


class _Context:
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class _FakeStreamlit:
    def __init__(self, pressed=()):
        self.session_state = {}
        self.pressed = set(pressed)

    def container(self, **_kwargs):
        return _Context()

    def columns(self, spec, **_kwargs):
        return [_Context() for _ in spec]

    def caption(self, *_args, **_kwargs):
        return None

    def markdown(self, *_args, **_kwargs):
        return None

    def info(self, *_args, **_kwargs):
        return None

    def write(self, *_args, **_kwargs):
        return None

    def button(self, _label, *, key=None, **_kwargs):
        if key in self.pressed:
            self.pressed.remove(key)
            return True
        return False

    def rerun(self):
        raise _RerunRequested()


def _frame(count=15):
    return pd.DataFrame({
        "Match ID": list(range(1001, 1001 + count)),
        "Home": [f"Home {i}" for i in range(count)],
        "Score": ["2–1"] * count,
        "Away": [f"Away {i}" for i in range(count)],
    })


def test_open_button_stores_the_exact_match_id_and_triggers_rerun(monkeypatch, match_selection):
    fake = _FakeStreamlit(pressed={"match_test_open_1004"})
    monkeypatch.setattr(match_selection, "st", fake)

    with pytest.raises(_RerunRequested):
        match_selection.render_match_selector(
            _frame(), state_key="selected_match", key_prefix="match_test",
            columns=[("Home", "Home", 1.5), ("Score", "Score", .5), ("Away", "Away", 1.5)],
            page_size=12,
        )

    assert fake.session_state["selected_match"] == 1004


def test_selected_match_id_is_preserved_and_stale_filtered_match_is_cleared(monkeypatch, match_selection):
    fake = _FakeStreamlit()
    fake.session_state["selected_match"] = 1003
    monkeypatch.setattr(match_selection, "st", fake)

    selected = match_selection.render_match_selector(
        _frame(5), state_key="selected_match", key_prefix="match_test",
        columns=[("Home", "Home", 1.5), ("Score", "Score", .5), ("Away", "Away", 1.5)],
        page_size=12,
    )
    assert selected == 1003

    narrowed = _frame(2)
    selected = match_selection.render_match_selector(
        narrowed, state_key="selected_match", key_prefix="match_test_narrowed",
        columns=[("Home", "Home", 1.5), ("Score", "Score", .5), ("Away", "Away", 1.5)],
        page_size=12,
    )
    assert selected is None
    assert "selected_match" not in fake.session_state


def test_match_explorer_and_matchday_pages_use_official_fixture_rows_and_explicit_open_actions():
    explorer = (ROOT / "analysis_pages" / "9_Historical_Match_Explorer.py").read_text(encoding="utf-8")
    matchday = (ROOT / "analysis_pages" / "13_Matchday_Fixtures.py").read_text(encoding="utf-8")
    helper = MODULE_PATH.read_text(encoding="utf-8")

    assert "fixtures_with_local_time" in explorer
    assert '"Asia/Kolkata"' in explorer
    assert "local_date_label" in explorer and "local_time" in explorer
    assert "home_icon" in explorer and "away_icon" in explorer
    assert 'st.button(' in explorer and '"Open"' in explorer
    assert "match_archive_selected_id" in explorer
    assert "render_match_selector(" not in explorer
    assert "render_match_centre(" in explorer

    assert 'st.button("Open"' in matchday
    assert "fixture_selected_match_id" in matchday
    assert "local_date_label" in matchday and "local_time" in matchday
    assert "render_match_centre(" in matchday

    assert 'st.button("Open"' in helper
    assert "st.session_state[state_key] = match_id" in helper
    assert "st.rerun()" in helper
    assert "selection_mode" not in helper and "on_select" not in helper


def test_all_changed_python_files_parse():
    for path in [
        MODULE_PATH,
        ROOT / "app_pages" / "match_centre.py",
        ROOT / "app_pages" / "match_centre_logic.py",
        ROOT / "analysis_pages" / "9_Historical_Match_Explorer.py",
        ROOT / "analysis_pages" / "13_Matchday_Fixtures.py",
    ]:
        if path.exists():
            compile(path.read_text(encoding="utf-8"), str(path), "exec")
