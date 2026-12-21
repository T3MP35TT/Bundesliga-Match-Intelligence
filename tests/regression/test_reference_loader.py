import json
from pathlib import Path

from src.database.reference_loader import _as_int, _read_list


def test_reference_integer_parser_handles_api_string_ids():
    assert _as_int("123") == 123
    assert _as_int(456) == 456
    assert _as_int(None) is None
    assert _as_int("not-an-id") is None


def test_reference_json_loader_returns_empty_for_missing_file(tmp_path: Path):
    assert _read_list(tmp_path / "missing.json") == []


def test_reference_json_loader_reads_only_object_rows(tmp_path: Path):
    target = tmp_path / "goal_getters.json"
    target.write_text(json.dumps([{"goalGetterID": 7}, "bad-row", {"goalGetterID": 8}]), encoding="utf-8")
    assert _read_list(target) == [{"goalGetterID": 7}, {"goalGetterID": 8}]
