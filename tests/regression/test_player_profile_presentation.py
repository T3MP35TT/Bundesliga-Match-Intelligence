from pathlib import Path

from app_pages.external_player_profiles import find_external_player_profile

ROOT = Path(__file__).resolve().parents[2]


def test_filters_are_ordered_competition_season_goals_team_player():
    source = (ROOT / "analysis_pages" / "11_Player_Statistics.py").read_text(encoding="utf-8")
    positions = [
        source.index('"Competition"'),
        source.index('"Season"'),
        source.index('"Minimum recorded goals"'),
        source.index('"Team"'),
        source.index('"Player"'),
    ]
    assert positions == sorted(positions)


def test_player_event_profile_is_rendered_before_season_wide_analysis():
    source = (ROOT / "analysis_pages" / "11_Player_Statistics.py").read_text(encoding="utf-8")
    profile = source.index('section_heading("Player event profile"')
    season_analysis = source.index("# Season-wide scorer statistics")
    assert profile < season_analysis
    assert source.index("goals = query_df(", profile) < season_analysis


def test_team_player_controls_are_present_and_use_team_specific_options():
    source = (ROOT / "analysis_pages" / "11_Player_Statistics.py").read_text(encoding="utf-8")
    assert 'key=f"player_team_v18_{league}_{season}"' in source
    assert "build_player_options(" in source
    assert "selected_team_id=selected_team_id" in source
    assert 'key=f"player_detail_v18_{league}_{season}_' in source


def test_player_portrait_uses_local_api_football_cache_with_team_disambiguation():
    source = (ROOT / "analysis_pages" / "11_Player_Statistics.py").read_text(encoding="utf-8")
    assert "from app_pages.api_football_player_photos import find_downloaded_player_photo" in source
    assert "find_downloaded_player_photo(selected_name, expected_team=team_title)" in source
    assert "No local API-Football portrait is saved for this player yet" in source
    assert "No alternate image source is substituted" in source


def test_external_official_profile_is_exact_and_season_scoped():
    profile = find_external_player_profile("Niclas Füllkrug", "bl1", 2026, ROOT)
    assert profile is not None
    assert profile["position"] == "Striker"
    assert profile["shirt_number"] == 10
    assert profile["stats"]["goals"] == 11
    assert profile["stats"]["assists"] == 1
    assert profile["stats"]["shots_on_goal"] == 47
    assert profile["source_url"].startswith("https://www.bundesliga.com/")
    assert find_external_player_profile("N. Füllkrug", "bl1", 2026, ROOT) == profile
    assert find_external_player_profile("Niclas Füllkrug", "bl1", 2025, ROOT) is None
    assert find_external_player_profile("Niclas Füllkrug", "bl2", 2026, ROOT) is None
    assert find_external_player_profile("Füllkrug", "bl1", 2026, ROOT) is None


def test_player_page_distinguishes_official_profile_snapshot_from_local_event_data():
    source = (ROOT / "analysis_pages" / "11_Player_Statistics.py").read_text(encoding="utf-8")
    assert "find_external_player_profile(" in source
    assert "Open official Bundesliga profile" in source
    assert "separate from OpenLigaDB event records" in source
    assert "Season scorer leaderboard" in source
