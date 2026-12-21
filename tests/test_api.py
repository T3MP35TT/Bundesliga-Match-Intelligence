"""MAIN PROJECT TEST SUITE: OpenLigaDB and enrichment client checks."""
from __future__ import annotations

from pathlib import Path

from src.extract.client import OpenLigaDBClient

ROOT = Path(__file__).resolve().parents[1]


def test_openligadb_season_and_matchday_endpoints_are_built_correctly(tmp_path, monkeypatch):
    client = OpenLigaDBClient(base_url="https://example.invalid", cache_dir=tmp_path)
    calls = []

    def fake_get_json(path, **kwargs):
        calls.append((path, kwargs))
        return {"ok": True}

    monkeypatch.setattr(client, "get_json", fake_get_json)

    assert client.fetch_season("bl1", 2024, refresh=True) == {"ok": True}
    assert client.fetch_matchday("bl2", 2023, 8, refresh=False) == {"ok": True}
    assert calls == [
        ("getmatchdata/bl1/2024", {"use_cache": False}),
        ("getmatchdata/bl2/2023/8", {"use_cache": True, "live_league": None}),
    ]


def test_api_client_and_player_image_collector_are_present():
    assert (ROOT / "src" / "extract" / "client.py").is_file()
    assert (ROOT / "scripts" / "download_api_football_player_images.py").is_file()
