from __future__ import annotations

import pandas as pd

from scripts.sql_lab_visuals import (
    build_team_lookup,
    classify_result,
    enrich_team_labels,
    result_header_markup,
    standings_markup,
    matches_markup,
    players_markup,
    build_chart,
    split_standings_groups,
)


def test_classifies_standings_result():
    frame = pd.DataFrame({
        "team_id": [1], "played": [34], "wins": [25], "draws": [4],
        "losses": [5], "goals_for": [80], "goals_against": [30],
        "goal_difference": [50], "points": [79], "final_rank": [1],
    })
    assert classify_result(frame) == "standings"


def test_classifies_player_leaderboard():
    frame = pd.DataFrame({"player_name": ["Alex Example"], "goals": [12], "assists": [4]})
    assert classify_result(frame) == "players"


def test_classifies_match_results():
    frame = pd.DataFrame({
        "home_team": ["Club A"], "away_team": ["Club B"],
        "home_goals": [2], "away_goals": [1],
    })
    assert classify_result(frame) == "matches"


def test_unknown_result_uses_generic_fallback():
    assert classify_result(pd.DataFrame({"source": ["A"], "note": ["B"]})) == "generic"


def test_team_lookup_uses_verified_labels_and_https_crests_only():
    metadata = pd.DataFrame({
        "team_id": [7, 8], "team_name": ["FC Example", "SC Sample"],
        "short_name": ["EXA", "SAM"],
        "icon_url": ["https://cdn.example/crest.png", "javascript:alert(1)"],
    })
    lookup = build_team_lookup(metadata)
    assert lookup["7"]["name"] == "FC Example"
    assert lookup["7"]["image"] == "https://cdn.example/crest.png"
    assert lookup["8"]["image"] is None


def test_enrichment_is_presentation_only():
    frame = pd.DataFrame({"team_id": [7], "points": [80]})
    lookup = {"7": {"name": "FC Example", "short": "EXA", "image": None}}
    enriched = enrich_team_labels(frame, lookup)
    assert "_display_team" not in frame.columns
    assert enriched.loc[0, "_display_team"] == "FC Example"


def test_standings_markup_escapes_names_and_includes_table_stats():
    frame = pd.DataFrame({
        "_display_team": ["<script>alert(1)</script>"], "final_rank": [1],
        "played": [34], "wins": [25], "draws": [4], "losses": [5],
        "goals_for": [80], "goals_against": [30], "goal_difference": [50], "points": [79],
    })
    markup = standings_markup(frame)
    assert "&lt;script&gt;" in markup
    assert "&lt;script&gt;" in markup and "<script>" not in markup
    assert "LEAGUE TABLE" not in markup  # page owns section title, renderer returns only the table
    assert "79" in markup and "GOALS" not in markup


def test_result_header_has_query_status_not_generic_kpi_cards():
    markup = result_header_markup("League standings", 18, 10, 0.123, False)
    assert "SQL MATCH CENTRE" in markup
    assert "18" in markup and "0.123s" in markup
    assert "QUERY COMPLETE" in markup


def test_team_id_match_result_is_detected():
    frame = pd.DataFrame({"home_team_id": [1], "away_team_id": [2], "home_goals": [3], "away_goals": [0]})
    assert classify_result(frame) == "matches"


def test_match_cards_resolve_verified_team_names():
    frame = pd.DataFrame({"home_team_id": [1], "away_team_id": [2], "home_goals": [2], "away_goals": [1]})
    lookup = {
        "1": {"name": "FC North", "short": "NOR", "image": None},
        "2": {"name": "SC South", "short": "SOU", "image": None},
    }
    markup = matches_markup(frame, lookup)
    assert "FC North" in markup and "SC South" in markup and "2 : 1" in markup


def test_player_leaderboard_escapes_player_name():
    frame = pd.DataFrame({"player_name": ["<b>Player</b>"], "goals": [9], "assists": [3]})
    markup = players_markup(frame)
    assert "&lt;b&gt;Player&lt;/b&gt;" in markup
    assert "<b>Player</b>" not in markup


def test_chart_uses_dark_football_palette():
    frame = pd.DataFrame({"club": ["North", "South"], "points": [70, 55]})
    figure = build_chart(frame, "club", "points", "Bar")
    assert figure.layout.paper_bgcolor == "#0d1b2e"
    assert figure.layout.plot_bgcolor == "#10263c"


def test_standings_are_split_by_competition_and_season():
    frame = pd.DataFrame({
        "league_shortcut": ["bl1", "bl1", "bl2"],
        "season_start_year": [2025, 2026, 2026],
        "team_id": [1, 2, 3], "points": [75, 80, 68], "final_rank": [1, 1, 1],
    })
    groups = split_standings_groups(frame)
    assert len(groups) == 3
    assert groups[0][0] == "bl1 · 2026/27"
    assert groups[0][1]["team_id"].tolist() == [2]
