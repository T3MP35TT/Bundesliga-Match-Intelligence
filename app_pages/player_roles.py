"""Season-scoped, source-backed captain and goalkeeper labels.

OpenLigaDB goal-getter data is not a squad/position feed. Role flags therefore
come only from the separately maintained player_roles CSV and exact names.
No fuzzy matching or identity inference is performed.
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ROLE_COLUMNS = [
    "league_shortcut", "season_start_year", "team_id", "team_name", "player_name",
    "is_captain", "is_goalkeeper", "source_url", "source_label",
]


def normalize_player_name(value: object) -> str:
    """Normalize spacing and case only; preserve all name tokens."""
    if value is None or pd.isna(value):
        return ""
    return re.sub(r"\s+", " ", str(value)).strip().casefold()


def load_player_roles(
    league_shortcut: str,
    season_start_year: int,
    project_root: Path | str | None = None,
) -> pd.DataFrame:
    """Load exact role rows for one competition and season; return empty if absent."""
    root = Path(project_root) if project_root is not None else PROJECT_ROOT
    path = root / "data" / "reference" / "player_roles_2025_26_bl1.csv"
    if not path.exists():
        return pd.DataFrame(columns=ROLE_COLUMNS)
    try:
        roles = pd.read_csv(path)
    except (OSError, pd.errors.ParserError, UnicodeDecodeError):
        return pd.DataFrame(columns=ROLE_COLUMNS)
    missing = set(ROLE_COLUMNS).difference(roles.columns)
    if missing:
        return pd.DataFrame(columns=ROLE_COLUMNS)
    roles = roles.loc[
        (roles["league_shortcut"].astype(str).str.casefold() == str(league_shortcut).casefold())
        & (pd.to_numeric(roles["season_start_year"], errors="coerce") == int(season_start_year))
    ].copy()
    if roles.empty:
        return pd.DataFrame(columns=ROLE_COLUMNS)
    roles["team_id"] = pd.to_numeric(roles["team_id"], errors="coerce").astype("Int64")
    roles["is_captain"] = roles["is_captain"].astype(str).str.casefold().isin({"true", "1", "yes"})
    roles["is_goalkeeper"] = roles["is_goalkeeper"].astype(str).str.casefold().isin({"true", "1", "yes"})
    roles["_name_key"] = roles["player_name"].map(normalize_player_name)
    return roles.drop_duplicates(["team_id", "_name_key"]).reset_index(drop=True)


def format_player_label(
    player_name: str,
    team_name: str | None = None,
    is_captain: bool = False,
    is_goalkeeper: bool = False,
    include_team: bool = False,
) -> str:
    """Build dropdown labels such as 'Manuel Neuer (C) (G)'."""
    label = str(player_name).strip()
    if include_team and team_name:
        label = f"{label} — {team_name}"
    if is_captain:
        label += " (C)"
    if is_goalkeeper:
        label += " (G)"
    return label


def build_player_options(
    scorer_players: pd.DataFrame,
    role_players: pd.DataFrame,
    selected_team_id: int | None = None,
) -> pd.DataFrame:
    """Combine a team's recorded scorers with exact verified captain/GK rows.

    This deliberately does not claim to be a complete squad list: non-scoring
    outfield players are not provided by the OpenLigaDB goal-event endpoints.
    """
    columns = ["player_id", "player_name", "team_id", "team_name", "recorded_goals", "is_captain", "is_goalkeeper"]
    entries: dict[tuple[int | None, str], dict] = {}

    roles = role_players.copy() if role_players is not None else pd.DataFrame(columns=ROLE_COLUMNS)
    role_lookup: dict[tuple[int, str], dict] = {}
    for row in roles.to_dict("records"):
        if not row.get("player_name"):
            continue
        team_value = row.get("team_id")
        if pd.isna(team_value):
            continue
        key = (int(team_value), normalize_player_name(row["player_name"]))
        role_lookup[key] = {
            "is_captain": bool(row.get("is_captain", False)),
            "is_goalkeeper": bool(row.get("is_goalkeeper", False)),
        }

    scorers = scorer_players.copy() if scorer_players is not None else pd.DataFrame()
    if not scorers.empty:
        for row in scorers.to_dict("records"):
            name = str(row.get("player_name") or "").strip()
            if not name:
                continue
            team_value = row.get("team_id")
            team_id = None if team_value is None or pd.isna(team_value) else int(team_value)
            if selected_team_id is not None and team_id != int(selected_team_id):
                continue
            key = (team_id, normalize_player_name(name))
            flags = role_lookup.get((team_id, key[1]), {}) if team_id is not None else {}
            entries[key] = {
                "player_id": row.get("player_id"),
                "player_name": name,
                "team_id": team_id,
                "team_name": row.get("team_name"),
                "recorded_goals": int(row.get("recorded_goals") or 0),
                "is_captain": bool(flags.get("is_captain", False)),
                "is_goalkeeper": bool(flags.get("is_goalkeeper", False)),
            }

    for row in roles.to_dict("records"):
        name = str(row.get("player_name") or "").strip()
        team_value = row.get("team_id")
        if not name or team_value is None or pd.isna(team_value):
            continue
        team_id = int(team_value)
        if selected_team_id is not None and team_id != int(selected_team_id):
            continue
        key = (team_id, normalize_player_name(name))
        existing = entries.get(key, {})
        entries[key] = {
            "player_id": existing.get("player_id"),
            "player_name": existing.get("player_name", name),
            "team_id": team_id,
            "team_name": existing.get("team_name") or row.get("team_name"),
            "recorded_goals": int(existing.get("recorded_goals", 0) or 0),
            "is_captain": bool(existing.get("is_captain", False) or row.get("is_captain", False)),
            "is_goalkeeper": bool(existing.get("is_goalkeeper", False) or row.get("is_goalkeeper", False)),
        }

    if not entries:
        return pd.DataFrame(columns=columns)
    result = pd.DataFrame(entries.values(), columns=columns)
    result = result.sort_values(
        ["recorded_goals", "is_captain", "is_goalkeeper", "player_name"],
        ascending=[False, False, False, True],
        kind="stable",
    ).reset_index(drop=True)
    return result
