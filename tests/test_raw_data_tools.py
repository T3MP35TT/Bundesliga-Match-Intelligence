"""Offline tests for raw-data packaging, restore safety and season auditing."""
from __future__ import annotations

import json
from pathlib import Path
import zipfile

import pytest

from scripts.audit_raw_data import audit_raw_data
from scripts.package_raw_data import package_raw_data
from scripts.restore_raw_data import restore_raw_data


def _sample_match(match_id: int, home_id: int, away_id: int) -> dict:
    return {
        "matchID": match_id,
        "matchDateTimeUTC": "2010-08-01T15:30:00Z",
        "matchIsFinished": True,
        "team1": {"teamId": home_id},
        "team2": {"teamId": away_id},
        "matchResults": [{
            "resultName": "Endergebnis", "resultTypeID": 2,
            "pointsTeam1": 1, "pointsTeam2": 0, "resultOrderID": 2,
        }],
        "goals": [],
    }


def test_raw_archive_round_trip_only_restores_data_raw(tmp_path):
    source_root = tmp_path / "source"
    raw_dir = source_root / "data" / "raw"
    raw_dir.mkdir(parents=True)
    (raw_dir / "bl1_2010.json").write_text("[]", encoding="utf-8")
    (raw_dir / "nested.json").write_text("{\"ok\": true}", encoding="utf-8")
    (source_root / "private.txt").write_text("not part of raw bundle", encoding="utf-8")

    archive = tmp_path / "raw.zip"
    result = package_raw_data(raw_dir, archive)
    assert result["files"] == 2

    restored_root = tmp_path / "restored"
    restored = restore_raw_data(archive, restored_root)
    assert restored["files_restored"] == 2
    assert (restored_root / "data" / "raw" / "bl1_2010.json").read_text(encoding="utf-8") == "[]"
    assert not (restored_root / "private.txt").exists()


def test_raw_archive_restore_rejects_path_traversal(tmp_path):
    archive = tmp_path / "unsafe.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("data/raw/../../outside.txt", "unsafe")
    with pytest.raises(ValueError, match="Unsafe path"):
        restore_raw_data(archive, tmp_path / "project")
    assert not (tmp_path / "outside.txt").exists()


def test_raw_audit_checks_complete_season_without_api_calls(tmp_path):
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    matches = [
        _sample_match(1, 10, 20),
        _sample_match(2, 20, 10),
    ]
    (raw_dir / "bl1_2010.json").write_text(json.dumps(matches), encoding="utf-8")
    official = [
        {"teamInfoId": 10, "points": 3, "matches": 2, "won": 1, "draw": 0,
         "lost": 1, "goals": 1, "opponentGoals": 1, "goalDiff": 0},
        {"teamInfoId": 20, "points": 3, "matches": 2, "won": 1, "draw": 0,
         "lost": 1, "goals": 1, "opponentGoals": 1, "goalDiff": 0},
    ]
    (raw_dir / "bl1_2010_official_table.json").write_text(json.dumps(official), encoding="utf-8")

    result = audit_raw_data(
        raw_dir, leagues=("bl1",), seasons=(2010,),
        expected_matches=2, expected_teams=2, expected_appearances=2,
    )
    assert result["status"] == "PASS"
    assert result["historical_match_rows"] == 2
    assert result["historical_finished_match_rows"] == 2
    assert result["unusable_official_table_snapshots"] == []
