from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[2]
HOME = ROOT / "analysis_pages" / "0_Home.py"


def test_workspace_cards_are_the_single_navigation_surface():
    source = HOME.read_text(encoding="utf-8")
    ast.parse(source)

    assert 'with st.container(key=card_key):' in source
    assert 'key=f"home_v32_1_open_{kicker.lower()}"' in source
    assert 'on_click=_open_destination' in source
    assert 'args=(target,)' in source
    assert '"Open workspace",' not in source


def test_workspace_cards_have_hover_lift_shadow_and_accent():
    source = HOME.read_text(encoding="utf-8")
    for card in ("leadership", "competition", "forecasting", "squad", "research"):
        assert f".st-key-home_v32_1_workspace_{card}:hover .bmi-workspace-card" in source
    assert "transform:translateY(-5px)" in source
    assert "box-shadow:0 15px 30px" in source
    assert "border-color:#d71920" in source
    assert "bmi-workspace-card-arrow" in source


def test_full_card_overlay_remains_keyboard_accessible_and_motion_sensitive():
    source = HOME.read_text(encoding="utf-8")
    assert 'position:absolute!important;inset:0!important;z-index:5' in source
    assert 'opacity:0!important' in source
    assert ":focus-within .bmi-workspace-card" in source
    assert "prefers-reduced-motion:reduce" in source
    for destination in (
        '📌  Executive Overview',
        '🏆  League Explorer',
        '🎯  Predictions & Scenarios',
        '⚽  Players',
        '📊  Research Workbench',
    ):
        assert destination in source
