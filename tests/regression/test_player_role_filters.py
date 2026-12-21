from pathlib import Path

import pandas as pd

from app_pages.player_roles import build_player_options, format_player_label, load_player_roles

ROOT = Path(__file__).resolve().parents[2]


def test_2025_26_bl1_role_reference_contains_verified_captains_and_goalkeepers():
    roles = load_player_roles("bl1", 2025, ROOT)
    assert len(roles) >= 80
    assert int(roles.is_captain.sum()) == 18
    assert int(roles.is_goalkeeper.sum()) >= 60
    neuer = roles.loc[roles.player_name == "Manuel Neuer"].iloc[0]
    assert bool(neuer.is_captain)
    assert bool(neuer.is_goalkeeper)


def test_player_dropdown_labels_use_c_and_g_markers():
    assert format_player_label("Manuel Neuer", is_captain=True, is_goalkeeper=True) == "Manuel Neuer (C) (G)"
    assert format_player_label("Robert Andrich", is_captain=True) == "Robert Andrich (C)"
    assert format_player_label("Gregor Kobel", is_goalkeeper=True) == "Gregor Kobel (G)"
    assert format_player_label("Harry Kane") == "Harry Kane"


def test_team_filter_returns_only_players_from_selected_team():
    scorers = pd.DataFrame([
        {"player_id": 101, "player_name": "H. Kane", "team_id": 40, "team_name": "FC Bayern München", "recorded_goals": 36},
        {"player_id": 102, "player_name": "D. Undav", "team_id": 16, "team_name": "VfB Stuttgart", "recorded_goals": 19},
    ])
    roles = pd.DataFrame([
        {"team_id": 40, "player_name": "Manuel Neuer", "team_name": "FC Bayern München", "is_captain": True, "is_goalkeeper": True},
        {"team_id": 16, "player_name": "Atakan Karazor", "team_name": "VfB Stuttgart", "is_captain": True, "is_goalkeeper": False},
    ])
    bayern = build_player_options(scorers, roles, selected_team_id=40)
    assert set(bayern.player_name) == {"H. Kane", "Manuel Neuer"}
    assert set(bayern.team_id) == {40}
    assert int(bayern.loc[bayern.player_name == "H. Kane", "recorded_goals"].iloc[0]) == 36
    neuer = bayern.loc[bayern.player_name == "Manuel Neuer"].iloc[0]
    assert int(neuer.recorded_goals) == 0
    assert bool(neuer.is_captain) and bool(neuer.is_goalkeeper)


def test_role_only_players_remain_selectable_without_goal_events():
    roles = load_player_roles("bl1", 2025, ROOT)
    options = build_player_options(pd.DataFrame(), roles, selected_team_id=40)
    manuel = options.loc[options.player_name == "Manuel Neuer"].iloc[0]
    assert pd.isna(manuel.player_id)
    assert bool(manuel.is_captain) and bool(manuel.is_goalkeeper)


def test_role_lookup_does_not_apply_to_other_seasons_or_competitions():
    assert load_player_roles("bl2", 2025, ROOT).empty
    assert load_player_roles("bl1", 2024, ROOT).empty
