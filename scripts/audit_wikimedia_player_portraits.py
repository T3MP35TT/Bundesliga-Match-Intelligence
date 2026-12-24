"""Search Wikimedia Commons for candidate portraits of missing current Bundesliga players.

This is a review-only tool. It does not download images or modify the dashboard
manifest. Every candidate must be manually identity-checked before reuse.
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import os
import re
import sys
import time
import unicodedata
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests

ROOT = Path(__file__).resolve().parents[1]
IMAGE_DIR = ROOT / "images" / "players"
INPUT_CSV = IMAGE_DIR / "missing_current_portraits_audit.csv"
OUTPUT_CSV = IMAGE_DIR / "wikimedia_current_portrait_candidates.csv"
CACHE_PATH = IMAGE_DIR / "wikimedia_search_cache.json"
API_URL = "https://commons.wikimedia.org/w/api.php"


def clean_text(value: object) -> str:
    text = html.unescape(str(value or ""))
    text = re.sub(r"<br\s*/?>", " ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return " ".join(text.split())


def normalise(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.casefold()).split())


def surname_query(name: str) -> str:
    tokens = re.findall(r"[^\W_]+(?:[-'][^\W_]+)*", name, flags=re.UNICODE)
    tokens = [token for token in tokens if len(token) > 1 and not re.fullmatch(r"[A-Z]", token)]
    return tokens[-1] if tokens else name.strip()


def candidate_queries(player_name: str, club: str) -> list[str]:
    name = player_name.strip()
    surname = surname_query(name)
    # First use the supplied display name; then surname + club to account for
    # squad feeds that abbreviate given names (e.g. "P. Drewes").
    raw = []
    if len(name.split()) >= 2 and not re.match(r"^[A-ZÀ-ÖØ-Þ]\.\s*", name):
        raw.append(f'filetype:bitmap "{name}" football')
    raw.append(f'filetype:bitmap "{surname}" footballer')
    if club:
        raw.append(f'filetype:bitmap "{surname}" "{club}" football')
    # Keep unique queries while preserving priority.
    return list(dict.fromkeys(raw))


def load_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, TypeError):
        return default


def load_cache(path: Path) -> dict[str, Any]:
    data = load_json(path, {})
    return data if isinstance(data, dict) else {}


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def request_search(session: requests.Session, query: str, delay: float) -> list[dict[str, Any]]:
    params = {
        "action": "query",
        "generator": "search",
        "gsrsearch": query,
        "gsrnamespace": 6,
        "gsrlimit": 6,
        "prop": "imageinfo",
        "iiprop": "url|extmetadata",
        "iiurlwidth": 640,
        "format": "json",
        "formatversion": 2,
    }
    headers = {"User-Agent": os.getenv(
        "WIKIMEDIA_USER_AGENT",
        "BundesligaMatchIntelligence/1.0 (educational player portrait audit; contact project maintainer)",
    )}
    for attempt in range(4):
        try:
            response = session.get(API_URL, params=params, headers=headers, timeout=25)
            if response.status_code in (429, 503):
                time.sleep(min(30, 2 ** (attempt + 1)))
                continue
            response.raise_for_status()
            payload = response.json()
            pages = (payload.get("query") or {}).get("pages") or []
            time.sleep(max(0.0, delay))
            return pages if isinstance(pages, list) else []
        except (requests.RequestException, ValueError) as exc:
            if attempt == 3:
                print(f"  Request failed for query {query!r}: {exc}", file=sys.stderr)
                return []
            time.sleep(min(15, 2 ** attempt))
    return []


def ext_value(metadata: dict[str, Any], key: str) -> str:
    item = metadata.get(key)
    if isinstance(item, dict):
        return clean_text(item.get("value"))
    return clean_text(item)


def score_candidate(player_name: str, club: str, title: str, description: str, artist: str) -> int:
    target = normalise(player_name)
    surname = normalise(surname_query(player_name))
    club_key = normalise(club)
    content = normalise(f"{title} {description} {artist}")
    score = 0
    if target and target in content:
        score += 8
    if surname and surname in content:
        score += 5
    club_tokens = [t for t in club_key.split() if len(t) > 2 and t not in {"fc", "sc", "vfl", "vfb", "borussia"}]
    score += min(4, sum(1 for token in club_tokens if token in content))
    photo_terms = {"portrait", "player", "football", "soccer", "match", "bundesliga"}
    score += min(2, sum(1 for token in photo_terms if token in content))
    return score


def read_missing_players(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(
            f"Missing input report: {path}\nCreate it first using the missing_current_portraits_audit.csv audit."
        )
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"player_id", "player_name", "current_clubs"}
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"Input CSV is missing required columns: {', '.join(sorted(missing))}")
        rows = []
        for row in reader:
            player_id = str(row.get("player_id", "")).strip()
            player_name = str(row.get("player_name", "")).strip()
            if player_id and player_name:
                rows.append({
                    "player_id": player_id,
                    "player_name": player_name,
                    "current_clubs": str(row.get("current_clubs", "")).strip(),
                })
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="Find candidate player portraits on Wikimedia Commons.")
    parser.add_argument("--input", type=Path, default=INPUT_CSV)
    parser.add_argument("--output", type=Path, default=OUTPUT_CSV)
    parser.add_argument("--limit", type=int, default=0, help="Only inspect the first N missing players (0 = all).")
    parser.add_argument("--delay", type=float, default=1.0, help="Seconds between Commons API requests.")
    parser.add_argument("--max-candidates", type=int, default=5, help="Maximum candidate files per player.")
    args = parser.parse_args()

    players = read_missing_players(args.input)
    if args.limit > 0:
        players = players[:args.limit]
    cache = load_cache(CACHE_PATH)
    session = requests.Session()
    rows: list[dict[str, str]] = []
    searched = 0
    cache_hits = 0
    no_results = 0

    print(f"Wikimedia Commons audit: {len(players)} missing current players")
    print("Search only; no photos will be downloaded or manifest entries changed.")

    for index, player in enumerate(players, start=1):
        pid = player["player_id"]
        name = player["player_name"]
        club = player["current_clubs"]
        key = f"{pid}|{normalise(name)}|{normalise(club)}"
        candidate_pages: list[dict[str, Any]] = []
        cached = cache.get(key)
        if isinstance(cached, dict) and cached.get("queries"):
            candidate_pages = cached.get("candidates", [])
            cache_hits += 1
        else:
            for query in candidate_queries(name, club):
                searched += 1
                pages = request_search(session, query, args.delay)
                if pages:
                    candidate_pages = pages
                    break
            cache[key] = {"player_id": pid, "player_name": name, "club": club,
                          "candidates": candidate_pages, "queries": candidate_queries(name, club)}
            save_json(CACHE_PATH, cache)

        if not candidate_pages:
            no_results += 1
            rows.append({
                "player_id": pid, "player_name": name, "current_clubs": club,
                "candidate_rank": "", "commons_file": "", "commons_page_url": "",
                "thumbnail_url": "", "author": "", "credit": "", "license": "",
                "license_url": "", "description": "", "match_score": "0",
                "review_status": "NO_COMMONS_RESULTS",
            })
            continue

        seen_titles = set()
        candidates = []
        for page in candidate_pages:
            if not isinstance(page, dict):
                continue
            title = str(page.get("title") or "")
            if not title or title in seen_titles:
                continue
            seen_titles.add(title)
            infos = page.get("imageinfo") or []
            info = infos[0] if infos and isinstance(infos[0], dict) else {}
            metadata = info.get("extmetadata") or {}
            if not isinstance(metadata, dict):
                metadata = {}
            desc = ext_value(metadata, "ImageDescription") or clean_text(page.get("snippet", ""))
            author = ext_value(metadata, "Artist")
            credit = ext_value(metadata, "Credit")
            license_name = ext_value(metadata, "LicenseShortName")
            license_url = ext_value(metadata, "LicenseUrl")
            image_url = str(info.get("thumburl") or info.get("url") or "")
            page_url = str(info.get("descriptionurl") or "https://commons.wikimedia.org/wiki/" + quote(title.replace(" ", "_"), safe=":()_,.-"))
            if not image_url:
                continue
            score = score_candidate(name, club, title, desc, author)
            candidates.append({
                "player_id": pid, "player_name": name, "current_clubs": club,
                "commons_file": title, "commons_page_url": page_url,
                "thumbnail_url": image_url, "author": author, "credit": credit,
                "license": license_name, "license_url": license_url,
                "description": desc, "match_score": score,
                "review_status": "REVIEW_IDENTITY_AND_LICENSE",
            })

        candidates.sort(key=lambda row: (int(row["match_score"]), bool(row["license"])), reverse=True)
        for rank, row in enumerate(candidates[:max(1, args.max_candidates)], start=1):
            row["candidate_rank"] = str(rank)
            if not row["license"] or not row["license_url"]:
                row["review_status"] = "REVIEW_IDENTITY_AND_LICENSE_METADATA_INCOMPLETE"
            rows.append({k: str(v) for k, v in row.items()})
        if not candidates:
            no_results += 1
            rows.append({
                "player_id": pid, "player_name": name, "current_clubs": club,
                "candidate_rank": "", "commons_file": "", "commons_page_url": "",
                "thumbnail_url": "", "author": "", "credit": "", "license": "",
                "license_url": "", "description": "", "match_score": "0",
                "review_status": "NO_IMAGE_FILE_METADATA",
            })
        if index % 25 == 0 or index == len(players):
            print(f"Processed {index}/{len(players)} players; API searches={searched}; cache hits={cache_hits}; no results={no_results}")

    columns = ["player_id", "player_name", "current_clubs", "candidate_rank", "commons_file",
               "commons_page_url", "thumbnail_url", "author", "credit", "license", "license_url",
               "description", "match_score", "review_status"]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)

    players_with_candidates = len({row["player_id"] for row in rows if row.get("commons_page_url")})
    print("\nAudit complete")
    print(f"Players inspected: {len(players)}")
    print(f"Players with one or more Commons candidates: {players_with_candidates}")
    print(f"Players with no candidates: {no_results}")
    print(f"Candidate rows: {sum(bool(row.get('commons_page_url')) for row in rows)}")
    print(f"Output: {args.output}")
    print(f"Search cache: {CACHE_PATH}")
    print("No images were downloaded and no dashboard manifest was changed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
