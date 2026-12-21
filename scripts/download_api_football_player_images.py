"""Download up to 100 API-Football player portraits per UTC day.

The project directory is resolved through the season-independent
``players/profiles?search=<lastname>`` endpoint. This avoids requesting
season-specific Bundesliga squads, which are outside the API-Football free
plan's 2022-2024 data window. Search responses are cached and the collector
resumes over multiple UTC days within its API request budget.
"""
from __future__ import annotations

import argparse
import csv
import json
import logging
import os
import re
import struct
import sys
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests
from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# src.config loads the project-local .env and builds the PostgreSQL URL.
from src.database.connection import get_engine  # noqa: E402
from app_pages.api_football_player_photos import (  # noqa: E402
    normalise,
    player_name_matches,
    team_key,
)

API_ROOT = "https://v3.football.api-sports.io"
MEDIA_HOST = "media.api-sports.io"
DEFAULT_LEAGUE_ID = 78  # Germany - Bundesliga in API-Football v3.
MAX_IMAGES_PER_UTC_DAY = 100
DEFAULT_API_CALL_BUDGET = 80  # Leave headroom within the 100-request free plan.
REQUEST_TIMEOUT = 20
MIN_API_INTERVAL_SECONDS = max(6.2, float(os.getenv("API_FOOTBALL_MIN_REQUEST_INTERVAL_SECONDS", "6.2")))

IMAGE_DIR = ROOT / "images" / "players"
MANIFEST_PATH = IMAGE_DIR / "manifest.json"
PROFILE_CACHE_PATH = IMAGE_DIR / "profile_search_cache.json"
DAILY_PROGRESS_PATH = IMAGE_DIR / "daily_progress.json"
API_USAGE_PATH = IMAGE_DIR / "api_request_usage.json"
SQUAD_CACHE_PATH = IMAGE_DIR / "squad_cache.json"
LOG_PATH = ROOT / "reports" / "player_image_collection.log"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_day() -> str:
    return utc_now().date().isoformat()


def load_json(path: Path, default: dict[str, Any]) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else default.copy()
    except (OSError, ValueError, TypeError):
        return default.copy()


def save_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporary, path)


def configure_logging() -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        handlers=[logging.StreamHandler(), logging.FileHandler(LOG_PATH, encoding="utf-8")],
        force=True,
    )


def env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)).strip())
    except (TypeError, ValueError):
        return default


def player_directory(league_shortcut: str, season: int) -> list[dict[str, Any]]:
    """Return precisely the player/team directory shown by Player Statistics.

    The page directory consists of non-own-goal scorers plus any separately
    maintained captain/goalkeeper roles for the selected season.
    """
    sql = text(
        """
        SELECT DISTINCT
            BTRIM(g.scorer_name) AS player_name,
            g.scoring_team_id AS team_id,
            t.team_name AS team_name,
            m.league_shortcut,
            m.season_start_year
        FROM fact_goal g
        JOIN fact_match m ON m.match_id = g.match_id
        LEFT JOIN dim_team t ON t.team_id = g.scoring_team_id
        WHERE m.league_shortcut = :league
          AND m.season_start_year = :season
          AND NOT COALESCE(g.is_own_goal, FALSE)
          AND NULLIF(BTRIM(g.scorer_name), '') IS NOT NULL
          AND g.scoring_team_id IS NOT NULL
          AND t.team_name IS NOT NULL
        ORDER BY t.team_name, BTRIM(g.scorer_name)
        """
    )
    with get_engine().connect() as connection:
        rows = connection.execute(sql, {"league": league_shortcut, "season": season}).mappings().all()
    directory = [dict(row) for row in rows]

    # Merge the verified role directory used by the page when present.
    reference_dir = ROOT / "data" / "reference"
    for role_path in sorted(reference_dir.glob("player_roles_*_*.csv")):
        try:
            with role_path.open("r", encoding="utf-8-sig", newline="") as stream:
                for row in csv.DictReader(stream):
                    if str(row.get("league_shortcut", "")).casefold() != league_shortcut.casefold():
                        continue
                    try:
                        role_season = int(row.get("season_start_year", ""))
                    except (TypeError, ValueError):
                        continue
                    if role_season != season:
                        continue
                    name = str(row.get("player_name", "")).strip()
                    team_name = str(row.get("team_name", "")).strip()
                    team_id = row.get("team_id")
                    if name and team_name:
                        directory.append({
                            "player_name": name,
                            "team_id": team_id,
                            "team_name": team_name,
                            "league_shortcut": league_shortcut,
                            "season_start_year": season,
                        })
        except (OSError, UnicodeError, csv.Error):
            logging.warning("Could not read role directory file: %s", role_path.name)

    unique: dict[tuple[str, str], dict[str, Any]] = {}
    for row in directory:
        name = str(row.get("player_name") or "").strip()
        club = str(row.get("team_name") or "").strip()
        key = (normalise(name), team_key(club))
        if name and club and key[0] and key[1]:
            unique[key] = row
    return sorted(unique.values(), key=lambda item: (team_key(item["team_name"]), normalise(item["player_name"])))


def _api_budget_state() -> dict[str, Any]:
    state = load_json(API_USAGE_PATH, {"utc_date": utc_day(), "requests_used": 0})
    if state.get("utc_date") != utc_day():
        state = {"utc_date": utc_day(), "requests_used": 0}
    return state


class ApiBudgetExceeded(RuntimeError):
    pass


class ApiClient:
    def __init__(self, key: str, daily_budget: int) -> None:
        self.key = key
        self.daily_budget = min(100, max(1, int(daily_budget)))
        self.last_request = 0.0
        previous_usage = _api_budget_state()
        persisted_remaining = previous_usage.get("provider_daily_remaining")
        try:
            self.provider_daily_remaining = int(persisted_remaining) if persisted_remaining is not None else None
        except (TypeError, ValueError):
            self.provider_daily_remaining = None
        self.session = requests.Session()
        self.session.headers.update({"x-apisports-key": key, "Accept": "application/json"})

    def get(self, endpoint: str, params: dict[str, object]) -> dict[str, Any]:
        state = _api_budget_state()
        if int(state.get("requests_used", 0)) >= self.daily_budget:
            raise ApiBudgetExceeded(
                f"Local API request safety budget reached ({self.daily_budget}/day). Try again tomorrow."
            )
        if self.provider_daily_remaining is not None and self.provider_daily_remaining <= 5:
            raise ApiBudgetExceeded(
                f"API-Football reports only {self.provider_daily_remaining} daily requests remaining; stopping with a five-call reserve."
            )
        elapsed = time.monotonic() - self.last_request
        if self.last_request and elapsed < MIN_API_INTERVAL_SECONDS:
            time.sleep(MIN_API_INTERVAL_SECONDS - elapsed)
        state["requests_used"] = int(state.get("requests_used", 0)) + 1
        save_json(API_USAGE_PATH, state)
        self.last_request = time.monotonic()
        response = self.session.get(
            f"{API_ROOT}/{endpoint.lstrip('/')}", params=params, timeout=REQUEST_TIMEOUT
        )
        response.raise_for_status()
        remaining_header = response.headers.get("x-ratelimit-requests-remaining")
        if remaining_header is not None:
            try:
                self.provider_daily_remaining = max(0, int(remaining_header))
                state["provider_daily_remaining"] = self.provider_daily_remaining
                save_json(API_USAGE_PATH, state)
            except (TypeError, ValueError):
                self.provider_daily_remaining = None
        payload = response.json()
        if not isinstance(payload, dict):
            raise RuntimeError(f"Unexpected API response for {endpoint}.")
        errors = payload.get("errors")
        if errors:
            raise RuntimeError(f"API-Football returned an error for {endpoint}: {errors}")
        return payload


def _api_league_id() -> int:
    return max(1, env_int("API_FOOTBALL_LEAGUE_ID", DEFAULT_LEAGUE_ID))


def _safe_player_photo_url(value: object, player_id: object) -> str | None:
    candidate = str(value or "").strip()
    if not candidate:
        candidate = f"https://{MEDIA_HOST}/football/players/{player_id}.png"
    parsed = urlparse(candidate)
    if parsed.scheme != "https" or parsed.hostname != MEDIA_HOST:
        return None
    if not re.fullmatch(r"/football/players/\d+\.png", parsed.path):
        return None
    try:
        if int(parsed.path.rsplit("/", 1)[-1].split(".", 1)[0]) != int(player_id):
            return None
    except (TypeError, ValueError):
        return None
    return candidate


def _profile_search_term(player_name: object) -> str | None:
    """Return a searchable surname token (API-Football requires >=4 chars).

    OpenLigaDB may supply names as "Surname, Given"; use the surname side of
    that form. Unicode transliteration is handled by the shared normalise().
    """
    raw_name = str(player_name or "").strip()
    if "," in raw_name:
        surname_side = raw_name.split(",", 1)[0].strip()
        if surname_side:
            raw_name = surname_side
    raw_tokens = re.findall(r"[^\W_]+", raw_name, flags=re.UNICODE)
    if not raw_tokens:
        return None
    for token in reversed(raw_tokens):
        cleaned = normalise(token)
        if len(cleaned) >= 4:
            return cleaned
    return None

def _parse_profile_players(payload: dict[str, Any]) -> list[dict[str, Any]]:
    players: dict[str, dict[str, Any]] = {}
    for entry in payload.get("response") or []:
        if not isinstance(entry, dict):
            continue
        player = entry.get("player") if isinstance(entry.get("player"), dict) else entry
        if not isinstance(player, dict) or not player.get("id") or not player.get("name"):
            continue
        photo_url = _safe_player_photo_url(player.get("photo"), player.get("id"))
        if not photo_url:
            continue
        try:
            player_id = int(player["id"])
        except (TypeError, ValueError):
            continue
        players[str(player_id)] = {
            "id": player_id,
            "name": str(player["name"]).strip(),
            "photo": photo_url,
        }
    return sorted(players.values(), key=lambda row: (normalise(row["name"]), row["id"]))


def load_profile_cache() -> dict[str, Any]:
    return load_json(PROFILE_CACHE_PATH, {"queries": {}})


def discover_profiles(
    client: ApiClient,
    directory: list[dict[str, Any]],
    refresh: bool = False,
) -> tuple[dict[str, list[dict[str, Any]]], bool]:
    """Search API-Football player profiles without a season parameter.

    One cached query can resolve multiple players who share a surname. If the
    daily API budget is exhausted, completed search results are retained and
    returned; later names resume on the next UTC day rather than aborting the
    image downloads already supported by cached results.
    """
    cache = load_profile_cache()
    queries = cache.setdefault("queries", {})
    wanted_by_term: dict[str, list[dict[str, Any]]] = {}
    for item in directory:
        term = _profile_search_term(item.get("player_name"))
        if term:
            wanted_by_term.setdefault(term, []).append(item)

    budget_paused = False
    for term in sorted(wanted_by_term):
        record = queries.get(term)
        cached_players = record.get("players") if isinstance(record, dict) else None
        if not refresh and isinstance(cached_players, list):
            continue
        try:
            # This endpoint is season-independent; do not pass league/season.
            payload = client.get("players/profiles", {"search": term})
        except ApiBudgetExceeded as exc:
            logging.warning("Profile search paused at API budget for surname '%s': %s", term, exc)
            budget_paused = True
            break
        except (requests.RequestException, RuntimeError, ValueError) as exc:
            logging.warning("Profile search temporarily failed for surname '%s': %s", term, exc)
            budget_paused = True
            break

        parsed = _parse_profile_players(payload)
        queries[term] = {
            "players": parsed,
            "checked_at": utc_now().isoformat(),
            "results": len(parsed),
            "status": "found" if parsed else "no_results",
            "endpoint": "players/profiles",
        }
        save_json(PROFILE_CACHE_PATH, cache)
        logging.info("Profile search '%s': %s API player records cached.", term, len(parsed))

    results: dict[str, list[dict[str, Any]]] = {}
    for term, items in wanted_by_term.items():
        record = queries.get(term, {})
        profiles = record.get("players") if isinstance(record, dict) else []
        results[term] = profiles if isinstance(profiles, list) else []
    return results, budget_paused



SQUAD_CACHE_MAX_AGE_DAYS = 7


def load_squad_cache() -> dict[str, Any]:
    return load_json(SQUAD_CACHE_PATH, {"teams": {}})


def _parse_squad_players(payload: dict[str, Any], requested_team_id: int) -> list[dict[str, Any]]:
    """Parse a current team squad and keep only validated API-Football player records."""
    parsed: dict[str, dict[str, Any]] = {}
    response = payload.get("response") or []
    if not isinstance(response, list):
        return []

    for entry in response:
        if not isinstance(entry, dict):
            continue
        team = entry.get("team") if isinstance(entry.get("team"), dict) else {}
        try:
            response_team_id = int(team.get("id"))
        except (TypeError, ValueError):
            continue
        if response_team_id != int(requested_team_id):
            continue

        squad = entry.get("players")
        if not isinstance(squad, list):
            continue
        for player in squad:
            if not isinstance(player, dict) or not player.get("id") or not player.get("name"):
                continue
            try:
                player_id = int(player["id"])
            except (TypeError, ValueError):
                continue
            photo = _safe_player_photo_url(player.get("photo"), player_id)
            if not photo:
                continue
            parsed[str(player_id)] = {
                "id": player_id,
                "name": str(player["name"]).strip(),
                "photo": photo,
            }

    return sorted(parsed.values(), key=lambda row: (normalise(row["name"]), row["id"]))


def _fresh_squad_record(record: object, now: datetime | None = None) -> bool:
    if not isinstance(record, dict) or record.get("status") not in {"found", "no_results"}:
        return False
    if not isinstance(record.get("players"), list) or not record.get("fetched_at"):
        return False
    try:
        fetched = datetime.fromisoformat(str(record["fetched_at"]))
        current = now or utc_now()
        if fetched.tzinfo is None:
            fetched = fetched.replace(tzinfo=timezone.utc)
        age_seconds = (current - fetched).total_seconds()
        return 0 <= age_seconds <= SQUAD_CACHE_MAX_AGE_DAYS * 24 * 60 * 60
    except (TypeError, ValueError):
        return False


def discover_team_squads(
    client: ApiClient,
    directory: list[dict[str, Any]],
    refresh: bool = False,
) -> tuple[dict[str, dict[str, Any]], bool]:
    """Load current team squads, caching each team for seven days.

    The API endpoint is season-independent; it returns a current registered squad.
    """
    cache = load_squad_cache()
    teams = cache.setdefault("teams", {})
    team_names: dict[str, str] = {}
    for item in directory:
        try:
            team_id = str(int(item.get("team_id")))
        except (TypeError, ValueError):
            continue
        team_names.setdefault(team_id, str(item.get("team_name") or ""))

    results: dict[str, dict[str, Any]] = {}
    budget_paused = False
    for team_id in sorted(team_names, key=lambda value: int(value)):
        record = teams.get(team_id)
        if not refresh and _fresh_squad_record(record):
            results[team_id] = record
            continue

        try:
            payload = client.get("players/squads", {"team": int(team_id)})
        except ApiBudgetExceeded as exc:
            logging.warning("Team squad lookup paused at API budget for team %s (%s): %s", team_names[team_id], team_id, exc)
            budget_paused = True
            break
        except (requests.RequestException, RuntimeError, ValueError) as exc:
            logging.warning("Team squad lookup temporarily failed for team %s (%s): %s", team_names[team_id], team_id, exc)
            budget_paused = True
            continue

        squad_players = _parse_squad_players(payload, int(team_id))
        record = {
            "team_id": int(team_id),
            "team_name": team_names[team_id],
            "players": squad_players,
            "fetched_at": utc_now().isoformat(),
            "status": "found" if squad_players else "no_results",
            "endpoint": "players/squads",
        }
        teams[team_id] = record
        results[team_id] = record
        save_json(SQUAD_CACHE_PATH, cache)
        logging.info(
            "Current squad cached for %s (team %s): %s players.",
            team_names[team_id], team_id, len(squad_players)
        )

    return results, budget_paused


def _squad_record_for_item(
    item: dict[str, Any],
    squads_by_team: dict[str, dict[str, Any]] | None,
) -> dict[str, Any] | None:
    try:
        team_id = str(int(item.get("team_id")))
    except (TypeError, ValueError):
        return None
    record = (squads_by_team or {}).get(team_id)
    if isinstance(record, dict) and record.get("status") == "found" and isinstance(record.get("players"), list):
        return record
    return None


def _matching_squad_players(
    item: dict[str, Any],
    squads_by_team: dict[str, dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    record = _squad_record_for_item(item, squads_by_team)
    if not record:
        return []
    wanted_name = str(item.get("player_name") or "").strip()
    return [
        player for player in record["players"]
        if isinstance(player, dict) and player_name_matches(wanted_name, player.get("name"))
    ]



def _directory_item_key(item: dict[str, Any]) -> tuple[str, str]:
    return (
        normalise(item.get("player_name")),
        team_key(item.get("team_name")),
    )


def _directory_items_needing_squad_check(
    directory: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Return entries not already resolved by exactly one cached profile candidate."""
    queries = load_profile_cache().get("queries", {})
    if not isinstance(queries, dict):
        queries = {}
    review: list[dict[str, Any]] = []
    for item in directory:
        term = _profile_search_term(item.get("player_name"))
        query = queries.get(term) if term else None
        profiles = query.get("players") if isinstance(query, dict) else None
        candidates = [
            player for player in (profiles if isinstance(profiles, list) else [])
            if isinstance(player, dict)
            and player_name_matches(item.get("player_name"), player.get("name"))
        ]
        exact = [
            player for player in candidates
            if normalise(item.get("player_name")) == normalise(player.get("name"))
        ]
        already_unique = len(exact) == 1 or len(candidates) == 1
        if not already_unique:
            review.append(item)
    return review


def _has_unique_squad_match(
    item: dict[str, Any],
    squads_by_team: dict[str, dict[str, Any]] | None,
) -> bool:
    return len(_matching_squad_players(item, squads_by_team)) == 1



def _directory_team_ids(directory: list[dict[str, Any]]) -> set[str]:
    team_ids: set[str] = set()
    for item in directory:
        try:
            team_ids.add(str(int(item.get("team_id"))))
        except (TypeError, ValueError):
            continue
    return team_ids




def match_directory_to_profiles(
    directory: list[dict[str, Any]],
    profiles_by_term: dict[str, list[dict[str, Any]]],
    squads_by_team: dict[str, dict[str, Any]] | None = None,
    squad_review_keys: set[tuple[str, str]] | None = None,
) -> tuple[dict[str, dict[str, Any]], list[dict[str, str]]]:
    """Match profiles using name identity, with current team squads as disambiguation.

    A unique current-squad match is strong club evidence. When squad data is
    unavailable, the prior strict unique-profile rule remains as a fallback.
    Ambiguous candidates are never selected by order or surname alone.
    """
    matched: dict[str, dict[str, Any]] = {}
    unmatched: list[dict[str, str]] = []
    for item in directory:
        wanted_name = str(item.get("player_name") or "").strip()
        wanted_team = str(item.get("team_name") or "").strip()
        term = _profile_search_term(wanted_name)
        candidates = [
            p for p in profiles_by_term.get(term, [])
            if isinstance(p, dict) and player_name_matches(wanted_name, p.get("name"))
        ] if term else []

        use_squad_evidence = squad_review_keys is None or _directory_item_key(item) in squad_review_keys
        squad_record = _squad_record_for_item(item, squads_by_team) if use_squad_evidence else None
        squad_candidates = _matching_squad_players(item, squads_by_team) if use_squad_evidence else []
        selected: dict[str, Any] | None = None
        identity_match: str | None = None

        # A unique name inside the expected club's registered squad resolves
        # global namesakes without guessing between profile search results.
        if len(squad_candidates) == 1:
            selected = squad_candidates[0]
            identity_match = "team_squad_unique_name"
        elif squad_record is not None:
            # If there are multiple same-name squad members, use profile candidates
            # only when their intersection with this club's squad is exactly one.
            squad_ids = {str(player.get("id")) for player in squad_candidates}
            narrowed = [p for p in candidates if str(p.get("id")) in squad_ids]
            if len(narrowed) == 1:
                selected = narrowed[0]
                identity_match = "team_squad_disambiguated"
            # A valid current squad with no matching name is not overridden by a
            # global profile result from another club.
        else:
            exact = [p for p in candidates if normalise(wanted_name) == normalise(p.get("name"))]
            selected = exact[0] if len(exact) == 1 else (candidates[0] if len(candidates) == 1 else None)
            if selected is not None:
                identity_match = "exact" if normalise(wanted_name) == normalise(selected.get("name")) else "unique_initial_and_surname"

        if selected is None:
            if squad_record is not None and not squad_candidates:
                reason = "no matching player in current team squad; not assigned"
            elif squad_record is not None:
                reason = "ambiguous player name; not assigned"
            elif not term:
                reason = "surname shorter than API search minimum"
            elif not profiles_by_term.get(term):
                query_record = load_profile_cache().get("queries", {}).get(term, {})
                query_status = query_record.get("status") if isinstance(query_record, dict) else None
                reason = "profile lookup pending API quota" if query_status is None else "player not found in API-Football profile search"
            elif not candidates:
                reason = "player not found in API-Football profile search"
            else:
                reason = "ambiguous player name; not assigned"
            unmatched.append({"player_name": wanted_name, "team_name": wanted_team, "reason": reason})
            continue

        try:
            player_id = int(selected["id"])
        except (TypeError, ValueError, KeyError):
            unmatched.append({"player_name": wanted_name, "team_name": wanted_team, "reason": "invalid API-Football player ID"})
            continue
        key = str(player_id)
        record = matched.setdefault(key, {
            "player_id": player_id,
            "player_name": str(selected["name"]),
            "team_name": wanted_team,
            "image_url": str(selected["photo"]),
            "directory_matches": [],
            "identity_match": identity_match or "team_squad_unique_name",
        })
        alias = {
            "player_name": wanted_name,
            "team_name": wanted_team,
            "team_id": item.get("team_id"),
            "league_shortcut": item.get("league_shortcut"),
            "season_start_year": item.get("season_start_year"),
        }
        if alias not in record["directory_matches"]:
            record["directory_matches"].append(alias)
    return matched, unmatched

def _valid_png(data: bytes) -> bool:
    if len(data) < 2_000 or len(data) > 12_000_000 or not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return False
    if len(data) < 24:
        return False
    try:
        width, height = struct.unpack(">II", data[16:24])
    except struct.error:
        return False
    return 100 <= width <= 6_000 and 100 <= height <= 6_000


def download_image(url: str, player_id: int, destination: Path) -> bool:
    try:
        response = requests.get(url, headers={"User-Agent": "BundesligaMatchIntelligence/1.0"}, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        data = response.content
        if not _valid_png(data):
            return False
        temporary = destination.with_suffix(destination.suffix + ".tmp")
        temporary.write_bytes(data)
        os.replace(temporary, destination)
        return True
    except (requests.RequestException, OSError, ValueError):
        return False


def download_daily_batch(
    matched: dict[str, dict[str, Any]], limit: int = MAX_IMAGES_PER_UTC_DAY
) -> tuple[int, int, int]:
    """Save up to ``limit`` successful images, resuming without retrying failures the same day."""
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    manifest = load_json(MANIFEST_PATH, {"provider": "API-Football", "players": {}})
    players = manifest.setdefault("players", {})
    progress = load_json(DAILY_PROGRESS_PATH, {"utc_date": utc_day(), "images_downloaded": 0})
    if progress.get("utc_date") != utc_day():
        progress = {"utc_date": utc_day(), "images_downloaded": 0}
    limit = min(MAX_IMAGES_PER_UTC_DAY, max(0, int(limit)))
    remaining = max(0, limit - int(progress.get("images_downloaded", 0)))

    queue: list[dict[str, Any]] = []
    for player_id, item in matched.items():
        existing = players.get(player_id, {})
        destination = IMAGE_DIR / f"{player_id}.png"
        if existing.get("status") == "downloaded" and destination.is_file():
            existing["directory_matches"] = item.get("directory_matches", [])
            players[player_id] = existing
            continue
        if existing.get("last_attempt_utc_date") == utc_day():
            continue
        queue.append(item)
    queue.sort(key=lambda row: (normalise(row.get("player_name")), int(row.get("player_id", 0))))

    downloaded = failed = attempted = 0
    for item in queue:
        if downloaded >= remaining:
            break
        player_id = int(item["player_id"])
        destination = IMAGE_DIR / f"{player_id}.png"
        success = download_image(str(item["image_url"]), player_id, destination)
        previous = players.get(str(player_id), {})
        record = {
            "player_id": player_id,
            "player_name": str(item["player_name"]),
            "team_name": str(item["team_name"]),
            "image_url": str(item["image_url"]),
            "provider": "API-Football",
            "source_url": "https://www.api-football.com/documentation-v3",
            "terms_url": "https://www.api-football.com/terms",
            "directory_matches": item.get("directory_matches", []),
            "identity_match": item.get("identity_match"),
            "last_attempt_utc_date": utc_day(),
            "attempt_count": int(previous.get("attempt_count", 0)) + 1,
        }
        attempted += 1
        if success:
            record.update({
                "file": f"images/players/{player_id}.png",
                "status": "downloaded",
                "downloaded_at": utc_now().isoformat(),
            })
            downloaded += 1
            progress["images_downloaded"] = int(progress.get("images_downloaded", 0)) + 1
        else:
            record.update({"status": "pending_retry", "last_error": "image unavailable or invalid"})
            failed += 1
            logging.warning("Image unavailable/invalid for %s (API-Football player ID %s); retry eligible next UTC day.", item["player_name"], player_id)
        players[str(player_id)] = record
        save_json(MANIFEST_PATH, manifest)
        save_json(DAILY_PROGRESS_PATH, progress)

    save_json(MANIFEST_PATH, manifest)
    save_json(DAILY_PROGRESS_PATH, progress)
    pending = max(0, len(queue) - attempted)
    return downloaded, failed, pending


def run(args: argparse.Namespace) -> int:
    configure_logging()
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    key = os.getenv("API_FOOTBALL_KEY", "").strip()
    if not key:
        logging.error("API_FOOTBALL_KEY is missing. Add your key to the project .env file; no API calls were made.")
        return 2

    league_shortcut = str(args.league or os.getenv("API_FOOTBALL_LEAGUE_SHORTCUT", "bl1")).strip().lower()
    # This season selects records from our own PostgreSQL directory only. It is
    # never sent to API-Football: player profiles are searched season-independently.
    season = int(args.season or env_int("API_FOOTBALL_SEASON", 2026))
    daily_limit = min(MAX_IMAGES_PER_UTC_DAY, int(args.limit))
    api_budget = min(100, max(1, int(args.max_api_requests)))

    progress = load_json(DAILY_PROGRESS_PATH, {"utc_date": utc_day(), "images_downloaded": 0})
    if progress.get("utc_date") != utc_day():
        progress = {"utc_date": utc_day(), "images_downloaded": 0}
    progress.setdefault("images_downloaded", 0)
    progress["source_directory_season"] = season
    save_json(DAILY_PROGRESS_PATH, progress)

    logging.info("Starting API-Football profile-image batch: league=%s source_directory_season=%s image limit=%s API request budget=%s UTC day=%s", league_shortcut, season, daily_limit, api_budget, utc_day())
    directory = player_directory(league_shortcut, season)
    progress["directory_entries"] = len(directory)
    save_json(DAILY_PROGRESS_PATH, progress)
    if not directory:
        logging.error("No players found in the project directory for %s season %s.", league_shortcut, season)
        return 3
    logging.info("Project player directory contains %s distinct player/team entries.", len(directory))

    client = ApiClient(key, api_budget)
    squad_review_directory = _directory_items_needing_squad_check(directory)
    squads_by_team, squad_budget_paused = discover_team_squads(
        client, squad_review_directory, refresh=bool(args.refresh_squads)
    )
    uniquely_squad_resolved = sum(
        1 for item in squad_review_directory if _has_unique_squad_match(item, squads_by_team)
    )
    profile_search_directory = [
        item for item in directory if not _has_unique_squad_match(item, squads_by_team)
    ]
    profiles_by_term, profile_budget_paused = discover_profiles(
        client, profile_search_directory, refresh=bool(args.refresh_roster)
    )
    squad_review_keys = {_directory_item_key(item) for item in squad_review_directory}
    matched, unmatched = match_directory_to_profiles(
        directory, profiles_by_term, squads_by_team, squad_review_keys
    )
    budget_paused = squad_budget_paused or profile_budget_paused

    all_terms = {
        term for item in directory
        if (term := _profile_search_term(item.get("player_name")))
    }
    cached_queries = load_profile_cache().get("queries", {})
    completed_searches = sum(
        1 for term in all_terms
        if isinstance(cached_queries.get(term), dict)
        and cached_queries[term].get("status") == "found"
    )
    logging.info(
        "Current team squad records available: %s/%s; uniquely resolved from team squads: %s.",
        len(squads_by_team),
        len(_directory_team_ids(squad_review_directory)),
        uniquely_squad_resolved,
    )
    logging.info(
        "API-Football profile searches with results: %s/%s; matched project players: %s; unmatched/pending entries: %s",
        completed_searches, len(all_terms), len(matched), len(unmatched)
    )
    logging.info("API-Football profile searches with results: %s/%s; matched project players: %s; unmatched/pending entries: %s", completed_searches, len(profiles_by_term), len(matched), len(unmatched))
    if budget_paused:
        logging.info("Profile search is partially complete; cached matches will still be downloaded and remaining surnames resume on the next UTC day.")
    if unmatched:
        unmatched_path = IMAGE_DIR / "unmatched_players.csv"
        with unmatched_path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=["player_name", "team_name", "reason"])
            writer.writeheader()
            writer.writerows(unmatched)
        logging.info("Unmatched/pending report saved: %s", unmatched_path)

    manifest = load_json(MANIFEST_PATH, {"provider": "API-Football", "players": {}})
    manifest.update({
        "provider": "API-Football",
        "profile_endpoint": "players/profiles",
        "squad_endpoint": "players/squads",
        "team_squad_cache_max_age_days": SQUAD_CACHE_MAX_AGE_DAYS,
        "league_shortcut": league_shortcut,
        "source_directory_season": season,
        "last_directory_sync_at": utc_now().isoformat(),
        "directory_entries": len(directory),
        "matched_external_players": len(matched),
    })
    save_json(MANIFEST_PATH, manifest)

    if args.dry_run:
        downloaded_count = sum(1 for row in manifest.get("players", {}).values() if row.get("status") == "downloaded")
        logging.info("DRY RUN: %s API-Football profile matches; %s already downloaded; no images downloaded.", len(matched), downloaded_count)
        return 0

    downloaded, failed, pending = download_daily_batch(matched, daily_limit)
    total = len(matched)
    complete = sum(1 for row in load_json(MANIFEST_PATH, {"players": {}}).get("players", {}).values() if row.get("status") == "downloaded")
    progress = load_json(DAILY_PROGRESS_PATH, {"utc_date": utc_day(), "images_downloaded": 0})
    progress.update({
        "profile_search_terms_total": len(profiles_by_term),
        "profile_search_terms_with_results": completed_searches,
        "matched_players": total,
        "unmatched_or_pending_entries": len(unmatched),
        "images_downloaded_total_for_directory": complete,
        "profile_search_paused_for_quota": budget_paused,
        "team_squad_cache_teams": len(squads_by_team),
        "team_squad_matched_directory_entries": uniquely_squad_resolved,
    })
    save_json(DAILY_PROGRESS_PATH, progress)
    logging.info("Today's image downloads: %s / %s; remaining today: %s", progress.get("images_downloaded", 0), MAX_IMAGES_PER_UTC_DAY, max(0, MAX_IMAGES_PER_UTC_DAY - int(progress.get("images_downloaded", 0))))
    logging.info("This run: downloaded=%s failed=%s; saved portraits=%s/%s matched players; pending image downloads=%s.", downloaded, failed, complete, total, pending)
    if complete >= total and not budget_paused and not unmatched:
        logging.info("All matched portraits in the project's player directory have been saved.")
    return 0

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Download up to 100 API-Football player portraits per UTC day using season-independent player profiles.")
    parser.add_argument("--league", default=None, help="OpenLigaDB league shortcut (default: bl1).")
    parser.add_argument("--season", type=int, default=None, help="Season start year used only to read the local PostgreSQL directory (default: API_FOOTBALL_SEASON / 2026).")
    parser.add_argument("--limit", type=int, default=100, help="Maximum images to save today (hard capped at 100).")
    parser.add_argument("--max-api-requests", type=int, default=DEFAULT_API_CALL_BUDGET, help="Daily REST request safety cap (hard capped at 100; default 80).")
    parser.add_argument("--refresh-roster", action="store_true", help="Refresh cached API-Football player-profile surname searches; consumes REST quota.")
    parser.add_argument("--refresh-squads", action="store_true", help="Refresh cached current API-Football team squads; consumes one REST request per affected team.")
    parser.add_argument("--dry-run", action="store_true", help="Match project directory to cached/API player profiles without downloading images.")
    return parser.parse_args()


if __name__ == "__main__":
    raise SystemExit(run(parse_args()))
