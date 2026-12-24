"""Resolve abbreviated current-squad names to full API-Football profile names.

Reads the existing missing-current-portraits audit and squad/profile caches. Uses
players/profiles?player=<ID> only when an exact ID is not already available in the
profile-search cache. Respects the collector's shared daily API request budget and
writes progress after every player. No images or dashboard manifest are modified.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Loads the project-local .env without opening a database connection.
from src.config import ROOT as PROJECT_ROOT  # noqa: E402

IMAGE_DIR = PROJECT_ROOT / "images" / "players"
INPUT_CSV = IMAGE_DIR / "missing_current_portraits_audit.csv"
PROFILE_CACHE = IMAGE_DIR / "profile_search_cache.json"
IDENTITY_CACHE = IMAGE_DIR / "player_identity_cache.json"
API_USAGE = IMAGE_DIR / "api_request_usage.json"
API_ROOT = "https://v3.football.api-sports.io"
DEFAULT_DAILY_BUDGET = min(100, max(1, int(os.getenv("API_FOOTBALL_DAILY_API_BUDGET", "80"))))
MIN_INTERVAL = max(6.2, float(os.getenv("API_FOOTBALL_MIN_REQUEST_INTERVAL_SECONDS", "6.2")))
TIMEOUT = (5, 15)


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, TypeError):
        return default


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def utc_date() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def normalized_player_name(player: dict[str, Any]) -> str:
    first = str(player.get("firstname") or "").strip()
    last = str(player.get("lastname") or "").strip()
    combined = " ".join(part for part in (first, last) if part).strip()
    api_name = str(player.get("name") or "").strip()
    # Prefer firstname + lastname when the API supplies both fields.
    if first and last:
        return combined
    return api_name


def is_abbreviated(name: str) -> bool:
    tokens = re.findall(r"[^\W_]+", name, flags=re.UNICODE)
    return len(tokens) >= 2 and len(tokens[0]) <= 1


def profile_players_by_id(cache: dict[str, Any]) -> dict[str, dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {}
    queries = cache.get("queries", {}) if isinstance(cache, dict) else {}
    if not isinstance(queries, dict):
        return by_id
    for record in queries.values():
        candidates = record.get("players", []) if isinstance(record, dict) else []
        if not isinstance(candidates, list):
            continue
        for item in candidates:
            if not isinstance(item, dict) or item.get("id") is None:
                continue
            pid = str(item.get("id"))
            name = str(item.get("name") or "").strip()
            if pid and name and (pid not in by_id or (is_abbreviated(by_id[pid].get("name", "")) and not is_abbreviated(name))):
                by_id[pid] = item
    return by_id


def load_usage() -> dict[str, Any]:
    state = read_json(API_USAGE, {})
    if not isinstance(state, dict) or state.get("utc_date") != utc_date():
        state = {"utc_date": utc_date(), "requests_used": 0}
    try:
        state["requests_used"] = int(state.get("requests_used", 0))
    except (TypeError, ValueError):
        state["requests_used"] = 0
    return state


def fetch_profile(session: requests.Session, player_id: str, usage: dict[str, Any], api_key: str) -> dict[str, Any] | None:
    if usage["requests_used"] >= DEFAULT_DAILY_BUDGET:
        return None
    remaining = usage.get("provider_daily_remaining")
    try:
        if remaining is not None and int(remaining) <= 5:
            return None
    except (TypeError, ValueError):
        pass

    # Increment before the request so interrupted requests still count against budget.
    usage["requests_used"] += 1
    write_json(API_USAGE, usage)
    response = session.get(
        f"{API_ROOT}/players/profiles",
        params={"player": player_id},
        headers={"x-apisports-key": api_key, "Accept": "application/json"},
        timeout=TIMEOUT,
    )
    response.raise_for_status()
    header_remaining = response.headers.get("x-ratelimit-requests-remaining")
    if header_remaining is not None:
        try:
            usage["provider_daily_remaining"] = int(header_remaining)
            write_json(API_USAGE, usage)
        except ValueError:
            pass
    payload = response.json()
    if not isinstance(payload, dict) or payload.get("errors"):
        raise RuntimeError(f"API-Football profile lookup failed for player ID {player_id}: {payload.get('errors') if isinstance(payload, dict) else 'invalid response'}")
    for entry in payload.get("response") or []:
        if not isinstance(entry, dict):
            continue
        profile = entry.get("player") if isinstance(entry.get("player"), dict) else entry
        if not isinstance(profile, dict) or str(profile.get("id", "")) != player_id:
            continue
        name = normalized_player_name(profile)
        # Never treat an initial + surname as an enriched full name.
        if name and not is_abbreviated(name):
            return {
                "player_id": player_id,
                "full_name": name,
                "api_name": str(profile.get("name") or ""),
                "firstname": str(profile.get("firstname") or ""),
                "lastname": str(profile.get("lastname") or ""),
                "nationality": str(profile.get("nationality") or ""),
                "age": profile.get("age"),
                "photo": str(profile.get("photo") or ""),
                "source": "API-Football players/profiles?player=<ID>",
                "resolved_at": datetime.now(timezone.utc).isoformat(),
            }
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Resolve full names for missing current player portraits by exact API-Football player ID.")
    parser.add_argument("--limit", type=int, default=5, help="Number of missing-player rows to inspect (default: 5).")
    parser.add_argument("--offset", type=int, default=0, help="Skip this many rows; useful for doing batches.")
    parser.add_argument("--all", action="store_true", help="Process all missing-player rows, subject to the shared daily API budget.")
    parser.add_argument("--force-api", action="store_true", help="Call API-Football by player ID even when the profile-search cache already has a full name.")
    args = parser.parse_args()

    if not INPUT_CSV.is_file():
        print(f"Missing input: {INPUT_CSV}", file=sys.stderr)
        return 2
    with INPUT_CSV.open("r", encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    rows = [row for row in rows if str(row.get("player_id", "")).strip()]
    rows.sort(key=lambda row: (row.get("current_clubs", ""), row.get("player_name", ""), row.get("player_id", "")))
    selected = rows[args.offset:] if args.all else rows[args.offset:args.offset + max(1, args.limit)]

    saved_identities = read_json(IDENTITY_CACHE, {"players": {}})
    if not isinstance(saved_identities, dict):
        saved_identities = {"players": {}}
    saved_players = saved_identities.setdefault("players", {})
    if not isinstance(saved_players, dict):
        saved_players = {}

    profile_cache = read_json(PROFILE_CACHE, {"queries": {}})
    cached_by_id = profile_players_by_id(profile_cache)
    api_key = os.getenv("API_FOOTBALL_KEY", "").strip()
    session = requests.Session()
    usage = load_usage()
    last_call = 0.0
    resolved_now = 0
    api_calls = 0
    pending = 0

    print(f"Player identity enrichment: {len(selected)} rows; offset={args.offset}.", flush=True)
    print("Uses exact player IDs; no photo downloads or manifest changes.", flush=True)

    for index, row in enumerate(selected, 1):
        pid = str(row["player_id"]).strip()
        original = str(row.get("squad_name") or row.get("player_name") or "").strip()
        identity = saved_players.get(pid)
        source = "identity_cache" if isinstance(identity, dict) and identity.get("full_name") else ""

        if not source and not args.force_api:
            cached = cached_by_id.get(pid)
            cached_name = str(cached.get("name") or "").strip() if isinstance(cached, dict) else ""
            if cached_name and not is_abbreviated(cached_name):
                identity = {
                    "player_id": pid,
                    "full_name": cached_name,
                    "api_name": cached_name,
                    "photo": str(cached.get("photo") or ""),
                    "source": "existing API-Football profile-search cache",
                    "resolved_at": datetime.now(timezone.utc).isoformat(),
                }
                source = "profile_search_cache"

        if not source and api_key:
            if usage["requests_used"] >= DEFAULT_DAILY_BUDGET:
                pending += 1
                print(f"[{index}/{len(selected)}] {pid} {original}: API budget exhausted; saved for next run.", flush=True)
                continue
            wait = MIN_INTERVAL - (time.monotonic() - last_call)
            if last_call and wait > 0:
                time.sleep(wait)
            try:
                identity = fetch_profile(session, pid, usage, api_key)
                last_call = time.monotonic()
                api_calls += 1
                if identity:
                    source = "api_profile_by_id"
                else:
                    pending += 1
            except (requests.RequestException, ValueError, RuntimeError) as exc:
                last_call = time.monotonic()
                pending += 1
                print(f"[{index}/{len(selected)}] {pid} {original}: lookup failed ({exc}).", flush=True)
                continue
        elif not source:
            pending += 1

        if isinstance(identity, dict) and identity.get("full_name"):
            saved_players[pid] = identity
            full_name = str(identity["full_name"]).strip()
            row.setdefault("squad_name", original)
            row["squad_name"] = original
            row["player_name"] = full_name
            row["full_name"] = full_name
            row["identity_source"] = source or identity.get("source", "")
            row["identity_status"] = "FULL_NAME_RESOLVED"
            resolved_now += 1
            print(f"[{index}/{len(selected)}] {pid}: {original} -> {full_name} ({row['identity_source']}).", flush=True)
        else:
            row["squad_name"] = original
            row["full_name"] = ""
            row["identity_source"] = ""
            row["identity_status"] = "PENDING_PROFILE_LOOKUP"
            print(f"[{index}/{len(selected)}] {pid}: {original} remains unresolved.", flush=True)
        write_json(IDENTITY_CACHE, {"provider": "API-Football", "players": saved_players})

    # Merge the selected enriched rows back into the original audit CSV by player ID.
    enriched_by_id = {str(row.get("player_id")): row for row in selected}
    fieldnames = list(rows[0].keys()) if rows else []
    for field in ("squad_name", "full_name", "identity_source", "identity_status"):
        if field not in fieldnames:
            fieldnames.append(field)
    updated_rows = []
    for row in rows:
        updated_rows.append(enriched_by_id.get(str(row.get("player_id")), row))
    temp_csv = INPUT_CSV.with_suffix(INPUT_CSV.suffix + ".tmp")
    with temp_csv.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(updated_rows)
    os.replace(temp_csv, INPUT_CSV)

    print("\nIdentity enrichment complete.", flush=True)
    print(f"Resolved this run: {resolved_now}", flush=True)
    print(f"API profile requests this run: {api_calls}", flush=True)
    print(f"Still pending / unresolved in selected batch: {pending}", flush=True)
    print(f"Shared API usage today: {usage['requests_used']}/{DEFAULT_DAILY_BUDGET}", flush=True)
    print(f"Identity cache: {IDENTITY_CACHE}", flush=True)
    print(f"Updated audit CSV: {INPUT_CSV}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
