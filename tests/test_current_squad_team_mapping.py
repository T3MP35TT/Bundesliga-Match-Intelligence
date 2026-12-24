from __future__ import annotations

import importlib.util
import re
import sys
import types
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "collect_current_bundesliga_squads.py"


def _normalise(value: object) -> str:
    if value is None:
        return ""
    text = unicodedata.normalize("NFKD", str(value))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.casefold().translate(str.maketrans({"ø": "o", "æ": "ae", "œ": "oe", "ł": "l", "đ": "d", "ð": "d", "þ": "th", "ß": "ss", "ı": "i", "ħ": "h", "ŋ": "n"}))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


def _team_key(value: object) -> str:
    tokens = _normalise(value).split()
    while tokens and tokens[0] in {"1", "fc", "fsv", "sv", "sc", "dsc", "tsg", "vfl", "vfb"}:
        tokens.pop(0)
    tokens = [token for token in tokens if not token.isdigit()]
    return " ".join(tokens).replace("munchen", "munich").replace("koln", "cologne")


def _load_module(monkeypatch: pytest.MonkeyPatch):
    fake_collector = types.ModuleType("download_api_football_player_images")
    fake_collector.IMAGE_DIR = Path(".")
    fake_collector.utc_now = lambda: datetime(2026, 12, 25, 0, 30, tzinfo=timezone.utc)
    fake_collector.normalise = _normalise
    fake_collector.team_key = _team_key
    fake_collector.ApiBudgetExceeded = type("ApiBudgetExceeded", (RuntimeError,), {})
    fake_collector.requests = types.SimpleNamespace()
    fake_collector._safe_player_photo_url = lambda value, player_id: None
    fake_collector.load_json = lambda path, default: default.copy()
    fake_collector.save_json = lambda path, value: None
    monkeypatch.setitem(sys.modules, "download_api_football_player_images", fake_collector)

    spec = importlib.util.spec_from_file_location("collect_current_bundesliga_squads_test", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("openliga_name", "api_name"),
    [
        ("FC Bayern München", "Bayern Munich"),
        ("Bayer 04 Leverkusen", "Bayer Leverkusen"),
        ("Borussia Mönchengladbach", "Borussia Monchengladbach"),
        ("1. FC Köln", "FC Koln"),
        ("SV 07 Elversberg", "SV Elversberg"),
        ("TSG Hoffenheim", "TSG 1899 Hoffenheim"),
        ("1. FSV Mainz 05", "Mainz 05"),
        ("1. FC Union Berlin", "Union Berlin"),
        ("SV Werder Bremen", "Werder Bremen"),
        ("DSC Arminia Bielefeld", "Arminia Bielefeld"),
    ],
)
def test_team_resolver_sanitises_query_and_matches_common_name_variants(
    monkeypatch: pytest.MonkeyPatch, openliga_name: str, api_name: str
):
    module = _load_module(monkeypatch)

    class FakeClient:
        params = None

        def get(self, endpoint, params):
            assert endpoint == "teams"
            self.params = params
            return {"response": [{"team": {"id": 123, "name": api_name, "country": "Germany"}}]}

    client = FakeClient()
    result = module._resolve_api_football_team(client, openliga_name)

    assert result == {"team_id": 123, "team_name": api_name, "country": "Germany"}
    query = client.params["search"]
    assert query == _normalise(openliga_name)
    assert query.isascii()
    assert re.fullmatch(r"[a-z0-9 ]+", query)


def test_team_resolver_does_not_guess_when_multiple_german_candidates_match(monkeypatch):
    module = _load_module(monkeypatch)

    class FakeClient:
        def get(self, endpoint, params):
            return {
                "response": [
                    {"team": {"id": 1, "name": "Bayer-Leverkusen", "country": "Germany"}},
                    {"team": {"id": 2, "name": "Bayer / Leverkusen", "country": "Germany"}},
                ]
            }

    assert module._resolve_api_football_team(FakeClient(), "Bayer 04 Leverkusen") is None


def test_team_resolver_ignores_non_german_results(monkeypatch):
    module = _load_module(monkeypatch)

    class FakeClient:
        def get(self, endpoint, params):
            return {"response": [{"team": {"id": 99, "name": "Bayern Munich", "country": "Austria"}}]}

    assert module._resolve_api_football_team(FakeClient(), "FC Bayern München") is None


def test_failed_mapping_is_retried_after_utc_day_rollover(monkeypatch):
    module = _load_module(monkeypatch)
    assert module._checked_on_current_utc_day("2026-12-25T00:01:00+00:00") is True
    assert module._checked_on_current_utc_day("2026-12-24T23:59:00+00:00") is False
    assert module._checked_on_current_utc_day("not-a-timestamp") is False
