from __future__ import annotations

import re
import sys
from pathlib import Path


IMAGE_IMPORT = "from app_pages.api_football_player_photos import find_downloaded_player_photo\n"
IMAGE_BLOCK = '''                # Portraits come only from the local API-Football image cache.
                external_profile = find_external_player_profile(selected_name, league, int(season))
                team_row = teams.loc[teams.team_id.eq(selected_team)] if selected_team is not None and not teams.empty else pd.DataFrame()
                if not team_row.empty and pd.notna(team_row.iloc[0].team_name):
                    team_title = str(team_row.iloc[0].team_name)
                else:
                    team_title = str(selected_player.team_name) if pd.notna(selected_player.team_name) else "Club not identified"
                photo = find_downloaded_player_photo(selected_name, expected_team=team_title)
                display_name = (external_profile or {}).get("display_name") or (photo["full_name"] if photo else selected_name)
                team_icon = _safe_https(team_row.iloc[0].icon_url) if not team_row.empty else None
                portrait = photo.get("image_data_uri") if photo else None
'''

CREDIT_BLOCK = '''                if photo:
                    st.markdown(
                        f'<div class="bmi-player-photo-credit">Photo: {html.escape(photo["credit"])} · {html.escape(photo["license"])} · '
                        f'<a href="{html.escape(photo["source_url"], quote=True)}" target="_blank">source</a> · '
                        f'<a href="{html.escape(photo["license_url"], quote=True)}" target="_blank">provider terms</a></div>',
                        unsafe_allow_html=True,
                    )
                else:
                    st.caption("No local API-Football portrait is saved for this player yet. The Docker image collector downloads up to 100 player images per UTC day into the project images/players folder. It resumes automatically on the next day. No alternate image source is substituted.")
'''

COLLECTOR_SERVICE = '''
  player-image-collector:
    build:
      context: .
      dockerfile: Dockerfile
    container_name: bundesliga_match_intelligence_player_image_collector
    restart: unless-stopped
    depends_on:
      db:
        condition: service_healthy
    environment:
      POSTGRES_USER: ${POSTGRES_USER:-analyst}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?Set POSTGRES_PASSWORD in .env}
      POSTGRES_HOST: db
      POSTGRES_PORT: "5432"
      POSTGRES_DB: ${POSTGRES_DB:-capstone}
      API_FOOTBALL_KEY: ${API_FOOTBALL_KEY:-}
      API_FOOTBALL_LEAGUE_ID: ${API_FOOTBALL_LEAGUE_ID:-78}
      API_FOOTBALL_SEASON: ${API_FOOTBALL_SEASON:-2026}
      API_FOOTBALL_LEAGUE_SHORTCUT: ${API_FOOTBALL_LEAGUE_SHORTCUT:-bl1}
      API_FOOTBALL_IMAGES_PER_DAY: ${API_FOOTBALL_IMAGES_PER_DAY:-100}
      API_FOOTBALL_DAILY_API_BUDGET: ${API_FOOTBALL_DAILY_API_BUDGET:-80}
      API_FOOTBALL_MIN_REQUEST_INTERVAL_SECONDS: ${API_FOOTBALL_MIN_REQUEST_INTERVAL_SECONDS:-6.2}
      API_FOOTBALL_IMAGE_COLLECTION_ENABLED: ${API_FOOTBALL_IMAGE_COLLECTION_ENABLED:-true}
      API_FOOTBALL_IMAGE_RETRY_SECONDS: ${API_FOOTBALL_IMAGE_RETRY_SECONDS:-1800}
    volumes:
      - ./images:/app/images
      - ./reports:/app/reports
    healthcheck:
      disable: true
    command: ["python", "scripts/daily_player_image_worker.py"]
'''


def _replace_player_page(page: Path) -> None:
    source = page.read_text(encoding="utf-8")
    source = re.sub(r"^from app_pages\.player_photos import .*?\r?\n", "", source, flags=re.MULTILINE)
    source = re.sub(r"^from app_pages\.thesportsdb_player_photos import .*?\r?\n", "", source, flags=re.MULTILINE)
    source = re.sub(r"^from app_pages\.api_football_player_photos import .*?\r?\n", "", source, flags=re.MULTILINE)

    anchor = "from app_pages.external_player_profiles import find_external_player_profile\n"
    if IMAGE_IMPORT.strip() not in source:
        if anchor not in source:
            raise SystemExit("Could not locate the external player-profile import; no Player Statistics changes applied.")
        source = source.replace(anchor, IMAGE_IMPORT + anchor, 1)

    if "find_downloaded_player_photo(selected_name" not in source:
        markers = (
            "                # Keep the exact-name Wikimedia photo as a verified fallback.",
            "                wikimedia_photo = find_player_photo(selected_name)",
            "                # API-Football is the only player-image provider in V21.",
            "                # Read only the locally downloaded API-Football portrait.",
            "                photo = find_api_football_player_photo(",
        )
        start = next((source.find(marker) for marker in markers if marker in source), -1)
        if start < 0:
            raise SystemExit("Could not locate the existing player portrait block; no page changes applied.")
        block_start = source.rfind("\n", 0, start) + 1
        end = source.find("                if portrait:", start)
        if end < 0:
            raise SystemExit("Could not locate the existing portrait rendering branch; no page changes applied.")
        source = source[:block_start] + IMAGE_BLOCK + source[end:]

    # Replace the image attribution block, without changing the player bio/stats block.
    page_anchor = source.find("                if portrait:")
    credit_start = source.find("                if photo:", page_anchor)
    bio_start = source.find("                if external_profile:", credit_start)
    if credit_start >= 0 and bio_start > credit_start:
        source = source[:credit_start] + CREDIT_BLOCK + source[bio_start:]

    forbidden = (
        "find_player_photo(",
        "find_thesportsdb_player_photo(",
        "find_api_football_player_photo(",
        "wikimedia_photo",
        "thesportsdb_photo",
        "THESPORTSDB",
        "Wikimedia",
        "TheSportsDB",
    )
    remaining = [token for token in forbidden if token.casefold() in source.casefold()]
    if remaining:
        raise SystemExit(f"Legacy portrait-provider references remain in Player Statistics: {remaining}")
    if "find_downloaded_player_photo(selected_name" not in source:
        raise SystemExit("The Player Statistics page does not use the local API-Football cache after patching.")
    page.write_text(source, encoding="utf-8")


def _replace_top_level_section(text: str, section_name: str, replacement: str) -> str:
    start_match = re.search(rf"(?m)^  {re.escape(section_name)}:\s*$", text)
    if not start_match:
        return text
    start = start_match.start()
    next_match = re.search(r"(?m)^(?:  [A-Za-z0-9_-]+:|[A-Za-z0-9_-]+:)\s*$", text[start_match.end():])
    end = start_match.end() + next_match.start() if next_match else len(text)
    return text[:start] + replacement.rstrip() + "\n\n" + text[end:].lstrip("\n")


def _patch_compose(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"(?m)^\s*THESPORTSDB_API_KEY:.*\r?\n", "", text)
    if "      - ./reports:/app/reports" not in text:
        raise SystemExit("Could not locate dashboard reports bind mount in docker-compose.yml.")
    if "      - ./images:/app/images" not in text:
        text = text.replace(
            "      - ./reports:/app/reports\n",
            "      - ./reports:/app/reports\n      - ./images:/app/images\n",
            1,
        )

    text = _replace_top_level_section(text, "player-image-collector", "")
    volume_marker = re.search(r"(?m)^volumes:\s*$", text)
    if not volume_marker:
        raise SystemExit("Could not locate the top-level volumes section in docker-compose.yml.")
    text = text[:volume_marker.start()] + COLLECTOR_SERVICE + "\n" + text[volume_marker.start():]
    if "THESPORTSDB_API_KEY:" in text or "player-image-collector:" not in text:
        raise SystemExit("docker-compose.yml did not pass portrait-collector patch validation.")
    path.write_text(text, encoding="utf-8")


def _patch_env(path: Path, example: bool = False) -> None:
    if not path.exists() and not example:
        return
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    text = re.sub(r"(?m)^# Optional TheSportsDB.*\r?\n", "", text)
    text = re.sub(r"(?m)^THESPORTSDB_API_KEY=.*\r?\n?", "", text)
    if not re.search(r"(?m)^API_FOOTBALL_KEY=", text):
        text = text.rstrip() + "\n\n# API-Football key from https://dashboard.api-football.com/\nAPI_FOOTBALL_KEY=\n"
    defaults = {
        "API_FOOTBALL_LEAGUE_ID": "78",
        "API_FOOTBALL_SEASON": "2026",
        "API_FOOTBALL_LEAGUE_SHORTCUT": "bl1",
        "API_FOOTBALL_IMAGES_PER_DAY": "100",
        "API_FOOTBALL_DAILY_API_BUDGET": "80",
        "API_FOOTBALL_MIN_REQUEST_INTERVAL_SECONDS": "6.2",
        "API_FOOTBALL_IMAGE_COLLECTION_ENABLED": "true",
        "API_FOOTBALL_IMAGE_RETRY_SECONDS": "1800",
    }
    for key, value in defaults.items():
        if not re.search(rf"(?m)^{re.escape(key)}=", text):
            text = text.rstrip() + f"\n{key}={value}\n"
    path.write_text(text.rstrip() + "\n", encoding="utf-8")


def _patch_ignore_file(path: Path, entries: list[str]) -> None:
    if not path.exists():
        return
    lines = path.read_text(encoding="utf-8").splitlines()
    lines = [line for line in lines if line != "reports/thesportsdb_player_photo_cache.json"]
    for entry in entries:
        if entry not in lines:
            lines.append(entry)
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def main(project_root: str) -> None:
    root = Path(project_root).resolve()
    page = root / "analysis_pages" / "11_Player_Statistics.py"
    compose = root / "docker-compose.yml"
    if not page.is_file() or not compose.is_file() or not (root / "Dockerfile").is_file():
        raise SystemExit("Project must contain analysis_pages/11_Player_Statistics.py, docker-compose.yml and Dockerfile.")

    _replace_player_page(page)
    _patch_compose(compose)
    _patch_env(root / ".env", example=False)
    _patch_env(root / ".env.example", example=True)

    _patch_ignore_file(root / ".gitignore", [
        "images/players/*.png", "images/players/*.jpg", "images/players/*.jpeg", "images/players/*.webp",
        "images/players/manifest.json", "images/players/roster_cache.json",
        "images/players/daily_progress.json", "images/players/api_request_usage.json",
        "images/players/unmatched_players.csv", "images/players/*.tmp",
    ])
    _patch_ignore_file(root / ".dockerignore", [
        "images/players/*.png", "images/players/*.jpg", "images/players/*.jpeg", "images/players/*.webp",
        "images/players/manifest.json", "images/players/roster_cache.json",
        "images/players/daily_progress.json", "images/players/api_request_usage.json",
        "images/players/unmatched_players.csv", "images/players/*.tmp",
    ])

    obsolete = [
        root / "app_pages" / "player_photos.py",
        root / "app_pages" / "thesportsdb_player_photos.py",
        root / "scripts" / "apply_thesportsdb_player_photos.py",
        root / "tests" / "test_thesportsdb_player_photos_v20.py",
        root / "reports" / "thesportsdb_player_photo_cache.json",
    ]
    for path in obsolete:
        if path.is_file():
            path.unlink()
    for cache_dir in (root / "app_pages" / "__pycache__", root / "scripts" / "__pycache__", root / "tests" / "__pycache__"):
        if cache_dir.is_dir():
            for pattern in ("player_photos.*.pyc", "thesportsdb_player_photos.*.pyc", "apply_thesportsdb_player_photos.*.pyc", "test_thesportsdb_player_photos_v20.*.pyc"):
                for path in cache_dir.glob(pattern):
                    path.unlink(missing_ok=True)

    image_dir = root / "images" / "players"
    image_dir.mkdir(parents=True, exist_ok=True)
    (image_dir / ".gitkeep").touch(exist_ok=True)
    print("Player Statistics now reads only locally saved API-Football portraits.")
    print("TheSportsDB and Wikimedia helpers/fallbacks and their obsolete cache were removed.")
    print("Docker Compose now starts a persistent player-image-collector service with restart: unless-stopped.")
    print("The collector runs immediately on container start and once on each new UTC day while Docker remains running.")
    print("Player images and the resumable manifest/progress are stored under images/players.")
    print("The dashboard and collector share the same root images folder; database volumes are unchanged.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: apply_api_football_docker_daily_images_v23.py PROJECT_ROOT")
    main(sys.argv[1])
