"""Offline lookup for player portraits downloaded by the daily API-Football collector.

The dashboard never calls TheSportsDB, Wikimedia, or API-Football. It only reads
local images from the root-level images/players directory and its manifest.
"""
from __future__ import annotations

import base64
import json
import re
import unicodedata
from pathlib import Path
from typing import Any

from app_pages.player_photos import find_player_photo
from src.config import APP_MODE


def project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def player_image_dir() -> Path:
    return project_root() / "images" / "players"


def manifest_path() -> Path:
    return player_image_dir() / "manifest.json"


def normalise(value: object) -> str:
    """Return a stable ASCII search key, including non-decomposing Latin letters."""
    if value is None:
        return ""
    text = unicodedata.normalize("NFKD", str(value))
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = text.casefold().translate(str.maketrans({
        "ø": "o", "æ": "ae", "œ": "oe", "ł": "l", "đ": "d",
        "ð": "d", "þ": "th", "ß": "ss", "ı": "i", "ħ": "h", "ŋ": "n",
    }))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())

def team_key(value: object) -> str:
    tokens = normalise(value).split()
    while tokens and tokens[0] in {"1", "fc", "fsv", "sv", "sc", "tsg", "vfl", "vfb"}:
        tokens.pop(0)
    tokens = [token for token in tokens if not token.isdigit()]
    text = " ".join(tokens)
    return text.replace("munchen", "munich").replace("koln", "cologne")


def player_name_matches(requested: object, candidate: object) -> bool:
    """Match equivalent abbreviated/full names without dropping surname parts.

    The API profile endpoint omits club data, so this matcher must be strict:
    compare the complete surname tail, support a genuine first-name initial,
    preserve compound surnames, and allow exact family/given-order reversal.
    """
    wanted_raw = re.findall(r"[^\W_]+(?:-[^\W_]+)*", str(requested or "").strip(), flags=re.UNICODE)
    found_raw = re.findall(r"[^\W_]+(?:-[^\W_]+)*", str(candidate or "").strip(), flags=re.UNICODE)
    if not wanted_raw or not found_raw:
        return False

    wanted_parts = [normalise(token) for token in wanted_raw]
    found_parts = [normalise(token) for token in found_raw]
    if " ".join(wanted_parts) == " ".join(found_parts):
        return True

    # Some East Asian player profiles use family-name-first ordering.
    wanted_all = normalise(requested).split()
    found_all = normalise(candidate).split()
    if len(wanted_all) >= 2 and (
        wanted_all[-1:] + wanted_all[:-1] == found_all
        or found_all[-1:] + found_all[:-1] == wanted_all
    ):
        return True

    wanted_first = wanted_parts[0].split()[0] if wanted_parts[0] else ""
    found_first = found_parts[0].split()[0] if found_parts[0] else ""
    first_matches = (
        wanted_first == found_first
        or (len(wanted_first) == 1 and found_first.startswith(wanted_first))
        or (len(found_first) == 1 and wanted_first.startswith(found_first))
    )
    if not first_matches:
        return False

    wanted_tail = wanted_parts[1:]
    found_tail = found_parts[1:]
    if wanted_tail == found_tail:
        return True

    # Permit omitted middle names only when the final surname token is identical.
    # Do not discard surname particles (da/de/van/ter, etc.) in the comparison.
    surname_particles = {
        "da", "de", "del", "della", "dos", "das", "di", "du", "la", "le",
        "van", "von", "der", "den", "ter", "bin", "al", "el", "ibn",
    }
    if len(wanted_tail) == 1 and len(found_tail) > 1:
        return wanted_tail[-1] == found_tail[-1] and not any(
            part in surname_particles for part in found_tail[:-1]
        )
    if len(found_tail) == 1 and len(wanted_tail) > 1:
        return found_tail[-1] == wanted_tail[-1] and not any(
            part in surname_particles for part in wanted_tail[:-1]
        )
    return False

def read_manifest(path: Path | None = None) -> dict[str, Any]:
    target = path or manifest_path()
    try:
        value = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(value, dict) and isinstance(value.get("players"), dict):
            return value
    except (OSError, ValueError, TypeError):
        pass
    return {"provider": "API-Football", "players": {}}


def find_downloaded_player_photo(
    player_name: object,
    expected_team: str | None = None,
) -> dict[str, str] | None:
    """Return a data URI for a downloaded API-Football portrait, otherwise None.

    Team + name aliases are stored by the collector so the same external player ID
    can serve a specific player record without accidentally matching a namesake.
    """
    wanted_name = str(player_name or "").strip()
    wanted_team = str(expected_team or "").strip()
    if not wanted_name or not wanted_team:
        return None

    if APP_MODE == "cloud":
        # Cloud portraits are looked up in Neon and fetched from private R2.
        # Fall back only to exact, curated Wikimedia aliases when no cloud photo
        # is available or API-Football display has not been explicitly enabled.
        from app_pages.cloud_player_photos import find_cloud_player_photo

        cloud_photo = find_cloud_player_photo(wanted_name, wanted_team)
        if cloud_photo:
            return cloud_photo
        wikimedia = find_player_photo(wanted_name)
        if wikimedia and team_key(wanted_team) == team_key(wikimedia.get("team_name")):
            return {
                "player_id": "",
                "full_name": wikimedia["full_name"],
                "team_name": wikimedia["team_name"],
                "image_url": wikimedia["image_url"],
                "credit": wikimedia["credit"],
                "license": wikimedia["license"],
                "source_url": wikimedia["source_url"],
                "license_url": wikimedia["license_url"],
                "provider": "Wikimedia Commons",
            }
        return None

    manifest = read_manifest()
    matches: list[dict[str, Any]] = []
    for record in (manifest.get("players") or {}).values():
        if not isinstance(record, dict) or record.get("status") != "downloaded":
            continue
        aliases = record.get("directory_matches") or []
        for alias in aliases:
            if not isinstance(alias, dict):
                continue
            if (
                player_name_matches(wanted_name, alias.get("player_name"))
                and team_key(wanted_team) == team_key(alias.get("team_name"))
            ):
                matches.append(record)
                break

    # Fallback to the API roster name + club only when an explicit directory alias
    # wasn't stored (for example, after a manual manifest migration).
    if not matches:
        for record in (manifest.get("players") or {}).values():
            if not isinstance(record, dict) or record.get("status") != "downloaded":
                continue
            if (
                player_name_matches(wanted_name, record.get("player_name"))
                and team_key(wanted_team) == team_key(record.get("team_name"))
            ):
                matches.append(record)

    unique = {str(item.get("player_id")): item for item in matches}
    if len(unique) > 1:
        return None

    if not unique:
        # Fallback only to previously curated, exact Wikimedia aliases, and only
        # when the selected club matches the known club for that portrait.
        wikimedia = find_player_photo(wanted_name)
        if not wikimedia or team_key(wanted_team) != team_key(wikimedia.get("team_name")):
            return None
        return {
            "player_id": "",
            "full_name": wikimedia["full_name"],
            "team_name": wikimedia["team_name"],
            "image_url": wikimedia["image_url"],
            "credit": wikimedia["credit"],
            "license": wikimedia["license"],
            "source_url": wikimedia["source_url"],
            "license_url": wikimedia["license_url"],
            "provider": "Wikimedia Commons",
        }

    record = next(iter(unique.values()))

    relative = Path(str(record.get("file") or ""))
    root = project_root().resolve()
    image_path = (root / relative).resolve()
    image_dir = (root / "images" / "players").resolve()
    try:
        image_path.relative_to(image_dir)
    except ValueError:
        return None
    if not image_path.is_file():
        return None
    try:
        data = image_path.read_bytes()
    except OSError:
        return None
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return None

    return {
        "player_id": str(record.get("player_id", "")),
        "full_name": str(record.get("player_name") or wanted_name),
        "team_name": str(record.get("team_name") or wanted_team),
        "image_data_uri": "data:image/png;base64," + base64.b64encode(data).decode("ascii"),
        "credit": "API-Football / API-Sports",
        "license": "Provider terms and applicable image rights",
        "source_url": "https://www.api-football.com/documentation-v3",
        "license_url": "https://www.api-football.com/terms",
        "provider": "API-Football",
    }
