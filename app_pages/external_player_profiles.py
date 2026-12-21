"""Season-scoped external player-profile snapshots with explicit provenance."""
from __future__ import annotations

import json
import unicodedata
from pathlib import Path


def _normalise(name: str | None) -> str:
    if not name:
        return ""
    value = unicodedata.normalize("NFKC", " ".join(str(name).split())).casefold()
    return value


def find_external_player_profile(
    player_name: str | None, league: str, season: int, root: Path | None = None
) -> dict | None:
    """Return a verified profile only for an exact season-scoped identity."""
    if league != "bl1" or int(season) != 2026 or not player_name:
        return None
    project_root = root or Path(__file__).resolve().parents[1]
    path = project_root / "data" / "reference" / "player_profiles_bl1_2026.json"
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    key = _normalise(player_name)
    exact_aliases = {
        "n. füllkrug": "niclas füllkrug",
        "n. fuellkrug": "niclas füllkrug",
        "niclas fuellkrug": "niclas füllkrug",
    }
    key = exact_aliases.get(key, key)
    profile = payload.get("profiles", {}).get(key)
    return dict(profile) if isinstance(profile, dict) else None
