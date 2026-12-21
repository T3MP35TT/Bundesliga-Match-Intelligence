from __future__ import annotations

import importlib.util
import json
import struct
from datetime import datetime, timezone
from pathlib import Path

import re

from app_pages import api_football_player_photos as photos


def _load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def _load_collector():
    root = Path(__file__).resolve().parents[2]
    return _load_module(root / "scripts" / "download_api_football_player_images.py", "daily_player_image_collector_v23")


def _load_worker():
    root = Path(__file__).resolve().parents[2]
    return _load_module(root / "scripts" / "daily_player_image_worker.py", "daily_player_image_worker_v23")


def test_player_name_matching_accepts_initial_only_for_given_name():
    assert photos.player_name_matches("H. Kane", "Harry Kane")
    assert photos.player_name_matches("Harry Kane", "Harry Kane")
    assert not photos.player_name_matches("Harry Kane", "Harry Maguire")


def test_team_key_normalises_known_openligadb_club_forms():
    assert photos.team_key("FC Bayern München") == photos.team_key("Bayern Munich")
    assert photos.team_key("Bayer 04 Leverkusen") == photos.team_key("Bayer Leverkusen")
    assert photos.team_key("1. FC Köln") == photos.team_key("FC Cologne")


def test_manifest_lookup_reads_local_api_football_png_only(tmp_path, monkeypatch):
    image_dir = tmp_path / "images" / "players"
    image_dir.mkdir(parents=True)
    image_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + struct.pack(">II", 100, 120) + b"\x08\x06\x00\x00\x00"
    (image_dir / "154.png").write_bytes(image_bytes)
    manifest = {"provider": "API-Football", "players": {"154": {
        "player_id": 154, "player_name": "Harry Kane", "team_name": "Bayern Munich",
        "file": "images/players/154.png", "status": "downloaded",
        "directory_matches": [{"player_name": "Harry Kane", "team_name": "FC Bayern München"}],
    }}}
    (image_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(photos, "project_root", lambda: tmp_path)
    result = photos.find_downloaded_player_photo("Harry Kane", "FC Bayern München")
    assert result is not None
    assert result["provider"] == "API-Football"
    assert result["image_data_uri"].startswith("data:image/png;base64,")


def test_manifest_refuses_wrong_club_and_nonlocal_paths(tmp_path, monkeypatch):
    image_dir = tmp_path / "images" / "players"
    image_dir.mkdir(parents=True)
    (image_dir / "154.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"x" * 100)
    manifest = {"players": {"154": {
        "player_id": 154, "player_name": "Harry Kane", "team_name": "Bayern Munich",
        "file": "images/players/154.png", "status": "downloaded",
        "directory_matches": [{"player_name": "Harry Kane", "team_name": "Bayern Munich"}],
    }}}
    (image_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(photos, "project_root", lambda: tmp_path)
    assert photos.find_downloaded_player_photo("Harry Kane", "Borussia Dortmund") is None


def test_daily_image_batch_hard_caps_at_100_and_resumes(tmp_path, monkeypatch):
    collector = _load_collector()
    monkeypatch.setattr(collector, "IMAGE_DIR", tmp_path / "images" / "players")
    monkeypatch.setattr(collector, "MANIFEST_PATH", collector.IMAGE_DIR / "manifest.json")
    monkeypatch.setattr(collector, "DAILY_PROGRESS_PATH", collector.IMAGE_DIR / "daily_progress.json")
    monkeypatch.setattr(collector, "utc_day", lambda: "2026-12-19")
    monkeypatch.setattr(collector, "utc_now", lambda: datetime(2026, 12, 19, tzinfo=timezone.utc))
    payload = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + struct.pack(">II", 120, 120) + b"\x08\x06\x00\x00\x00" + b"x" * 2500
    monkeypatch.setattr(collector, "download_image", lambda url, player_id, destination: (destination.parent.mkdir(parents=True, exist_ok=True), destination.write_bytes(payload), True)[-1])
    matched = {str(i): {"player_id": i, "player_name": f"Player {i}", "team_name": "Bayern Munich", "image_url": f"https://media.api-sports.io/football/players/{i}.png", "directory_matches": []} for i in range(1, 126)}
    first, failed, pending = collector.download_daily_batch(matched, 150)
    assert (first, failed, pending) == (100, 0, 25)
    second, _, _ = collector.download_daily_batch(matched, 100)
    assert second == 0
    progress = json.loads(collector.DAILY_PROGRESS_PATH.read_text(encoding="utf-8"))
    assert progress["images_downloaded"] == 100



def test_failed_images_do_not_block_other_players_and_retry_next_day(tmp_path, monkeypatch):
    collector = _load_collector()
    monkeypatch.setattr(collector, "IMAGE_DIR", tmp_path / "images" / "players")
    monkeypatch.setattr(collector, "MANIFEST_PATH", collector.IMAGE_DIR / "manifest.json")
    monkeypatch.setattr(collector, "DAILY_PROGRESS_PATH", collector.IMAGE_DIR / "daily_progress.json")
    current_day = {"value": "2026-12-19"}
    monkeypatch.setattr(collector, "utc_day", lambda: current_day["value"])
    monkeypatch.setattr(collector, "utc_now", lambda: datetime.fromisoformat(current_day["value"]).replace(tzinfo=timezone.utc))
    payload = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + struct.pack(">II", 120, 120) + b"\x08\x06\x00\x00\x00" + b"x" * 2500
    def fake_download(url, player_id, destination):
        if player_id == 1:
            return False
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(payload)
        return True
    monkeypatch.setattr(collector, "download_image", fake_download)
    matched = {str(i): {"player_id": i, "player_name": f"Player {i}", "team_name": "Bayern Munich", "image_url": f"https://media.api-sports.io/football/players/{i}.png", "directory_matches": []} for i in range(1, 4)}
    first, failed, pending = collector.download_daily_batch(matched, 2)
    assert (first, failed, pending) == (2, 1, 0)
    again, again_failed, _ = collector.download_daily_batch(matched, 2)
    assert (again, again_failed) == (0, 0)  # player 1 is not hammered repeatedly on the same day
    current_day["value"] = "2026-12-20"
    retry, retry_failed, _ = collector.download_daily_batch(matched, 2)
    assert (retry, retry_failed) == (0, 1)  # failed record becomes eligible again on the next UTC day

def test_free_plan_api_call_spacing_has_six_second_floor():
    collector = _load_collector()
    assert collector.MIN_API_INTERVAL_SECONDS >= 6.0
    assert collector.DEFAULT_API_CALL_BUDGET <= 80


def test_worker_is_once_per_utc_day_and_runs_again_next_day():
    worker = _load_worker()
    assert worker.should_run_for_day(None, "2026-12-19")
    assert not worker.should_run_for_day("2026-12-19", "2026-12-19")
    assert worker.should_run_for_day("2026-12-19", "2026-12-20")
    now = datetime(2026, 12, 19, 23, 59, 30, tzinfo=timezone.utc)
    assert 30 <= worker.seconds_until_next_utc_day(now) <= 40


def test_player_statistics_has_no_wikimedia_or_sportsdb_calls():
    root = Path(__file__).resolve().parents[2]
    page = (root / "analysis_pages" / "11_Player_Statistics.py").read_text(encoding="utf-8")
    assert "find_downloaded_player_photo" in page
    for forbidden in ("find_player_photo(", "find_thesportsdb_player_photo(", "wikimedia_photo", "thesportsdb_photo", "Wikimedia", "TheSportsDB"):
        assert forbidden.casefold() not in page.casefold()


def _top_level_service_block(compose_text: str, service_name: str) -> str:
    """Extract one Compose service block without requiring PyYAML in the project venv."""
    start_match = re.search(rf"(?m)^  {re.escape(service_name)}:\s*$", compose_text)
    assert start_match, f"Compose service {service_name!r} is missing"
    remainder = compose_text[start_match.end():]
    next_match = re.search(r"(?m)^(?:  [A-Za-z0-9_-]+:|[A-Za-z0-9_-]+:)\s*$", remainder)
    return remainder[:next_match.start()] if next_match else remainder


def test_compose_starts_persistent_daily_collector_with_shared_images():
    root = Path(__file__).resolve().parents[2]
    compose = (root / "docker-compose.yml").read_text(encoding="utf-8")
    worker = _top_level_service_block(compose, "player-image-collector")
    dashboard = _top_level_service_block(compose, "dashboard")
    assert re.search(r"(?m)^    restart:\s*unless-stopped\s*$", worker)
    assert 'command: ["python", "scripts/daily_player_image_worker.py"]' in worker
    assert "      - ./images:/app/images" in worker
    assert "      - ./images:/app/images" in dashboard
    assert re.search(r"(?ms)^    depends_on:\s*\n      db:\s*\n        condition: service_healthy\s*$", worker)
    assert re.search(r"(?m)^      disable: true\s*$", worker)
    assert "THESPORTSDB_API_KEY" not in compose


def test_old_provider_modules_and_scheduled_task_are_not_installed():
    root = Path(__file__).resolve().parents[2]
    assert not (root / "app_pages" / "player_photos.py").exists()
    assert not (root / "app_pages" / "thesportsdb_player_photos.py").exists()
    assert not (root / "scripts" / "REGISTER_DAILY_PLAYER_IMAGE_TASK.ps1").exists()


def test_profile_lookup_uses_season_independent_endpoint_and_never_requests_squads(tmp_path, monkeypatch):
    collector = _load_collector()
    monkeypatch.setattr(collector, "PROFILE_CACHE_PATH", tmp_path / "profile_search_cache.json")

    class FakeClient:
        def __init__(self):
            self.calls = []

        def get(self, endpoint, params):
            self.calls.append((endpoint, params))
            assert endpoint == "players/profiles"
            assert "season" not in params and "league" not in params
            return {"response": [{"player": {
                "id": 154,
                "name": "Harry Kane",
                "photo": "https://media.api-sports.io/football/players/154.png",
            }}]}

    client = FakeClient()
    directory = [{"player_name": "Harry Kane", "team_name": "FC Bayern München", "team_id": 1}]
    profiles, paused = collector.discover_profiles(client, directory)
    matched, unmatched = collector.match_directory_to_profiles(directory, profiles)

    assert not paused
    assert [call[0] for call in client.calls] == ["players/profiles"]
    assert list(matched) == ["154"]
    assert matched["154"]["directory_matches"][0]["team_name"] == "FC Bayern München"
    assert unmatched == []


def test_profile_search_matches_initial_only_when_unique():
    collector = _load_collector()
    profiles_by_term = {"kane": [{"id": 154, "name": "Harry Kane", "photo": "https://media.api-sports.io/football/players/154.png"}]}
    directory = [{"player_name": "H. Kane", "team_name": "Bayern Munich"}]
    matched, unmatched = collector.match_directory_to_profiles(directory, profiles_by_term)
    assert list(matched) == ["154"]
    assert matched["154"]["identity_match"] == "unique_initial_and_surname"
    assert not unmatched


def test_profile_search_rejects_ambiguous_initials_instead_of_guessing():
    collector = _load_collector()
    profiles_by_term = {"kane": [
        {"id": 154, "name": "Harry Kane", "photo": "https://media.api-sports.io/football/players/154.png"},
        {"id": 991, "name": "Harvey Kane", "photo": "https://media.api-sports.io/football/players/991.png"},
    ]}
    directory = [{"player_name": "H. Kane", "team_name": "Bayern Munich"}]
    matched, unmatched = collector.match_directory_to_profiles(directory, profiles_by_term)
    assert matched == {}
    assert unmatched[0]["reason"] == "ambiguous player name; not assigned"


def test_profile_search_cache_resumes_after_daily_api_budget(tmp_path, monkeypatch):
    collector = _load_collector()
    monkeypatch.setattr(collector, "PROFILE_CACHE_PATH", tmp_path / "profile_search_cache.json")

    class FakeClient:
        def __init__(self):
            self.calls = []

        def get(self, endpoint, params):
            self.calls.append(params["search"])
            if params["search"] == "musiala":
                raise collector.ApiBudgetExceeded("budget reached")
            return {"response": [{"player": {
                "id": 154, "name": "Harry Kane",
                "photo": "https://media.api-sports.io/football/players/154.png",
            }}]}

    directory = [
        {"player_name": "Harry Kane", "team_name": "Bayern Munich"},
        {"player_name": "Jamal Musiala", "team_name": "Bayern Munich"},
    ]
    client = FakeClient()
    profiles, paused = collector.discover_profiles(client, directory)
    assert paused
    assert client.calls == ["kane", "musiala"]
    matched, unmatched = collector.match_directory_to_profiles(directory, profiles)
    assert list(matched) == ["154"]
    assert unmatched[0]["reason"] == "profile lookup pending API quota"

    # The next container/day run reuses the cached Kane profile and requests Musiala again.
    client2 = FakeClient()
    client2.get = lambda endpoint, params: {"response": [{"player": {
        "id": 345, "name": "Jamal Musiala",
        "photo": "https://media.api-sports.io/football/players/345.png",
    }}]}
    profiles2, paused2 = collector.discover_profiles(client2, directory)
    matched2, unmatched2 = collector.match_directory_to_profiles(directory, profiles2)
    assert not paused2
    assert list(matched2) == ["154", "345"]
    assert not unmatched2


def test_profile_search_term_uses_long_surname_and_short_surnames_are_reported():
    collector = _load_collector()
    assert collector._profile_search_term("M. Kovář Jr.") == "kovar"
    assert collector._profile_search_term("H. Ito") is None
    matched, unmatched = collector.match_directory_to_profiles(
        [{"player_name": "H. Ito", "team_name": "Bayern Munich"}], {}
    )
    assert matched == {}
    assert unmatched[0]["reason"] == "surname shorter than API search minimum"


def test_run_initialises_progress_and_reads_2026_directory_without_sending_season_to_api(tmp_path, monkeypatch):
    collector = _load_collector()
    image_dir = tmp_path / "images" / "players"
    monkeypatch.setattr(collector, "IMAGE_DIR", image_dir)
    monkeypatch.setattr(collector, "MANIFEST_PATH", image_dir / "manifest.json")
    monkeypatch.setattr(collector, "PROFILE_CACHE_PATH", image_dir / "profile_search_cache.json")
    monkeypatch.setattr(collector, "DAILY_PROGRESS_PATH", image_dir / "daily_progress.json")
    monkeypatch.setattr(collector, "API_USAGE_PATH", image_dir / "api_request_usage.json")
    monkeypatch.setattr(collector, "LOG_PATH", tmp_path / "reports" / "collector.log")
    monkeypatch.setattr(collector, "player_directory", lambda league, season: [{
        "player_name": "Harry Kane", "team_name": "Bayern Munich", "team_id": 1,
        "league_shortcut": league, "season_start_year": season,
    }])
    monkeypatch.setenv("API_FOOTBALL_KEY", "test-key")

    class FakeClient:
        def __init__(self, key, budget):
            self.calls = []

        def get(self, endpoint, params):
            self.calls.append((endpoint, params))
            assert endpoint == "players/profiles"
            assert "season" not in params and "league" not in params
            return {"response": [{"player": {
                "id": 154, "name": "Harry Kane",
                "photo": "https://media.api-sports.io/football/players/154.png",
            }}]}

    fake_client = FakeClient("test-key", 80)
    monkeypatch.setattr(collector, "ApiClient", lambda key, budget: fake_client)
    # This test isolates season-independent profile search; squad discovery is
    # covered separately and is intentionally disabled for this focused run.
    monkeypatch.setattr(collector, "discover_team_squads", lambda *_args, **_kwargs: ({}, False))
    args = type("Args", (), {
        "league": "bl1", "season": 2026, "limit": 100,
        "max_api_requests": 80, "refresh_roster": False, "refresh_squads": False, "dry_run": True,
    })()
    assert collector.run(args) == 0
    progress = json.loads((image_dir / "daily_progress.json").read_text(encoding="utf-8"))
    assert progress["source_directory_season"] == 2026
    assert fake_client.calls == [("players/profiles", {"search": "kane"})]
