"""Cloud-only player portrait lookup from Neon metadata and private Cloudflare R2."""
from __future__ import annotations

import base64
from typing import Any

import streamlit as st
from sqlalchemy import text

from src.config import get_setting, setting_enabled
from src.database.connection import get_engine


@st.cache_data(ttl=900, show_spinner=False)
def _load_portrait_records() -> list[dict[str, Any]]:
    """Load current portrait aliases from Neon; the dashboard performs no API calls."""
    query = text(
        """
        SELECT p.player_id, p.player_name AS portrait_name, p.object_key,
               p.provider, p.source_url, p.terms_url,
               a.player_name AS alias_name, a.team_name, a.team_id,
               a.league_shortcut, a.season_start_year
        FROM player_portrait p
        JOIN player_portrait_alias a USING (player_id)
        WHERE p.is_current = TRUE
          AND a.season_start_year = 2026
          AND a.league_shortcut IN ('bl1', 'bl2')
        ORDER BY p.player_id, a.league_shortcut, a.team_name
        """
    )
    with get_engine().connect() as connection:
        return [dict(row) for row in connection.execute(query).mappings().all()]


@st.cache_resource(show_spinner=False)
def _r2_client(account_id: str, access_key_id: str, secret_access_key: str):
    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3",
        endpoint_url=f"https://{account_id}.r2.cloudflarestorage.com",
        aws_access_key_id=access_key_id,
        aws_secret_access_key=secret_access_key,
        region_name="auto",
        config=Config(signature_version="s3v4", retries={"max_attempts": 3, "mode": "standard"}),
    )


@st.cache_data(ttl=3600, max_entries=512, show_spinner=False)
def _r2_png_data_uri(
    account_id: str,
    bucket_name: str,
    access_key_id: str,
    secret_access_key: str,
    object_key: str,
) -> str | None:
    """Fetch one private R2 object and return a browser-ready PNG data URI."""
    from botocore.exceptions import BotoCoreError, ClientError

    try:
        response = _r2_client(account_id, access_key_id, secret_access_key).get_object(
            Bucket=bucket_name, Key=object_key
        )
        image_bytes = response["Body"].read()
    except (BotoCoreError, ClientError, KeyError, OSError):
        return None
    if not image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return None
    return "data:image/png;base64," + base64.b64encode(image_bytes).decode("ascii")


def find_cloud_player_photo(player_name: str, expected_team: str) -> dict[str, str] | None:
    """Return a current-squad API-Football portrait only when explicitly enabled.

    API-Football image rights can be held by third parties. Display is therefore
    opt-in and remains disabled until the project owner confirms permissions.
    """
    if not setting_enabled("ENABLE_API_FOOTBALL_IMAGE_DISPLAY", False):
        return None

    account_id = (get_setting("R2_ACCOUNT_ID") or "").strip()
    bucket_name = (get_setting("R2_BUCKET_NAME") or "").strip()
    access_key_id = (get_setting("R2_READ_ACCESS_KEY_ID") or "").strip()
    secret_access_key = (get_setting("R2_READ_SECRET_ACCESS_KEY") or "").strip()
    if not all((account_id, bucket_name, access_key_id, secret_access_key)):
        return None

    from app_pages.api_football_player_photos import player_name_matches, team_key

    wanted_name = str(player_name or "").strip()
    wanted_team = str(expected_team or "").strip()
    if not wanted_name or not wanted_team:
        return None

    try:
        records = _load_portrait_records()
    except Exception:
        # Missing first-run table or temporary Neon connectivity should not break
        # player statistics; the caller can still use verified Wikimedia aliases.
        return None

    matches = [
        row for row in records
        if player_name_matches(wanted_name, row.get("alias_name"))
        and team_key(wanted_team) == team_key(row.get("team_name"))
    ]
    unique = {str(row["player_id"]): row for row in matches}
    if len(unique) != 1:
        return None

    record = next(iter(unique.values()))
    object_key = str(record.get("object_key") or "")
    # Only accept the numeric player-object naming convention used by the sync job.
    if object_key != f"players/{int(record['player_id'])}.png":
        return None

    image_data_uri = _r2_png_data_uri(
        account_id, bucket_name, access_key_id, secret_access_key, object_key
    )
    if not image_data_uri:
        return None

    return {
        "player_id": str(record["player_id"]),
        "full_name": str(record.get("portrait_name") or wanted_name),
        "team_name": str(record.get("team_name") or wanted_team),
        "image_data_uri": image_data_uri,
        "credit": "API-Football / API-Sports",
        "license": "Provider terms and applicable third-party image rights",
        "source_url": str(record.get("source_url") or "https://www.api-football.com/documentation-v3"),
        "license_url": str(record.get("terms_url") or "https://www.api-football.com/terms"),
        "provider": str(record.get("provider") or "API-Football"),
    }
