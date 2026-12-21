from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from app_pages.page_analytics_v18 import (
    completed_mask,
    default_fixture_matchday,
    fixtures_with_local_time,
    latest_complete_matchday,
    reconcile_table,
    source_standings_table,
)
from scripts.refresh_current_season import validate_bl1_season_payload

ROOT = Path(__file__).resolve().parents[2]


def test_default_fixture_page_opens_the_first_unfinished_matchday():
    fixtures = pd.DataFrame([
        {"match_id": 1, "matchday": 13, "is_finished": True, "home_goals_ft": 2, "away_goals_ft": 0},
        {"match_id": 2, "matchday": 13, "is_finished": True, "home_goals_ft": 1, "away_goals_ft": 1},
        {"match_id": 3, "matchday": 14, "is_finished": False, "home_goals_ft": None, "away_goals_ft": None},
        {"match_id": 4, "matchday": 14, "is_finished": False, "home_goals_ft": None, "away_goals_ft": None},
    ])
    assert latest_complete_matchday(fixtures) == 13
    assert default_fixture_matchday(fixtures) == 14
    assert completed_mask(fixtures).tolist() == [True, True, False, False]


def test_fixture_local_kickoff_groups_into_user_timezone_without_changing_utc():
    fixtures = pd.DataFrame([
        {"match_id": 1, "kickoff_utc": "2026-12-18T19:30:00Z"},
    ])
    local = fixtures_with_local_time(fixtures, "Asia/Kolkata")
    assert local.iloc[0].local_day == "Saturday"
    assert local.iloc[0].local_date_label == "19 December 2026"
    assert local.iloc[0].local_time == "01:00"
    assert str(local.iloc[0].kickoff_utc).startswith("2026-12-18")


def test_source_standings_table_uses_provider_snapshot_fields_and_bundesliga_tie_order():
    teams = pd.DataFrame([
        {"team_id": 1, "team_name": "Dortmund", "short_name": "BVB", "tla": "BVB", "icon_url": "https://example.test/bvb.svg"},
        {"team_id": 2, "team_name": "Leverkusen", "short_name": "B04", "tla": "B04", "icon_url": None},
        {"team_id": 3, "team_name": "Freiburg", "short_name": "SCF", "tla": "SCF", "icon_url": None},
    ])
    official = pd.DataFrame([
        {"team_id": 1, "official_data_status": "VALID", "official_matches": 13, "official_wins": 9, "official_draws": 3, "official_losses": 1, "official_goals_for": 23, "official_goals_against": 11, "official_points": 30},
        {"team_id": 2, "official_data_status": "VALID", "official_matches": 13, "official_wins": 9, "official_draws": 1, "official_losses": 3, "official_goals_for": 32, "official_goals_against": 19, "official_points": 28},
        {"team_id": 3, "official_data_status": "VALID", "official_matches": 13, "official_wins": 8, "official_draws": 3, "official_losses": 2, "official_goals_for": 28, "official_goals_against": 14, "official_points": 27},
    ])
    table = source_standings_table(official, teams)
    assert table.team_name.tolist() == ["Dortmund", "Leverkusen", "Freiburg"]
    assert table.points.tolist() == [30, 28, 27]
    assert table["rank"].tolist() == [1, 2, 3]
    assert table.iloc[0].gd == 12


def test_table_reconciliation_counts_exact_matches_and_exposes_differences():
    computed = pd.DataFrame([
        {"team_id": 1, "played": 13, "wins": 9, "draws": 3, "losses": 1, "gf": 23, "ga": 11, "points": 30},
        {"team_id": 2, "played": 13, "wins": 9, "draws": 1, "losses": 3, "gf": 32, "ga": 19, "points": 28},
    ])
    official = pd.DataFrame([
        {"team_id": 1, "official_data_status": "VALID", "official_matches": 13, "official_wins": 9, "official_draws": 3, "official_losses": 1, "official_goals_for": 23, "official_goals_against": 11, "official_points": 30},
        {"team_id": 2, "official_data_status": "VALID", "official_matches": 13, "official_wins": 8, "official_draws": 4, "official_losses": 1, "official_goals_for": 32, "official_goals_against": 19, "official_points": 28},
    ])
    matched, comparable, differences = reconcile_table(computed, official)
    assert (matched, comparable) == (1, 2)
    assert set(differences.metric) == {"wins", "draws", "losses"}


def test_current_first_division_refresh_requires_complete_fixtures_clubs_and_table():
    validate_bl1_season_payload(306, 18, 18)
    with pytest.raises(RuntimeError, match="fixtures=305"):
        validate_bl1_season_payload(305, 18, 18)
    with pytest.raises(RuntimeError, match="official_table_rows=17"):
        validate_bl1_season_payload(306, 18, 17)
    # A partial import must be an explicit, reviewed choice.
    validate_bl1_season_payload(305, 18, 17, allow_partial=True)


def test_official_standings_page_displays_latest_provider_snapshot_not_an_old_season_default():
    source = (ROOT / "analysis_pages" / "2_Time_Machine_Table.py").read_text(encoding="utf-8")
    assert "available_seasons(league)" in source
    assert "source_standings_table(official, teams)" in source
    assert '"OpenLigaDB table snapshot"' in source
    assert "source vs match-result differences" in source
    assert "latest_complete_matchday(fixtures)" in source


def test_fixture_and_player_pages_use_current_official_style_fields_and_source_provenance():
    fixture = (ROOT / "analysis_pages" / "13_Matchday_Fixtures.py").read_text(encoding="utf-8")
    player = (ROOT / "analysis_pages" / "11_Player_Statistics.py").read_text(encoding="utf-8")
    assert "Matchday" in fixture and "Club" in fixture and 'st.button("Open"' in fixture
    assert "local_time" in fixture and "home_icon" in fixture and "away_icon" in fixture
    assert "find_external_player_profile" in player
    assert "Open official Bundesliga profile" in player
    assert "More official season metrics" in player
    assert "season-wide scorer leaderboard" in player.lower()
