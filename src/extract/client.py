"""Polite, cache-first OpenLigaDB client with persistent request logging."""
from __future__ import annotations

import hashlib
import json
import random
import time
from datetime import datetime, timezone, date
from email.utils import parsedate_to_datetime
from pathlib import Path
from threading import Lock
from typing import Any

import requests

from src.config import (
    API_BASE_URL, API_LIVE_INTERVAL_SECONDS,
    API_MAX_RETRIES, API_MIN_INTERVAL_SECONDS, API_TIMEOUT_SECONDS,
    API_USER_AGENT, PROCESSED_DIR, RAW_DIR,
)


class OpenLigaDBClient:
    def __init__(self, base_url: str = API_BASE_URL, cache_dir: Path = RAW_DIR / "_api_cache") -> None:
        self.base_url = base_url.rstrip("/")
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.log_path = PROCESSED_DIR / "api_requests.jsonl"
        self.state_path = PROCESSED_DIR / "api_request_state.json"
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": API_USER_AGENT, "Accept": "application/json"})
        self._lock = Lock()
        # Serialize cache misses/network calls on this client instance. The state
        # lock alone is insufficient: it is released before the HTTP request and
        # would allow two threads to start before either records completion.
        self._request_lock = Lock()

    @staticmethod
    def _utc_now() -> datetime:
        return datetime.now(timezone.utc)

    def _cache_path(self, path: str) -> Path:
        digest = hashlib.sha256(path.encode("utf-8")).hexdigest()
        return self.cache_dir / f"{digest}.json"

    def _log(self, record: dict[str, Any]) -> None:
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    def _read_state(self) -> dict[str, Any]:
        if self.state_path.exists():
            try:
                return json.loads(self.state_path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                return {}
        return {}

    def _write_state(self, state: dict[str, Any]) -> None:
        self.state_path.write_text(json.dumps(state, indent=2), encoding="utf-8")

    def _wait_for_slot(self, live_league: str | None = None) -> None:
        """Wait from the completion of the previous response, not its start time."""
        with self._lock:
            state = self._read_state()
            now = time.time()
            last_finished = float(state.get("last_request_finished_epoch", 0))
            wait = max(0.0, API_MIN_INTERVAL_SECONDS - (now - last_finished))
            if live_league:
                per_league = state.get("last_live_request_finished_epoch", {})
                last_league_finished = float(per_league.get(live_league, 0))
                wait = max(wait, API_LIVE_INTERVAL_SECONDS - (now - last_league_finished))
            if wait > 0:
                time.sleep(wait)
            # Small jitter adds separation; it never shortens the required interval.
            time.sleep(random.uniform(0.0, 0.20))

    def _mark_request_finished(self, live_league: str | None = None) -> None:
        """Persist the end of a real network attempt for the next request's spacing check."""
        with self._lock:
            state = self._read_state()
            finished = time.time()
            state["last_request_finished_epoch"] = finished
            if live_league:
                state.setdefault("last_live_request_finished_epoch", {})[live_league] = finished
            self._write_state(state)

    def get_json(self, path: str, *, use_cache: bool = True, live_league: str | None = None) -> Any:
        """GET JSON with per-client serialized request pacing.

        Serializing the entire cache-miss/network path ensures a concurrent caller
        cannot pass the spacing check before the first caller records response
        completion. Cache hits are also serialized to avoid Session/cache races.
        """
        with self._request_lock:
            return self._get_json_serial(path, use_cache=use_cache, live_league=live_league)

    def _get_json_serial(self, path: str, *, use_cache: bool = True, live_league: str | None = None) -> Any:
        """Implementation for :meth:`get_json`; caller holds `_request_lock`."""
        clean_path = path.lstrip("/")
        cache_path = self._cache_path(clean_path)
        if use_cache and cache_path.exists():
            try:
                payload = json.loads(cache_path.read_text(encoding="utf-8"))
                self._log({"requested_at": self._utc_now().isoformat(), "path": clean_path, "status": "CACHE", "cache_hit": True})
                return payload
            except (json.JSONDecodeError, OSError):
                pass

        url = f"{self.base_url}/{clean_path}"
        last_error: Exception | None = None
        for attempt in range(API_MAX_RETRIES + 1):
            self._wait_for_slot(live_league=live_league)
            requested_at = self._utc_now().isoformat()
            try:
                response = self.session.get(url, timeout=API_TIMEOUT_SECONDS)
                if response.status_code == 429 or response.status_code >= 500:
                    self._mark_request_finished(live_league)
                    retry_after = response.headers.get("Retry-After")
                    if retry_after:
                        try:
                            delay = max(0.0, float(retry_after))
                        except ValueError:
                            try:
                                delay = max(0.0, (parsedate_to_datetime(retry_after) - self._utc_now()).total_seconds())
                            except (TypeError, ValueError):
                                delay = (2 ** attempt) + random.uniform(0.2, 1.0)
                    else:
                        delay = (2 ** attempt) + random.uniform(0.2, 1.0)
                    self._log({"requested_at": requested_at, "path": clean_path, "status": response.status_code, "cache_hit": False, "retry_delay_seconds": delay})
                    if attempt >= API_MAX_RETRIES:
                        raise RuntimeError(f"OpenLigaDB returned HTTP {response.status_code} after retries: {url}")
                    time.sleep(delay)
                    continue
                if 400 <= response.status_code < 500 and response.status_code != 429:
                    self._mark_request_finished(live_league)
                    response.raise_for_status()
                response.raise_for_status()
                payload = response.json()
                cache_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
                self._log({"requested_at": requested_at, "path": clean_path, "status": response.status_code, "cache_hit": False})
                self._mark_request_finished(live_league)
                return payload
            except (requests.RequestException, ValueError) as exc:
                # A connection error or invalid JSON still consumes an attempt and needs spacing.
                self._mark_request_finished(live_league)
                last_error = exc
                status = getattr(getattr(exc, "response", None), "status_code", None)
                self._log({"requested_at": requested_at, "path": clean_path, "status": status or "ERROR", "cache_hit": False, "error": str(exc)})
                if status is not None and 400 <= status < 500 and status != 429:
                    break
                if attempt >= API_MAX_RETRIES:
                    break
                # 429/5xx and transient network errors get exponential backoff + jitter.
                time.sleep((2 ** attempt) + random.uniform(0.2, 1.0))
        raise RuntimeError(f"OpenLigaDB request failed after retries: {url}: {last_error}") from last_error

    def fetch_matchday(
        self, league: str, season: int, matchday: int, *, refresh: bool = True,
        live: bool = False,
    ) -> Any:
        path = f"getmatchdata/{league}/{season}/{matchday}"
        return self.get_json(path, use_cache=not refresh, live_league=league if live else None)

    def fetch_season(self, league: str, season: int, *, refresh: bool = False) -> Any:
        return self.get_json(f"getmatchdata/{league}/{season}", use_cache=not refresh)

    def fetch_official_table(self, league: str, season: int, *, refresh: bool = False) -> Any:
        return self.get_json(f"getbltable/{league}/{season}", use_cache=not refresh)

    def fetch_available_teams(self, league: str, season: int, *, refresh: bool = False) -> Any:
        return self.get_json(f"getavailableteams/{league}/{season}", use_cache=not refresh)

    def fetch_goal_getters(self, league: str, season: int, *, refresh: bool = False) -> Any:
        return self.get_json(f"getgoalgetters/{league}/{season}", use_cache=not refresh)

    def fetch_last_change(
        self, league: str, season: int, matchday: int, *, refresh: bool = True,
        live: bool = False,
    ) -> Any:
        return self.get_json(
            f"getlastchangedate/{league}/{season}/{matchday}",
            use_cache=not refresh, live_league=league if live else None,
        )

    def fetch_available_leagues(self, season: int | None = None, *, refresh: bool = False) -> Any:
        path = "getavailableleagues" if season is None else f"getavailableleagues/{int(season)}"
        return self.get_json(path, use_cache=not refresh)

    def fetch_available_groups(self, league: str, season: int, *, refresh: bool = False) -> Any:
        return self.get_json(f"getavailablegroups/{league}/{int(season)}", use_cache=not refresh)

    def fetch_result_types(self, *, refresh: bool = False) -> Any:
        return self.get_json("getresulttypes", use_cache=not refresh)

    def fetch_result_infos(self, league_id: int, *, refresh: bool = False) -> Any:
        return self.get_json(f"getresultinfos/{int(league_id)}", use_cache=not refresh)
