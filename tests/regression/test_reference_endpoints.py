import json
from pathlib import Path

from src.extract.reference_endpoints import collect_reference_endpoints


class FakeClient:
    def __init__(self):
        self.calls = []

    def fetch_available_teams(self, league, season, refresh=False):
        self.calls.append(("teams", league, season, refresh))
        return [{"teamId": 1, "teamName": "Example"}]

    def fetch_goal_getters(self, league, season, refresh=False):
        self.calls.append(("scorers", league, season, refresh))
        return [{"goalGetterID": 9, "goalGetterName": "Example Player", "goalCount": 12}]


def test_reference_collection_creates_only_reference_json(tmp_path: Path):
    client = FakeClient()
    result = collect_reference_endpoints(client, raw_dir=tmp_path)
    assert result["available_teams_downloaded"] == 32
    assert result["goal_getters_downloaded"] == 32
    assert len(client.calls) == 64
    assert (tmp_path / "bl1" / "2024" / "available_teams.json").exists()
    assert (tmp_path / "bl1" / "2024" / "goal_getters.json").exists()


def test_reference_collection_skips_existing_files(tmp_path: Path):
    target = tmp_path / "bl1" / "2024" / "available_teams.json"
    target.parent.mkdir(parents=True)
    target.write_text(json.dumps([{"teamId": 2}]), encoding="utf-8")
    client = FakeClient()
    result = collect_reference_endpoints(client, raw_dir=tmp_path)
    assert result["files_skipped"] == 1
    assert len(client.calls) == 63
