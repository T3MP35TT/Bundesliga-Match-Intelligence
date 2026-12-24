"""Collect portraits for currently registered BL1 and BL2 squad members only.

The current team lists come from API-Football for season 2026 (2026/27).
The current registered player lists come from players/squads?team=... .
No historical match, scorer, player-profile or career-history data is used.
"""
from __future__ import annotations

import argparse
import csv
import logging
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "scripts"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import download_api_football_player_images as collector  # noqa: E402

# API-Football v3 stable IDs: Germany Bundesliga and 2. Bundesliga.
LEAGUES = {
    "bl1": {"api_league_id": 78, "name": "1. Bundesliga"},
    "bl2": {"api_league_id": 79, "name": "2. Bundesliga"},
}
CURRENT_SEASON = 2026  # 2026/27 season, based on the project date 2026-12-24.
TEAM_LIST_CACHE = collector.IMAGE_DIR / "current_league_teams_cache.json"
CURRENT_SQUAD_CACHE = collector.IMAGE_DIR / "current_squad_cache.json"
TEAM_CACHE_MAX_AGE_HOURS = 24
SQUAD_CACHE_MAX_AGE_DAYS = 7
OPENLIGADB_BASE_URL = os.getenv("OPENLIGADB_BASE_URL", "https://api.openligadb.de").rstrip("/")
OPENLIGADB_USER_AGENT = os.getenv("OPENLIGADB_USER_AGENT", "BundesligaMatchIntelligence/1.0")
OPENLIGADB_MIN_INTERVAL_SECONDS = max(1.0, float(os.getenv("API_MIN_INTERVAL_SECONDS", "1")))
_last_openligadb_request = 0.0


def _age_is_fresh(value: object, *, hours: int | None = None, days: int | None = None) -> bool:
    if not value:
        return False
    try:
        stamp = datetime.fromisoformat(str(value))
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        age = (collector.utc_now() - stamp).total_seconds()
        limit = (hours * 3600) if hours is not None else (days or 0) * 86400
        return 0 <= age <= limit
    except (TypeError, ValueError):
        return False


def _parse_openligadb_teams(payload: object) -> list[dict[str, Any]]:
    """Parse the current season's club list from OpenLigaDB.

    OpenLigaDB is used for the league membership list because API-Football's
    free plan blocks season 2026 lookups. API-Football is still used to resolve
    its own stable team IDs and to retrieve each team's current registered squad.
    """
    if not isinstance(payload, list):
        return []
    result: dict[str, dict[str, Any]] = {}
    for row in payload:
        if not isinstance(row, dict):
            continue
        try:
            openligadb_team_id = int(row.get("teamId"))
        except (TypeError, ValueError):
            continue
        name = str(row.get("teamName") or "").strip()
        if openligadb_team_id > 0 and name:
            result[str(openligadb_team_id)] = {
                "openligadb_team_id": openligadb_team_id,
                "openligadb_team_name": name,
            }
    return sorted(result.values(), key=lambda x: collector.team_key(x["openligadb_team_name"]))


def _fetch_openligadb_teams(shortcut: str, season: int) -> list[dict[str, Any]]:
    """Fetch one current league team list from the public OpenLigaDB API."""
    global _last_openligadb_request
    elapsed = time.monotonic() - _last_openligadb_request
    if _last_openligadb_request and elapsed < OPENLIGADB_MIN_INTERVAL_SECONDS:
        time.sleep(OPENLIGADB_MIN_INTERVAL_SECONDS - elapsed)
    url = f"{OPENLIGADB_BASE_URL}/getavailableteams/{shortcut}/{season}"
    response = collector.requests.get(
        url,
        headers={"User-Agent": OPENLIGADB_USER_AGENT, "Accept": "application/json"},
        timeout=20,
    )
    _last_openligadb_request = time.monotonic()
    response.raise_for_status()
    teams = _parse_openligadb_teams(response.json())
    if not teams:
        raise RuntimeError(f"OpenLigaDB returned no teams for {shortcut}/{season}.")
    return teams


def _api_football_search_term(team_name: str) -> str:
    """Return the ASCII alphanumeric/space search format required by API-Football."""
    query = " ".join(collector.normalise(team_name).split())
    if not query or not query.isascii() or re.fullmatch(r"[a-z0-9 ]+", query) is None:
        raise ValueError(f"Could not create a valid API-Football team search for {team_name!r}.")
    return query


def _club_match_key(team_name: str) -> str:
    """Canonicalise common German club prefixes and season-number suffixes.

    Matching remains exact after normalisation; this does not use fuzzy matching.
    """
    tokens = collector.team_key(team_name).split()
    # These are club-name prefixes that API-Football and OpenLigaDB do not always
    # include consistently (for example, DSC Arminia vs Arminia Bielefeld).
    removable_prefixes = {"dsc", "sg", "ssv", "ksc"}
    while tokens and tokens[0] in removable_prefixes:
        tokens.pop(0)
    tokens = [token for token in tokens if not token.isdigit()]
    return " ".join(tokens)


def _checked_on_current_utc_day(value: object) -> bool:
    """Avoid duplicate lookups today, but retry yesterday's failed mappings after UTC reset."""
    if not value:
        return False
    try:
        stamp = datetime.fromisoformat(str(value))
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        return stamp.astimezone(timezone.utc).date() == collector.utc_now().date()
    except (TypeError, ValueError):
        return False


def _resolve_api_football_team(client: Any, openligadb_team_name: str) -> dict[str, Any] | None:
    """Resolve one German club using API-Football-safe text and exact canonical matching."""
    search_term = _api_football_search_term(openligadb_team_name)
    payload = client.get("teams", {"search": search_term})
    rows = payload.get("response")
    if not isinstance(rows, list):
        return None

    wanted_key = _club_match_key(openligadb_team_name)
    wanted_exact = collector.normalise(openligadb_team_name)
    candidates: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        team = row.get("team") if isinstance(row.get("team"), dict) else {}
        name = str(team.get("name") or "").strip()
        country = str(team.get("country") or "").strip().casefold()
        try:
            team_id = int(team.get("id"))
        except (TypeError, ValueError):
            continue
        if not name or team_id <= 0 or country != "germany":
            continue
        if _club_match_key(name) == wanted_key:
            candidates.append({"team_id": team_id, "team_name": name, "country": "Germany"})

    # Prefer a single exact normalized name. Never guess between two possible clubs.
    exact = [item for item in candidates if _club_match_key(item["team_name"]) == wanted_key
             and collector.normalise(item["team_name"]) == wanted_exact]
    if len(exact) == 1:
        return exact[0]
    if len(exact) > 1:
        return None
    if len(candidates) == 1:
        return candidates[0]
    return None

def _parse_current_squad(payload: dict[str, Any], requested_team_id: int) -> list[dict[str, Any]]:
    """Keep every named player in the current squad, including those without a photo URL."""
    parsed: dict[str, dict[str, Any]] = {}
    rows = payload.get("response")
    if not isinstance(rows, list):
        return []
    for row in rows:
        if not isinstance(row, dict):
            continue
        team = row.get("team") if isinstance(row.get("team"), dict) else {}
        try:
            response_team_id = int(team.get("id"))
        except (TypeError, ValueError):
            continue
        if response_team_id != int(requested_team_id):
            continue
        squad = row.get("players")
        if not isinstance(squad, list):
            continue
        for player in squad:
            if not isinstance(player, dict) or not player.get("id") or not player.get("name"):
                continue
            try:
                player_id = int(player["id"])
            except (TypeError, ValueError):
                continue
            parsed[str(player_id)] = {
                "id": player_id,
                "name": str(player["name"]).strip(),
                "photo": collector._safe_player_photo_url(player.get("photo"), player_id),
            }
    return sorted(parsed.values(), key=lambda row: (collector.normalise(row["name"]), row["id"]))


def load_cache(path: Path, default: dict[str, Any]) -> dict[str, Any]:
    return collector.load_json(path, default)


def discover_league_teams(
    client: Any, season: int, *, refresh: bool = False
) -> tuple[dict[str, list[dict[str, Any]]], bool, bool]:
    """Discover current league clubs without season-restricted API-Football calls.

    OpenLigaDB supplies the current BL1/BL2 club lists. Each club name is mapped
    to API-Football's stable team ID using /teams?search=NAME (no season arg).
    Then /players/squads?team=ID supplies the live registered squad.
    """
    cache = load_cache(TEAM_LIST_CACHE, {"leagues": {}})
    league_cache = cache.setdefault("leagues", {})
    result: dict[str, list[dict[str, Any]]] = {}
    paused = False
    complete = True

    for shortcut, league in LEAGUES.items():
        cache_key = f"{shortcut}:{season}"
        record = league_cache.get(cache_key)
        if not isinstance(record, dict):
            record = {}

        openligadb_teams = record.get("openligadb_teams")
        cache_fresh = (
            not refresh
            and isinstance(openligadb_teams, list)
            and openligadb_teams
            and _age_is_fresh(record.get("fetched_at"), hours=TEAM_CACHE_MAX_AGE_HOURS)
        )
        if not cache_fresh:
            try:
                openligadb_teams = _fetch_openligadb_teams(shortcut, season)
            except Exception as exc:
                logging.warning("OpenLigaDB current team-list lookup failed for %s: %s", league["name"], exc)
                paused = True
                complete = False
                continue
            # Refresh the OpenLigaDB membership list but retain stable API-Football
            # team-ID mappings and their audit trail across UTC-day runs.
            record.update({
                "league_shortcut": shortcut,
                "league_name": league["name"],
                "openligadb_season": season,
                "openligadb_teams": openligadb_teams,
                "teams": record.get("teams") if isinstance(record.get("teams"), list) else [],
                "mapping_attempts": record.get("mapping_attempts") if isinstance(record.get("mapping_attempts"), dict) else {},
                "fetched_at": collector.utc_now().isoformat(),
                "source": "OpenLigaDB current season team list + API-Football team-name mapping",
                "status": "mapping_pending",
            })
            league_cache[cache_key] = record
            collector.save_json(TEAM_LIST_CACHE, cache)
        else:
            logging.info("Using cached OpenLigaDB %s club list: %s clubs.", league["name"], len(openligadb_teams))

        mapped_by_open_id = {
            str(item.get("openligadb_team_id")): item
            for item in (record.get("teams") or [])
            if isinstance(item, dict) and item.get("openligadb_team_id") and item.get("team_id")
        }
        attempts = record.setdefault("mapping_attempts", {})
        for open_team in openligadb_teams:
            open_id = str(open_team["openligadb_team_id"])
            if open_id in mapped_by_open_id:
                continue
            previous_attempt = attempts.get(open_id, {})
            if (
                isinstance(previous_attempt, dict)
                and previous_attempt.get("status") in {"unmatched", "error"}
                and _checked_on_current_utc_day(previous_attempt.get("checked_at"))
            ):
                complete = False
                continue
            try:
                match = _resolve_api_football_team(client, open_team["openligadb_team_name"])
            except collector.ApiBudgetExceeded as exc:
                logging.warning("API request budget reached while mapping %s: %s", open_team["openligadb_team_name"], exc)
                paused = True
                complete = False
                break
            except Exception as exc:
                attempts[open_id] = {
                    "team_name": open_team["openligadb_team_name"],
                    "status": "error",
                    "reason": str(exc),
                    "checked_at": collector.utc_now().isoformat(),
                    "search_term": _api_football_search_term(open_team["openligadb_team_name"]),
                }
                collector.save_json(TEAM_LIST_CACHE, cache)
                logging.warning("API-Football team lookup failed for %s: %s", open_team["openligadb_team_name"], exc)
                complete = False
                continue

            if match is None:
                attempts[open_id] = {
                    "team_name": open_team["openligadb_team_name"],
                    "status": "unmatched",
                    "reason": "No unique German API-Football team matched the normalised club name.",
                    "checked_at": collector.utc_now().isoformat(),
                    "search_term": _api_football_search_term(open_team["openligadb_team_name"]),
                }
                logging.warning("No unique API-Football team match for current club: %s", open_team["openligadb_team_name"])
                complete = False
            else:
                mapped = {
                    "openligadb_team_id": int(open_team["openligadb_team_id"]),
                    "openligadb_team_name": open_team["openligadb_team_name"],
                    "team_id": int(match["team_id"]),
                    "team_name": open_team["openligadb_team_name"],
                    "api_team_name": match["team_name"],
                    "league_shortcut": shortcut,
                    "league_name": league["name"],
                }
                mapped_by_open_id[open_id] = mapped
                record.setdefault("teams", []).append(mapped)
                attempts[open_id] = {
                    "team_name": open_team["openligadb_team_name"],
                    "status": "matched",
                    "api_team_id": int(match["team_id"]),
                    "api_team_name": match["team_name"],
                    "checked_at": collector.utc_now().isoformat(),
                }
                logging.info("Mapped current club: %s -> API-Football %s (team %s).", open_team["openligadb_team_name"], match["team_name"], match["team_id"])
            record["status"] = "matched" if len(mapped_by_open_id) == len(openligadb_teams) else "mapping_pending"
            record["mapping_updated_at"] = collector.utc_now().isoformat()
            collector.save_json(TEAM_LIST_CACHE, cache)

        mapped_list = sorted(mapped_by_open_id.values(), key=lambda x: collector.team_key(x["team_name"]))
        record["teams"] = mapped_list
        record["status"] = "matched" if len(mapped_list) == len(openligadb_teams) else "mapping_pending"
        record["mapping_updated_at"] = collector.utc_now().isoformat()
        collector.save_json(TEAM_LIST_CACHE, cache)
        result[shortcut] = mapped_list
        if len(mapped_list) != len(openligadb_teams):
            complete = False
            unmatched = [
                {
                    "league": shortcut,
                    "openligadb_team_id": item["openligadb_team_id"],
                    "team_name": item["openligadb_team_name"],
                    "reason": attempts.get(str(item["openligadb_team_id"]), {}).get("reason", "not mapped yet"),
                }
                for item in openligadb_teams
                if str(item["openligadb_team_id"]) not in mapped_by_open_id
            ]
            report = collector.IMAGE_DIR / "unmatched_current_teams.csv"
            existing = []
            try:
                with report.open("r", encoding="utf-8-sig", newline="") as stream:
                    existing = list(csv.DictReader(stream))
            except (OSError, UnicodeError, csv.Error):
                existing = []
            combined = [row for row in existing if row.get("league") != shortcut] + unmatched
            with report.open("w", encoding="utf-8-sig", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=["league", "openligadb_team_id", "team_name", "reason"])
                writer.writeheader()
                writer.writerows(combined)

    return result, paused, complete

def discover_current_squads(
    client: Any,
    teams_by_league: dict[str, list[dict[str, Any]]],
    *,
    refresh: bool = False,
) -> tuple[dict[str, dict[str, Any]], bool]:
    cache = load_cache(CURRENT_SQUAD_CACHE, {"teams": {}})
    cached_teams = cache.setdefault("teams", {})
    squads: dict[str, dict[str, Any]] = {}
    paused = False

    work: list[dict[str, Any]] = []
    for shortcut, teams in teams_by_league.items():
        for team in teams:
            item = dict(team)
            item["league_shortcut"] = shortcut
            item["league_name"] = LEAGUES[shortcut]["name"]
            work.append(item)

    for item in work:
        team_id = str(int(item["team_id"]))
        record = cached_teams.get(team_id)
        if not refresh and isinstance(record, dict) and _age_is_fresh(
            record.get("fetched_at"), days=SQUAD_CACHE_MAX_AGE_DAYS
        ) and isinstance(record.get("players"), list):
            squads[team_id] = record
            continue

        try:
            payload = client.get("players/squads", {"team": int(team_id)})
        except collector.ApiBudgetExceeded as exc:
            logging.warning("Current squad lookup paused for %s: %s", item["team_name"], exc)
            paused = True
            break
        except Exception as exc:
            logging.warning("Current squad lookup failed for %s (%s): %s", item["team_name"], team_id, exc)
            paused = True
            continue

        players = _parse_current_squad(payload, int(team_id))
        record = {
            "team_id": int(team_id),
            "team_name": item["team_name"],
            "league_shortcut": item["league_shortcut"],
            "league_name": item["league_name"],
            "players": players,
            "fetched_at": collector.utc_now().isoformat(),
            "status": "found" if players else "no_results",
            "endpoint": "players/squads",
        }
        cached_teams[team_id] = record
        collector.save_json(CURRENT_SQUAD_CACHE, cache)
        squads[team_id] = record
        logging.info("Current squad cached: %s (%s, team %s), %s players.", item["team_name"], item["league_shortcut"], team_id, len(players))

    return squads, paused


def build_current_roster(squads: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Deduplicate player IDs while retaining club aliases for dashboard lookup."""
    roster: dict[str, dict[str, Any]] = {}
    for team_id, record in squads.items():
        if record.get("status") != "found":
            continue
        for player in record.get("players") or []:
            if not isinstance(player, dict):
                continue
            try:
                player_id = int(player.get("id"))
            except (TypeError, ValueError):
                continue
            name = str(player.get("name") or "").strip()
            photo = collector._safe_player_photo_url(player.get("photo"), player_id)
            if not name:
                continue
            key = str(player_id)
            item = roster.setdefault(key, {
                "player_id": player_id,
                "player_name": name,
                "image_url": photo,
                "directory_matches": [],
                "current_squad_memberships": [],
                "identity_match": "api_football_current_registered_squad",
            })
            if not item.get("image_url") and photo:
                item["image_url"] = photo
            alias = {
                "player_name": name,
                "team_name": str(record.get("team_name") or ""),
                "team_id": int(team_id),
                "league_shortcut": str(record.get("league_shortcut") or ""),
                "league_name": str(record.get("league_name") or ""),
                "season_start_year": CURRENT_SEASON,
                "roster_source": "API-Football players/squads",
            }
            if alias not in item["directory_matches"]:
                item["directory_matches"].append(alias)
            membership = {
                "team_id": int(team_id),
                "team_name": alias["team_name"],
                "league_shortcut": alias["league_shortcut"],
            }
            if membership not in item["current_squad_memberships"]:
                item["current_squad_memberships"].append(membership)
    return roster


def download_current_roster(roster: dict[str, dict[str, Any]], limit: int, *, complete_roster: bool) -> tuple[int, int, int, list[dict[str, str]]]:
    """Download new active-squad portraits; reuse existing valid PNGs without overwriting."""
    collector.IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    manifest = collector.load_json(collector.MANIFEST_PATH, {"provider": "API-Football", "players": {}})
    players = manifest.setdefault("players", {})
    progress = collector.load_json(collector.DAILY_PROGRESS_PATH, {"utc_date": collector.utc_day(), "images_downloaded": 0})
    if progress.get("utc_date") != collector.utc_day():
        progress = {"utc_date": collector.utc_day(), "images_downloaded": 0}
    progress.setdefault("images_downloaded", 0)
    daily_limit = min(collector.MAX_IMAGES_PER_UTC_DAY, max(0, int(limit)))
    remaining = max(0, daily_limit - int(progress.get("images_downloaded", 0)))

    queue: list[dict[str, Any]] = []
    unresolved: list[dict[str, str]] = []
    for player_id, item in roster.items():
        destination = collector.IMAGE_DIR / f"{player_id}.png"
        previous = players.get(player_id, {}) if isinstance(players.get(player_id), dict) else {}
        # Replace old aliases with current squad memberships. The PNG file itself
        # remains untouched; only the dashboard's active player-to-club mapping changes.
        merged_aliases = list(item.get("directory_matches", []))
        if destination.is_file():
            try:
                is_valid = destination.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
            except OSError:
                is_valid = False
            if is_valid:
                record = dict(previous)
                record.update({
                    "player_id": int(player_id),
                    "player_name": item["player_name"],
                    "team_name": item["directory_matches"][0]["team_name"] if item["directory_matches"] else previous.get("team_name", ""),
                    "image_url": item["image_url"],
                    "provider": "API-Football",
                    "source_url": "https://www.api-football.com/documentation-v3",
                    "terms_url": "https://www.api-football.com/terms",
                    "directory_matches": merged_aliases,
                    "current_squad_memberships": item.get("current_squad_memberships", []),
                    "identity_match": item["identity_match"],
                    "current_squad_active": True,
                    "file": f"images/players/{player_id}.png",
                    "status": "downloaded",
                })
                record["current_squad_active"] = True
                players[player_id] = record
                continue
        if not item.get("image_url"):
            record = dict(previous)
            record.update({
                "player_id": int(player_id),
                "player_name": item["player_name"],
                "team_name": item["directory_matches"][0]["team_name"] if item["directory_matches"] else previous.get("team_name", ""),
                "provider": "API-Football",
                "directory_matches": merged_aliases,
                "current_squad_memberships": item.get("current_squad_memberships", []),
                "current_squad_active": True,
                "identity_match": item["identity_match"],
            })
            if record.get("status") != "downloaded":
                record["status"] = "image_unavailable"
            players[player_id] = record
            unresolved.append({"player_id": player_id, "player_name": item["player_name"], "team_name": item["directory_matches"][0]["team_name"], "reason": "API-Football has no valid photo URL for this current squad player"})
            continue
        if previous.get("last_attempt_utc_date") == collector.utc_day():
            unresolved.append({"player_id": player_id, "player_name": item["player_name"], "team_name": item["directory_matches"][0]["team_name"], "reason": "image download already attempted today"})
            continue
        queue.append({**item, "merged_aliases": merged_aliases})

    queue.sort(key=lambda x: (collector.normalise(x["player_name"]), int(x["player_id"])))
    downloaded = failed = attempted = 0
    for item in queue:
        if downloaded >= remaining:
            break
        player_id = int(item["player_id"])
        destination = collector.IMAGE_DIR / f"{player_id}.png"
        success = collector.download_image(str(item["image_url"]), player_id, destination)
        previous = players.get(str(player_id), {}) if isinstance(players.get(str(player_id)), dict) else {}
        record = {
            "player_id": player_id,
            "player_name": item["player_name"],
            "team_name": item["directory_matches"][0]["team_name"] if item.get("directory_matches") else "",
            "image_url": item["image_url"],
            "provider": "API-Football",
            "source_url": "https://www.api-football.com/documentation-v3",
            "terms_url": "https://www.api-football.com/terms",
            "directory_matches": item.get("merged_aliases", []),
            "current_squad_memberships": item.get("current_squad_memberships", []),
            "identity_match": item["identity_match"],
            "current_squad_active": True,
            "last_attempt_utc_date": collector.utc_day(),
            "attempt_count": int(previous.get("attempt_count", 0)) + 1,
        }
        attempted += 1
        if success:
            record.update({"file": f"images/players/{player_id}.png", "status": "downloaded", "downloaded_at": collector.utc_now().isoformat()})
            downloaded += 1
            progress["images_downloaded"] = int(progress.get("images_downloaded", 0)) + 1
        else:
            record.update({"status": "pending_retry", "last_error": "image unavailable or invalid"})
            failed += 1
            unresolved.append({"player_id": str(player_id), "player_name": item["player_name"], "team_name": record["team_name"], "reason": "image unavailable or invalid"})
            logging.warning("Portrait unavailable/invalid for current player %s (ID %s).", item["player_name"], player_id)
        players[str(player_id)] = record
        collector.save_json(collector.MANIFEST_PATH, manifest)
        collector.save_json(collector.DAILY_PROGRESS_PATH, progress)

    # Only after every current club has a usable squad response do we hide old
    # non-current portraits from dashboard lookup. Physical PNG files are never deleted.
    if complete_roster:
        active_ids = set(roster)
        for old_id, old_record in players.items():
            if not isinstance(old_record, dict):
                continue
            if str(old_id) not in active_ids:
                old_record["current_squad_active"] = False
                if old_record.get("status") == "downloaded":
                    old_record["status"] = "not_current_squad"
                old_record["directory_matches"] = []
                old_record["current_squad_memberships"] = []
                players[old_id] = old_record

    # Keep all physical PNG files intact; the manifest maps only active squad players.
    manifest.update({
        "provider": "API-Football",
        "collection_scope": "currently registered squads only: 2026/27 BL1 + BL2",
        "current_season_start_year": CURRENT_SEASON,
        "current_leagues": ["bl1", "bl2"],
        "team_endpoint": "OpenLigaDB getavailableteams/{bl1|bl2}/2026 + API-Football teams?search={club_name}",
        "squad_endpoint": "API-Football players/squads?team={team_id}",
        "last_current_squad_sync_at": collector.utc_now().isoformat(),
        "current_roster_player_ids": sorted(roster.keys(), key=int),
    })
    collector.save_json(collector.MANIFEST_PATH, manifest)

    unmatched_path = collector.IMAGE_DIR / "unmatched_current_squad_players.csv"
    with unmatched_path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["player_id", "player_name", "team_name", "reason"])
        writer.writeheader()
        writer.writerows(unresolved)

    pending = max(0, len(queue) - attempted)
    return downloaded, failed, pending, unresolved


def run(args: argparse.Namespace) -> int:
    collector.configure_logging()
    collector.IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    key = os.getenv("API_FOOTBALL_KEY", "").strip()
    if not key:
        logging.error("API_FOOTBALL_KEY is missing. No API calls were made.")
        return 2

    season = int(args.season)
    budget = min(100, max(1, int(args.max_api_requests)))
    daily_limit = min(collector.MAX_IMAGES_PER_UTC_DAY, max(0, int(args.limit)))
    client = collector.ApiClient(key, budget)

    logging.info(
        "CURRENT-SQUADS-ONLY run: 2026/27 season; competitions=BL1,BL2; max_images=%s; max_API_requests=%s.",
        daily_limit, budget,
    )
    teams_by_league, teams_paused, teams_complete = discover_league_teams(client, season, refresh=bool(args.refresh_teams))
    total_teams = sum(len(value) for value in teams_by_league.values())
    logging.info(
        "Current club lists: BL1=%s, BL2=%s, total=%s.",
        len(teams_by_league.get("bl1", [])), len(teams_by_league.get("bl2", [])), total_teams,
    )
    if total_teams == 0:
        logging.error("No current BL1/BL2 team IDs could be mapped. Check OpenLigaDB connectivity and unmatched_current_teams.csv.")
        return 4 if teams_paused else 5

    squads, squads_paused = discover_current_squads(client, teams_by_league, refresh=bool(args.refresh_squads))
    expected_team_count = sum(len(value) for value in teams_by_league.values())
    complete_roster = (
        teams_complete
        and set(teams_by_league) == {"bl1", "bl2"}
        and expected_team_count > 0
        and len(squads) == expected_team_count
        and all(record.get("status") == "found" for record in squads.values())
        and not teams_paused
        and not squads_paused
    )
    roster = build_current_roster(squads)
    logging.info(
        "Current registered squads loaded: %s clubs; unique current players with valid profile/photo URLs: %s.",
        len(squads), len(roster),
    )
    if args.dry_run:
        logging.info("DRY RUN: current active squads enumerated; no images or manifest records changed.")
        return 4 if teams_paused or squads_paused else 0

    downloaded, failed, pending, unresolved = download_current_roster(roster, daily_limit, complete_roster=complete_roster)
    progress = collector.load_json(collector.DAILY_PROGRESS_PATH, {"utc_date": collector.utc_day(), "images_downloaded": 0})
    progress.update({
        "collection_scope": "currently registered squads only: 2026/27 BL1 + BL2",
        "season_start_year": season,
        "leagues": {k: len(v) for k, v in teams_by_league.items()},
        "clubs_loaded": len(squads),
        "current_squad_players": len(roster),
        "complete_current_roster_verified": bool(complete_roster),
        "images_downloaded_total_for_current_roster": sum(
            1 for pid in roster if (collector.IMAGE_DIR / f"{pid}.png").is_file()
            and (collector.IMAGE_DIR / f"{pid}.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
        ),
        "unavailable_or_retry_players": len(unresolved),
        "team_list_paused_for_quota": bool(teams_paused),
        "squad_lookup_paused_for_quota": bool(squads_paused),
        "last_current_squad_sync_at": collector.utc_now().isoformat(),
    })
    collector.save_json(collector.DAILY_PROGRESS_PATH, progress)
    logging.info(
        "Current-squad image result: downloaded=%s, failed=%s, pending downloads=%s; total current roster with local PNG=%s/%s.",
        downloaded, failed, pending, progress["images_downloaded_total_for_current_roster"], len(roster),
    )
    if teams_paused or squads_paused:
        logging.info("API request budget reached; current team/squad lookups resume next UTC day using saved caches.")
        return 4
    if not teams_complete:
        logging.warning("Current team mapping is incomplete; see images/players/unmatched_current_teams.csv. Mapped current squads were still processed; retry after reviewing unresolved club names.")
        return 5
    if pending:
        logging.info("Image download cap reached; remaining current squad portraits resume on the next UTC day.")
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Download portraits for current registered BL1/BL2 squads only.")
    parser.add_argument("--season", type=int, default=CURRENT_SEASON, help="Current season start year; default 2026 means 2026/27.")
    parser.add_argument("--limit", type=int, default=100, help="Maximum successful images per UTC day (hard cap 100).")
    parser.add_argument("--max-api-requests", type=int, default=80, help="Daily API request cap, sharing the existing project usage counter.")
    parser.add_argument("--refresh-teams", action="store_true", help="Refresh current league team lists.")
    parser.add_argument("--refresh-squads", action="store_true", help="Refresh cached current squads.")
    parser.add_argument("--dry-run", action="store_true", help="Read current teams/squads without changing images or manifest.")
    return parser.parse_args()


if __name__ == "__main__":
    raise SystemExit(run(parse_args()))
