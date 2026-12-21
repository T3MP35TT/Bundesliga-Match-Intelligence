from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app_pages.api_football_player_photos import normalise, player_name_matches  # noqa: E402


def _load_collector():
    path = ROOT / "scripts" / "download_api_football_player_images.py"
    spec = importlib.util.spec_from_file_location("portrait_collector_v24_1_test", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_transliterates_non_decomposing_latin_characters():
    assert normalise("Grønbæk") == "gronbaek"
    assert normalise("Kovař") == "kovar"
    assert normalise("Straße") == "strasse"


def test_compound_surnames_are_compared_as_a_whole():
    assert player_name_matches("Alexis Claude-Maurice", "A. Claude-Maurice")
    assert not player_name_matches("Alexis Claude-Maurice", "A. Maurice")

    assert player_name_matches("J. Simpson-Pusey", "Jahmai Simpson-Pusey")
    assert not player_name_matches("J. Simpson-Pusey", "J. Pusey")
    assert not player_name_matches("J. Simpson-Pusey", "Jason Pusey")

    assert player_name_matches("Ibrahim Maza", "I. Maza")
    assert not player_name_matches("Ibrahim Maza", "Íñigo Sainz-Maza")

    assert player_name_matches("Danny da Costa", "D. da Costa")
    assert not player_name_matches("Danny da Costa", "D. Costa")

    assert player_name_matches("Felix Götze", "F. Götze")
    assert not player_name_matches("Felix Götze", "Fabian Götze")


def test_supports_reversed_given_and_family_name_order():
    assert player_name_matches("Hee-Chan Hwang", "Hwang Hee-Chan")


def test_preserves_existing_abbreviated_directory_aliases():
    manifest_path = ROOT / "images" / "players" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    checked = 0
    for record in manifest.get("players", {}).values():
        for alias in record.get("directory_matches", []):
            assert player_name_matches(alias.get("player_name"), record.get("player_name")), (
                alias.get("player_name"), record.get("player_name")
            )
            checked += 1
    assert checked >= 100


def test_cached_profiles_resolve_six_additional_directory_entries():
    collector = _load_collector()
    cache_path = ROOT / "images" / "players" / "profile_search_cache.json"
    cache = json.loads(cache_path.read_text(encoding="utf-8"))
    queries = cache.get("queries", {})

    expected = {
        "Alexis Claude-Maurice": ("maurice", 20634),
        "J. Simpson-Pusey": ("pusey", 404656),
        "Ibrahim Maza": ("maza", 380587),
        "Danny da Costa": ("costa", 1812),
        "Felix Götze": ("gotze", 25289),
        "Hee-Chan Hwang": ("hwang", 24888),
    }
    for name, (term, expected_id) in expected.items():
        assert collector._profile_search_term(name) == term
        record = queries.get(term)
        assert isinstance(record, dict), f"Missing cached search {term!r}"
        candidates = [
            player for player in record.get("players", [])
            if player_name_matches(name, player.get("name"))
        ]
        assert len(candidates) == 1, (name, [(x.get("id"), x.get("name")) for x in candidates])
        assert int(candidates[0]["id"]) == expected_id


def test_known_ambiguous_groups_are_still_rejected():
    collector = _load_collector()
    cache = json.loads((ROOT / "images" / "players" / "profile_search_cache.json").read_text(encoding="utf-8"))
    queries = cache.get("queries", {})
    examples = {
        "A. Ibrahimovic": "ibrahimovic",
        "H. Kane": "kane",
        "Francis Onyeka": "onyeka",
        "S. Guirassy": "guirassy",
    }
    for name, term in examples.items():
        candidates = [
            player for player in queries[term].get("players", [])
            if player_name_matches(name, player.get("name"))
        ]
        assert len(candidates) > 1, (name, [(x.get("id"), x.get("name")) for x in candidates])


def test_search_terms_handle_unicode_and_last_first_names():
    collector = _load_collector()
    assert collector._profile_search_term("A. Grønbæk") == "gronbaek"
    assert collector._profile_search_term("Poulsen, Yussuf") == "poulsen"
    assert collector._profile_search_term("H. Ito") is None
