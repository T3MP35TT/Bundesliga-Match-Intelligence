import json
from pathlib import Path
from unittest.mock import Mock
import requests
from src.extract.client import OpenLigaDBClient


def test_cache_hit_avoids_second_network_request(tmp_path, monkeypatch):
    import src.extract.client as client_module
    monkeypatch.setattr(client_module, "PROCESSED_DIR", tmp_path)
    client = OpenLigaDBClient(base_url="https://example.invalid", cache_dir=tmp_path/"cache")
    monkeypatch.setattr(client, "_wait_for_slot", lambda live_league=None: None)
    response = Mock()
    response.status_code = 200
    response.json.return_value = {"ok": True}
    response.headers = {}
    response.raise_for_status.return_value = None
    client.session.get = Mock(return_value=response)
    first = client.get_json("example/path")
    second = client.get_json("example/path")
    assert first == second == {"ok": True}
    assert client.session.get.call_count == 1


def test_retry_after_respected_for_429(tmp_path, monkeypatch):
    import src.extract.client as client_module
    monkeypatch.setattr(client_module, "PROCESSED_DIR", tmp_path)
    monkeypatch.setattr(client_module, "API_MAX_RETRIES", 1)
    sleep_calls=[]
    monkeypatch.setattr(client_module.time, "sleep", lambda value: sleep_calls.append(value))
    client = OpenLigaDBClient(base_url="https://example.invalid", cache_dir=tmp_path/"cache")
    monkeypatch.setattr(client, "_wait_for_slot", lambda live_league=None: None)
    r1=Mock(status_code=429,headers={"Retry-After":"3"})
    r1.raise_for_status.return_value=None
    r2=Mock(status_code=200,headers={})
    r2.json.return_value=[1]
    r2.raise_for_status.return_value=None
    client.session.get=Mock(side_effect=[r1,r2])
    assert client.get_json("retry/path") == [1]
    assert 3.0 in sleep_calls


def test_wait_for_slot_enforces_minimum_one_second(tmp_path, monkeypatch):
    import src.extract.client as client_module
    monkeypatch.setattr(client_module, "PROCESSED_DIR", tmp_path)
    monkeypatch.setattr(client_module, "API_MIN_INTERVAL_SECONDS", 1.0)
    client = OpenLigaDBClient(base_url="https://example.invalid", cache_dir=tmp_path/"cache")
    client.state_path.write_text(json.dumps({"last_request_finished_epoch": 100.0}), encoding="utf-8")
    clock = iter([100.4, 101.1])
    monkeypatch.setattr(client_module.time, "time", lambda: next(clock))
    sleeps = []
    monkeypatch.setattr(client_module.time, "sleep", lambda value: sleeps.append(value))
    monkeypatch.setattr(client_module.random, "uniform", lambda low, high: 0.0)
    client._wait_for_slot()
    assert sleeps[0] >= 0.59
    assert sum(sleeps) >= 0.59


def test_successful_request_persists_completion_time(tmp_path, monkeypatch):
    import src.extract.client as client_module
    monkeypatch.setattr(client_module, "PROCESSED_DIR", tmp_path)
    client = OpenLigaDBClient(base_url="https://example.invalid", cache_dir=tmp_path/"cache")
    monkeypatch.setattr(client, "_wait_for_slot", lambda live_league=None: None)
    monkeypatch.setattr(client_module.time, "time", lambda: 321.5)
    response = Mock(status_code=200, headers={})
    response.json.return_value = {"ok": True}
    response.raise_for_status.return_value = None
    client.session.get = Mock(return_value=response)
    assert client.get_json("completion/path") == {"ok": True}
    state = json.loads(client.state_path.read_text(encoding="utf-8"))
    assert state["last_request_finished_epoch"] == 321.5


def test_concurrent_cache_misses_are_serialized(tmp_path, monkeypatch):
    """A second thread must not start HTTP while the first request is in flight."""
    import threading
    import time as real_time
    import src.extract.client as client_module

    monkeypatch.setattr(client_module, "PROCESSED_DIR", tmp_path)
    client = OpenLigaDBClient(base_url="https://example.invalid", cache_dir=tmp_path / "cache")
    monkeypatch.setattr(client, "_wait_for_slot", lambda live_league=None: None)
    entered = threading.Event()
    release = threading.Event()
    calls = []

    def fake_get(url, timeout):
        calls.append(url)
        if len(calls) == 1:
            entered.set()
            assert release.wait(2), "test did not release the first request"
        response = Mock(status_code=200, headers={})
        response.raise_for_status.return_value = None
        response.json.return_value = {"url": url}
        return response

    client.session.get = fake_get
    results = []
    first = threading.Thread(target=lambda: results.append(client.get_json("one", use_cache=False)))
    second = threading.Thread(target=lambda: results.append(client.get_json("two", use_cache=False)))
    first.start()
    assert entered.wait(1), "first HTTP request did not start"
    second.start()
    real_time.sleep(0.05)
    assert len(calls) == 1, "second HTTP request started before the first completed"
    release.set()
    first.join(2)
    second.join(2)
    assert not first.is_alive() and not second.is_alive()
    assert len(calls) == 2
    assert len(results) == 2


def test_incremental_checks_completed_matchdays_in_an_active_season(tmp_path, monkeypatch):
    import json
    import src.extract.historical as historical

    monkeypatch.setattr(historical, "RAW_DIR", tmp_path)
    matches = [
        {"matchID": 1, "matchIsFinished": True, "lastUpdateDateTime": "2024-08-01T12:00:00", "group": {"groupOrderID": 1}},
        {"matchID": 2, "matchIsFinished": True, "lastUpdateDateTime": "2024-08-01T12:00:00", "group": {"groupOrderID": 1}},
        {"matchID": 3, "matchIsFinished": False, "lastUpdateDateTime": "2024-08-02T12:00:00", "group": {"groupOrderID": 2}},
        {"matchID": 4, "matchIsFinished": True, "lastUpdateDateTime": "2024-08-02T12:00:00", "group": {"groupOrderID": 2}},
    ]
    (tmp_path / "bl1_2024.json").write_text(json.dumps(matches), encoding="utf-8")

    class FakeClient:
        def __init__(self):
            self.checked = []
            self.fetched = []
        def fetch_last_change(self, league, season, matchday, refresh=True):
            self.checked.append(matchday)
            return "2024-08-10T12:00:00"
        def fetch_matchday(self, league, season, matchday, refresh=True):
            self.fetched.append(matchday)
            return [m for m in matches if m["group"]["groupOrderID"] == matchday]
        def fetch_official_table(self, league, season, refresh=True):
            return []

    client = FakeClient()
    result = historical.collect_incremental(client, leagues={"bl1": {}}, seasons=[2024])
    assert client.checked == [1, 2]
    assert client.fetched == [1, 2]
    assert result["matchdays_checked"] == 2
    assert result["matchdays_updated"] == 2


def test_supplemental_endpoints_use_expected_openligadb_paths(tmp_path, monkeypatch):
    client = OpenLigaDBClient(base_url="https://example.invalid", cache_dir=tmp_path / "cache")
    calls = []

    def fake_get_json(path, *, use_cache=True, live_league=None):
        calls.append((path, use_cache, live_league))
        return []

    monkeypatch.setattr(client, "get_json", fake_get_json)
    client.fetch_result_types()
    client.fetch_available_groups("bl1", 2025)
    client.fetch_result_infos(4500)
    assert [item[0] for item in calls] == [
        "getresulttypes", "getavailablegroups/bl1/2025", "getresultinfos/4500"
    ]


def test_live_polling_can_apply_provider_recommended_per_league_interval(tmp_path, monkeypatch):
    client = OpenLigaDBClient(base_url="https://example.invalid", cache_dir=tmp_path / "cache")
    calls = []
    monkeypatch.setattr(client, "get_json", lambda path, **kwargs: calls.append((path, kwargs)) or [])
    client.fetch_last_change("bl1", 2025, 12, live=True)
    client.fetch_matchday("bl1", 2025, 12, live=True)
    assert all(call[1]["live_league"] == "bl1" for call in calls)
