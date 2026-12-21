from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from scripts import download_api_football_player_images as d


def profile(player_id: int, name: str) -> dict:
    return {
        "id": player_id,
        "name": name,
        "photo": f"https://media.api-sports.io/football/players/{player_id}.png",
    }


def item(name: str = "A. Ibrahimovic", team: str = "FC Augsburg", team_id: int = 95) -> dict:
    return {
        "player_name": name,
        "team_name": team,
        "team_id": team_id,
        "league_shortcut": "bl1",
        "season_start_year": 2026,
    }


def test_unique_team_squad_match_resolves_global_namesakes(monkeypatch):
    monkeypatch.setattr(d, "load_profile_cache", lambda: {"queries": {}})
    squads = {"95": {"status": "found", "players": [profile(501, "A. Ibrahimović")]}}
    profiles = {"ibrahimovic": [profile(101, "A. Ibrahimovic"), profile(202, "A. Ibrahimović")]}

    matched, unmatched = d.match_directory_to_profiles([item()], profiles, squads)

    assert not unmatched
    assert list(matched) == ["501"]
    assert matched["501"]["identity_match"] == "team_squad_unique_name"


def test_profile_candidates_are_intersected_with_team_squad(monkeypatch):
    monkeypatch.setattr(d, "load_profile_cache", lambda: {"queries": {}})
    squads = {"40": {"status": "found", "players": [profile(19937, "H. Kane")]}}
    profiles = {"kane": [profile(184, "H. Kane"), profile(19937, "H. Kane")]}

    matched, unmatched = d.match_directory_to_profiles(
        [item("H. Kane", "FC Bayern München", 40)], profiles, squads
    )

    assert not unmatched
    assert list(matched) == ["19937"]
    assert matched["19937"]["identity_match"] == "team_squad_unique_name"


def test_multiple_same_name_players_in_one_squad_stay_ambiguous(monkeypatch):
    monkeypatch.setattr(d, "load_profile_cache", lambda: {"queries": {}})
    squads = {"9": {"status": "found", "players": [profile(11, "M. Sylla"), profile(22, "M. Sylla")]}}
    profiles = {"sylla": [profile(11, "M. Sylla"), profile(22, "M. Sylla")]}

    matched, unmatched = d.match_directory_to_profiles(
        [item("M. Sylla", "FC Schalke 04", 9)], profiles, squads
    )

    assert not matched
    assert len(unmatched) == 1
    assert unmatched[0]["reason"] == "ambiguous player name; not assigned"


def test_valid_team_squad_prevents_global_wrong_club_fallback(monkeypatch):
    monkeypatch.setattr(d, "load_profile_cache", lambda: {"queries": {}})
    squads = {"95": {"status": "found", "players": [profile(999, "Different Player")]}}
    profiles = {"rieder": [profile(7157, "F. Rieder")]}

    matched, unmatched = d.match_directory_to_profiles(
        [item("F. Rieder", "FC Augsburg", 95)], profiles, squads
    )

    assert not matched
    assert unmatched[0]["reason"] == "no matching player in current team squad; not assigned"


def test_profile_only_unique_fallback_is_preserved_without_squad_data(monkeypatch):
    monkeypatch.setattr(d, "load_profile_cache", lambda: {"queries": {}})
    profiles = {"kimmich": [profile(502, "J. Kimmich")]}

    matched, unmatched = d.match_directory_to_profiles(
        [item("J. Kimmich", "FC Bayern München", 40)], profiles, None
    )

    assert not unmatched
    assert list(matched) == ["502"]
    assert matched["502"]["identity_match"] in {"exact", "unique_initial_and_surname"}


def test_short_surname_can_be_resolved_from_unique_team_squad(monkeypatch):
    monkeypatch.setattr(d, "load_profile_cache", lambda: {"queries": {}})
    squads = {"95": {"status": "found", "players": [profile(8801, "J. Bah")]}}
    matched, unmatched = d.match_directory_to_profiles(
        [item("J. Bah", "FC Augsburg", 95)], {}, squads
    )

    assert not unmatched
    assert list(matched) == ["8801"]


def test_squad_parser_validates_team_and_photo_id():
    payload = {
        "response": [{
            "team": {"id": 95, "name": "FC Augsburg"},
            "players": [
                {"id": 123, "name": "A. Player", "photo": "https://media.api-sports.io/football/players/123.png"},
                {"id": 456, "name": "Wrong photo", "photo": "https://media.api-sports.io/football/players/999.png"},
            ],
        }, {
            "team": {"id": 40, "name": "FC Bayern"},
            "players": [{"id": 789, "name": "Other team", "photo": "https://media.api-sports.io/football/players/789.png"}],
        }],
    }

    parsed = d._parse_squad_players(payload, 95)

    assert parsed == [profile(123, "A. Player")]


def test_squad_cache_reuses_fresh_records_without_api_request(tmp_path, monkeypatch):
    cache_path = tmp_path / "squad_cache.json"
    monkeypatch.setattr(d, "SQUAD_CACHE_PATH", cache_path)
    now = datetime.now(timezone.utc)
    d.save_json(cache_path, {
        "teams": {
            "95": {
                "team_id": 95,
                "team_name": "FC Augsburg",
                "players": [profile(123, "A. Player")],
                "fetched_at": now.isoformat(),
                "status": "found",
                "endpoint": "players/squads",
            }
        }
    })

    class NoCallClient:
        def get(self, *_args, **_kwargs):
            raise AssertionError("Fresh squad cache should avoid an API request")

    squads, paused = d.discover_team_squads(NoCallClient(), [item()])

    assert not paused
    assert squads["95"]["players"][0]["id"] == 123


def test_missing_squad_is_fetched_and_persisted(tmp_path, monkeypatch):
    cache_path = tmp_path / "squad_cache.json"
    monkeypatch.setattr(d, "SQUAD_CACHE_PATH", cache_path)

    class FakeClient:
        calls = []

        def get(self, endpoint, params):
            self.calls.append((endpoint, params))
            return {
                "response": [{
                    "team": {"id": 95, "name": "FC Augsburg"},
                    "players": [profile(123, "A. Player")],
                }]
            }

    client = FakeClient()
    squads, paused = d.discover_team_squads(client, [item()])

    assert not paused
    assert client.calls == [("players/squads", {"team": 95})]
    assert squads["95"]["players"][0]["id"] == 123
    assert cache_path.is_file()


def test_directory_squad_review_only_includes_non_unique_cached_matches(monkeypatch):
    monkeypatch.setattr(d, "load_profile_cache", lambda: {
        "queries": {
            "kimmich": {"players": [profile(502, "J. Kimmich")]},
            "sylla": {"players": [profile(11, "M. Sylla"), profile(22, "M. Sylla")]},
        }
    })
    directory = [
        item("J. Kimmich", "FC Bayern München", 40),
        item("M. Sylla", "FC Schalke 04", 9),
        item("J. Bah", "FC Augsburg", 95),
    ]

    review = d._directory_items_needing_squad_check(directory)

    assert [row["player_name"] for row in review] == ["M. Sylla", "J. Bah"]



def test_unique_exact_profile_is_not_added_to_squad_review(monkeypatch):
    monkeypatch.setattr(d, "load_profile_cache", lambda: {
        "queries": {
            "medina": {"players": [
                profile(1, "F. Medina"),
                profile(2, "F. Medina"),
                profile(3, "Facundo Medina"),
            ]}
        }
    })
    directory = [item("Facundo Medina", "Bayer 04 Leverkusen", 6)]
    assert d._directory_items_needing_squad_check(directory) == []
