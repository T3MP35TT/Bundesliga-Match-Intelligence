"""Football-first presentation helpers for SQL Lab query results.

This module deliberately separates visual classification/rendering from SQL execution.
It never edits query text, writes to PostgreSQL, or changes the returned DataFrame.
"""
from __future__ import annotations

import html
import math
import re
from typing import Any
from urllib.parse import urlparse

import pandas as pd


def _norm(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value).strip().lower())


def _column_map(frame: pd.DataFrame) -> dict[str, str]:
    return {_norm(column): str(column) for column in frame.columns}


def _pick(columns: dict[str, str], *aliases: str) -> str | None:
    for alias in aliases:
        found = columns.get(_norm(alias))
        if found:
            return found
    return None


def classify_result(frame: pd.DataFrame) -> str:
    """Classify a result only when its column structure provides a strong signal."""
    if frame is None or frame.empty or not len(frame.columns):
        return "empty"
    columns = _column_map(frame)

    home = _pick(columns, "home_team", "home_team_name", "home_club", "home")
    away = _pick(columns, "away_team", "away_team_name", "away_club", "away")
    home_goals = _pick(columns, "home_goals", "goals_home", "home_score", "score_home")
    away_goals = _pick(columns, "away_goals", "goals_away", "away_score", "score_away")
    if (home and away and (home_goals or away_goals)) or (
        _pick(columns, "home_team_id") and _pick(columns, "away_team_id")
        and (home_goals or away_goals)
    ):
        return "matches"

    player = _pick(columns, "player_name", "scorer_name", "player", "scorer", "full_name")
    goals = _pick(columns, "goals", "goal_count", "scored_goals", "total_goals")
    if player and (goals or _pick(columns, "assists", "appearances", "minutes_played")):
        return "players"

    team = _pick(columns, "team_name", "club_name", "club", "team", "short_name", "team_id")
    points = _pick(columns, "points", "pts", "total_points")
    rank = _pick(columns, "final_rank", "rank", "position", "place", "league_position")
    table_signals = sum(bool(_pick(columns, *aliases)) for aliases in (
        ("played", "matches_played", "games_played", "p"),
        ("wins", "won", "w"),
        ("draws", "draw", "d"),
        ("losses", "lost", "l"),
        ("goals_for", "gf", "scored"),
        ("goals_against", "ga", "conceded"),
        ("goal_difference", "goal_diff", "gd"),
    ))
    if team and points and (rank or table_signals >= 2):
        return "standings"

    if team and len([c for c in frame.columns if pd.api.types.is_numeric_dtype(frame[c])]) >= 2:
        return "team_comparison"
    if _pick(columns, "matchday", "round", "kickoff_utc", "match_date", "date"):
        return "match_data"
    return "generic"


def _safe_text(value: Any, empty: str = "—") -> str:
    if value is None:
        return empty
    try:
        if pd.isna(value):
            return empty
    except (TypeError, ValueError):
        pass
    if isinstance(value, float):
        if math.isnan(value):
            return empty
        if value.is_integer():
            return f"{int(value):,}"
        return f"{value:,.2f}".rstrip("0").rstrip(".")
    if hasattr(value, "strftime"):
        try:
            return value.strftime("%d %b %Y")
        except Exception:
            pass
    return str(value)


def _safe_image_url(value: Any) -> str | None:
    url = _safe_text(value, "")
    if not url:
        return None
    try:
        parsed = urlparse(url)
    except ValueError:
        return None
    if parsed.scheme == "https" and parsed.netloc:
        return url
    return None


def build_team_lookup(metadata: pd.DataFrame | None) -> dict[str, dict[str, str]]:
    """Build verified team labels/crest references from dim_team query results."""
    lookup: dict[str, dict[str, str]] = {}
    if metadata is None or metadata.empty:
        return lookup
    columns = _column_map(metadata)
    id_col = _pick(columns, "team_id", "id")
    name_col = _pick(columns, "team_name", "name", "club_name")
    short_col = _pick(columns, "short_name", "team_short_name", "short")
    image_col = _pick(columns, "icon_url", "crest_url", "logo_url", "team_logo_url")
    if not id_col or not name_col:
        return lookup
    for _, row in metadata.iterrows():
        key = _safe_text(row[id_col], "")
        name = _safe_text(row[name_col], "")
        if not key or not name:
            continue
        lookup[key] = {
            "name": name,
            "short": _safe_text(row[short_col], "") if short_col else "",
            "image": _safe_image_url(row[image_col]) if image_col else None,
        }
    return lookup


def enrich_team_labels(frame: pd.DataFrame, team_lookup: dict[str, dict[str, str]] | None) -> pd.DataFrame:
    """Return a presentation-only copy with names/crest URLs resolved from dim_team."""
    display = frame.copy()
    if not team_lookup:
        return display
    columns = _column_map(display)
    for id_alias, label_name, image_name in (
        ("team_id", "_display_team", "_display_crest"),
        ("home_team_id", "_display_home_team", "_display_home_crest"),
        ("away_team_id", "_display_away_team", "_display_away_crest"),
    ):
        id_col = _pick(columns, id_alias)
        if not id_col:
            continue
        names, images = [], []
        for value in display[id_col]:
            entry = team_lookup.get(_safe_text(value, ""), {})
            names.append(entry.get("name") or f"Club { _safe_text(value) }")
            images.append(entry.get("image") or "")
        display[label_name] = names
        display[image_name] = images
    return display


def _avatar(name: str, image_url: str | None, *, size: int = 30) -> str:
    escaped_name = html.escape(name, quote=True)
    if image_url:
        return (
            f'<span class="sql-avatar"><img src="{html.escape(image_url, quote=True)}" '
            f'alt="{escaped_name}" loading="lazy"></span>'
        )
    initials = "".join(part[0] for part in re.findall(r"[A-Za-z0-9]+", name)[:2]).upper() or "FC"
    return f'<span class="sql-avatar sql-avatar-fallback">{html.escape(initials)}</span>'


def _find_team_fields(columns: dict[str, str]) -> tuple[str | None, str | None]:
    name_col = _pick(columns, "_display_team", "team_name", "club_name", "club", "team", "short_name")
    id_col = _pick(columns, "team_id")
    return name_col, id_col


def split_standings_groups(frame: pd.DataFrame) -> list[tuple[str, pd.DataFrame]]:
    """Split a multi-season/multi-competition query into independent league tables."""
    columns = _column_map(frame)
    league_col = _pick(columns, "league_shortcut", "league", "competition", "competition_name")
    season_col = _pick(columns, "season_start_year", "season_year", "season", "season_label")
    group_cols = [col for col in (league_col, season_col) if col]
    if not group_cols:
        return [("All clubs", frame)]

    groups = list(frame.groupby(group_cols, dropna=False, sort=False))
    if not groups:
        return [("All clubs", frame)]

    def label_group(key: Any) -> str:
        values = key if isinstance(key, tuple) else (key,)
        parts: list[str] = []
        for column, value in zip(group_cols, values):
            clean = _safe_text(value)
            if column == season_col and clean != "—":
                try:
                    year = int(float(clean))
                    clean = f"{year}/{str(year + 1)[-2:]}"
                except (TypeError, ValueError, OverflowError):
                    pass
            parts.append(clean)
        return " · ".join(parts)

    labelled = [(label_group(key), group.copy()) for key, group in groups]
    # Put the newest season first; retain source ordering within the same season.
    if season_col:
        def season_sort(item: tuple[str, pd.DataFrame]) -> float:
            value = item[1].iloc[0][season_col]
            try:
                return float(value)
            except (TypeError, ValueError):
                match = re.search(r"(?:19|20)\d{2}", str(value))
                return float(match.group(0)) if match else float("-inf")
        labelled.sort(key=season_sort, reverse=True)
    return labelled


def standings_markup(frame: pd.DataFrame, max_rows: int = 40) -> str:
    """Render a responsive football standings board as escaped HTML."""
    columns = _column_map(frame)
    team_col, _ = _find_team_fields(columns)
    rank_col = _pick(columns, "final_rank", "rank", "position", "place", "league_position")
    fields = [
        ("played", "played", "p"), ("wins", "wins", "w"), ("draws", "draws", "d"),
        ("losses", "losses", "l"), ("goals_for", "goals for", "gf"),
        ("goals_against", "goals against", "ga"),
        ("goal_difference", "goal difference", "gd"), ("points", "points", "pts"),
    ]
    resolved = [(key, label, _pick(columns, *(
        {"played": ("played", "matches_played", "games_played", "p"),
         "wins": ("wins", "won", "w"), "draws": ("draws", "draw", "d"),
         "losses": ("losses", "lost", "l"), "goals_for": ("goals_for", "gf", "scored"),
         "goals_against": ("goals_against", "ga", "conceded"),
         "goal_difference": ("goal_difference", "goal_diff", "gd"),
         "points": ("points", "pts", "total_points")}[key]
    ))) for key, label, _ in fields]
    resolved = [(key, label, col) for key, label, col in resolved if col]
    if team_col is None:
        team_col = _pick(columns, "team_id")
    if rank_col and team_col:
        ordered = frame.sort_values(rank_col, ascending=True, kind="stable", na_position="last")
    elif team_col and _pick(columns, "points", "pts", "total_points"):
        ordered = frame.sort_values(_pick(columns, "points", "pts", "total_points"), ascending=False, kind="stable")
    else:
        ordered = frame
    ordered = ordered.head(max_rows)

    headers = "".join(f'<th class="sql-num">{html.escape(label)}</th>' for _, label, _ in resolved)
    rows = []
    for index, (_, row) in enumerate(ordered.iterrows(), start=1):
        rank = _safe_text(row[rank_col]) if rank_col else str(index)
        team_name = _safe_text(row[team_col]) if team_col else f"Club {index}"
        crest_col = _pick(columns, "_display_crest", "icon_url", "crest_url", "logo_url")
        crest = _safe_image_url(row[crest_col]) if crest_col else None
        values = "".join(
            f'<td class="sql-num">{html.escape(_safe_text(row[col]))}</td>'
            for _, _, col in resolved
        )
        form_col = _pick(columns, "form", "last_five", "last_5", "recent_form")
        form_html = ""
        if form_col:
            result_chars = re.findall(r"[WDL]", _safe_text(row[form_col], "").upper())[-5:]
            chips = "".join(f'<i class="sql-form sql-form-{char.lower()}">{char}</i>' for char in result_chars)
            form_html = f'<span class="sql-formline">{chips}</span>'
        rows.append(
            '<tr>'
            f'<td class="sql-rank"><span class="sql-rank-badge">{html.escape(rank)}</span></td>'
            f'<td><div class="sql-club-cell">{_avatar(team_name, crest)}'
            f'<span class="sql-club-name">{html.escape(team_name)}</span>{form_html}</div></td>'
            f'{values}</tr>'
        )
    return (
        '<div class="sql-table-shell"><table class="sql-football-table">'
        f'<thead><tr><th class="sql-rank">#</th><th>CLUB</th>{headers}</tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></div>'
    )


def players_markup(frame: pd.DataFrame, max_rows: int = 30) -> str:
    columns = _column_map(frame)
    player_col = _pick(columns, "player_name", "scorer_name", "player", "scorer", "full_name")
    if not player_col:
        return ""
    goals_col = _pick(columns, "goals", "goal_count", "scored_goals", "total_goals")
    rank_col = _pick(columns, "rank", "position", "place", "scorer_rank")
    club_col = _pick(columns, "team_name", "club_name", "club", "team", "short_name")
    photo_col = _pick(columns, "photo_url", "portrait_url", "image_url", "player_image", "image")
    secondary = [(label, _pick(columns, *aliases)) for label, aliases in (
        ("ASSISTS", ("assists", "total_assists")), ("APPS", ("appearances", "matches_played", "apps")),
        ("MIN", ("minutes_played", "minutes")),
    )]
    secondary = [(label, col) for label, col in secondary if col]
    ordered = frame.sort_values(goals_col, ascending=False, kind="stable", na_position="last") if goals_col else frame
    max_goals = max([float(v) for v in pd.to_numeric(ordered[goals_col], errors="coerce").dropna().tolist()] or [1.0]) if goals_col else 1.0
    cards = []
    for index, (_, row) in enumerate(ordered.head(max_rows).iterrows(), start=1):
        name = _safe_text(row[player_col])
        photo = _safe_image_url(row[photo_col]) if photo_col else None
        goals = _safe_text(row[goals_col]) if goals_col else "—"
        try:
            width = min(100.0, max(0.0, float(row[goals_col]) / max_goals * 100)) if goals_col else 0.0
        except (TypeError, ValueError):
            width = 0.0
        meta_parts = []
        if club_col:
            meta_parts.append(_safe_text(row[club_col]))
        meta_parts.extend(f"{label} {_safe_text(row[col])}" for label, col in secondary)
        secondary_html = "".join(
            f'<span class="sql-player-stat"><b>{html.escape(_safe_text(row[col]))}</b><small>{html.escape(label)}</small></span>'
            for label, col in secondary
        )
        rank = _safe_text(row[rank_col]) if rank_col else str(index)
        cards.append(
            '<div class="sql-player-row">'
            f'<span class="sql-player-rank">{html.escape(rank)}</span>'
            f'{_avatar(name, photo, size=38)}'
            f'<div class="sql-player-main"><div class="sql-player-name">{html.escape(name)}</div>'
            f'<div class="sql-player-meta">{html.escape(" · ".join(meta_parts) or "Player statistics")}</div>'
            f'<div class="sql-player-bar"><span style="width:{width:.1f}%"></span></div></div>'
            f'<div class="sql-player-goals"><b>{html.escape(goals)}</b><small>{"GOALS" if goals_col else "VALUE"}</small></div>'
            f'{secondary_html}</div>'
        )
    return f'<div class="sql-player-board">{"".join(cards)}</div>'


def matches_markup(frame: pd.DataFrame, team_lookup: dict[str, dict[str, str]] | None = None, max_rows: int = 24) -> str:
    columns = _column_map(frame)
    home_col = _pick(columns, "home_team", "home_team_name", "home_club", "home")
    away_col = _pick(columns, "away_team", "away_team_name", "away_club", "away")
    home_id = _pick(columns, "home_team_id")
    away_id = _pick(columns, "away_team_id")
    home_goals = _pick(columns, "home_goals", "goals_home", "home_score", "score_home")
    away_goals = _pick(columns, "away_goals", "goals_away", "away_score", "score_away")
    if not home_col and home_id:
        home_col = home_id
    if not away_col and away_id:
        away_col = away_id
    if not home_col or not away_col:
        return ""
    cards = []
    for _, row in frame.head(max_rows).iterrows():
        home_value, away_value = row[home_col], row[away_col]
        home_meta = (team_lookup or {}).get(_safe_text(home_value, ""), {}) if home_col == home_id else {}
        away_meta = (team_lookup or {}).get(_safe_text(away_value, ""), {}) if away_col == away_id else {}
        home_name = home_meta.get("name") or _safe_text(home_value)
        away_name = away_meta.get("name") or _safe_text(away_value)
        home_logo = home_meta.get("image") or None
        away_logo = away_meta.get("image") or None
        score = f'{_safe_text(row[home_goals]) if home_goals else "–"} : {_safe_text(row[away_goals]) if away_goals else "–"}'
        date_col = _pick(columns, "kickoff_utc", "match_date", "date", "kickoff")
        date_text = _safe_text(row[date_col]) if date_col else "MATCH RESULT"
        cards.append(
            '<div class="sql-match-card">'
            f'<div class="sql-match-date">{html.escape(date_text)}</div>'
            '<div class="sql-match-line">'
            f'<div class="sql-match-team">{_avatar(home_name, home_logo)}<span>{html.escape(home_name)}</span></div>'
            f'<div class="sql-match-score">{html.escape(score)}</div>'
            f'<div class="sql-match-team sql-match-away"><span>{html.escape(away_name)}</span>{_avatar(away_name, away_logo)}</div>'
            '</div></div>'
        )
    return f'<div class="sql-match-grid">{"".join(cards)}</div>'


def result_theme_css() -> str:
    return r"""<style>
.sql-centre{margin:.5rem 0 1rem;border-radius:16px;overflow:hidden;background:linear-gradient(118deg,#0b1829 0%,#142b45 68%,#1c3c56 100%);color:#f2f6fb;border:1px solid #294661;box-shadow:0 12px 28px rgba(13,27,46,.13)}
.sql-centre-top{display:flex;align-items:center;justify-content:space-between;gap:1rem;padding:1rem 1.2rem .75rem;border-bottom:1px solid rgba(255,255,255,.1)}
.sql-centre-kicker{font-size:.64rem;letter-spacing:.16em;font-weight:900;color:#a8bdd1;text-transform:uppercase}
.sql-centre-title{font-size:1.12rem;font-weight:850;color:#fff;margin-top:.22rem}
.sql-centre-status{display:inline-flex;align-items:center;gap:.42rem;padding:.35rem .62rem;border-radius:999px;background:rgba(39,178,117,.13);border:1px solid rgba(92,210,151,.28);font-size:.67rem;font-weight:850;letter-spacing:.08em;color:#8ee1b3;text-transform:uppercase;white-space:nowrap}
.sql-centre-status:before{content:"";width:7px;height:7px;border-radius:50%;background:#52d397;box-shadow:0 0 0 4px rgba(82,211,151,.13)}
.sql-centre-stats{display:flex;flex-wrap:wrap;gap:.5rem 1.35rem;padding:.68rem 1.2rem .82rem;color:#c5d2df;font-size:.75rem}
.sql-centre-stats b{color:#fff;font-weight:850}
.sql-board-label{display:flex;align-items:center;justify-content:space-between;gap:1rem;margin:.85rem 0 .5rem;color:#344963;font-size:.73rem;font-weight:850;letter-spacing:.12em;text-transform:uppercase}
.sql-table-shell{overflow-x:auto;border-radius:14px;border:1px solid #243e58;background:#0e2034;box-shadow:0 8px 22px rgba(13,27,46,.12)}
.sql-football-table{width:100%;border-collapse:collapse;min-width:680px;color:#eaf0f7;font-size:.82rem;font-variant-numeric:tabular-nums}
.sql-football-table thead{background:#142b44}
.sql-football-table th{padding:.8rem .7rem;text-align:left;color:#a9bdd1;font-size:.63rem;letter-spacing:.1em;font-weight:900;text-transform:uppercase;border-bottom:1px solid #2b435c;white-space:nowrap}
.sql-football-table td{padding:.67rem .7rem;border-bottom:1px solid rgba(181,204,226,.09);white-space:nowrap}
.sql-football-table tbody tr:nth-child(even){background:rgba(255,255,255,.025)}
.sql-football-table tbody tr:hover{background:rgba(58,180,125,.10)}
.sql-football-table tbody tr:last-child td{border-bottom:0}
.sql-football-table .sql-num{text-align:right;font-weight:750;color:#e4edf6}
.sql-rank{width:44px;text-align:center!important}
.sql-rank-badge{display:inline-flex;min-width:25px;height:25px;align-items:center;justify-content:center;border-radius:7px;background:#213d58;color:#d8e5f1;font-size:.73rem;font-weight:900}
.sql-club-cell{display:flex;align-items:center;gap:.58rem;min-width:150px}
.sql-club-name{font-weight:800;color:#f7f9fc}
.sql-avatar{display:inline-flex;flex:0 0 30px;width:30px;height:30px;align-items:center;justify-content:center;overflow:hidden;border-radius:50%;background:#e9eef4;border:1px solid rgba(255,255,255,.18);color:#19324c;font-size:.62rem;font-weight:900}
.sql-avatar img{width:100%;height:100%;object-fit:contain;background:#fff}
.sql-avatar-fallback{background:linear-gradient(145deg,#e9f1f7,#b9c9d8);border-color:#8ea8bd}
.sql-formline{display:inline-flex;gap:2px;margin-left:.2rem}
.sql-form{display:inline-flex;width:18px;height:18px;align-items:center;justify-content:center;border-radius:5px;font-style:normal;font-size:.58rem;font-weight:900}
.sql-form-w{background:#15583f;color:#9df0c5}.sql-form-d{background:#644a17;color:#f7d98a}.sql-form-l{background:#682b32;color:#ffb0b5}
.sql-player-board{display:grid;gap:.42rem}
.sql-player-row{display:flex;align-items:center;gap:.68rem;min-width:0;padding:.72rem .85rem;border:1px solid #29435d;border-radius:12px;background:linear-gradient(100deg,#10243a,#172e47);color:#fff;box-shadow:0 3px 9px rgba(13,27,46,.07)}
.sql-player-rank{display:inline-flex;flex:0 0 28px;height:28px;align-items:center;justify-content:center;border-radius:8px;background:#243f5a;color:#c9d9e8;font-weight:900;font-size:.76rem}
.sql-player-main{flex:1;min-width:90px}.sql-player-name{font-size:.88rem;font-weight:850;color:#fff}.sql-player-meta{font-size:.68rem;color:#9fb4c8;margin-top:.14rem}
.sql-player-bar{height:4px;border-radius:5px;background:#29435d;margin-top:.42rem;overflow:hidden}.sql-player-bar span{display:block;height:100%;background:linear-gradient(90deg,#2ab47e,#9bdfb9);border-radius:5px}
.sql-player-goals{text-align:right;min-width:42px}.sql-player-goals b{display:block;color:#8fe3b6;font-size:1.15rem;font-weight:900}.sql-player-goals small,.sql-player-stat small{display:block;font-size:.55rem;letter-spacing:.1em;color:#91a8be;font-weight:850}
.sql-player-stat{min-width:45px;text-align:center;border-left:1px solid #34506a;padding-left:.7rem}.sql-player-stat b{display:block;color:#e5edf5;font-size:.85rem}
.sql-match-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:.65rem}
.sql-match-card{border-radius:13px;background:linear-gradient(120deg,#10243a,#1a3550);border:1px solid #2b4964;padding:.8rem .9rem;color:#fff;box-shadow:0 5px 14px rgba(13,27,46,.08)}
.sql-match-date{text-align:center;color:#98b0c7;font-size:.62rem;letter-spacing:.12em;font-weight:850;text-transform:uppercase;margin-bottom:.7rem}
.sql-match-line{display:flex;align-items:center;gap:.65rem}.sql-match-team{flex:1;display:flex;align-items:center;gap:.45rem;min-width:0;color:#eef4fa;font-size:.76rem;font-weight:800}.sql-match-team span:last-child{overflow:hidden;text-overflow:ellipsis}.sql-match-away{justify-content:flex-end;text-align:right}
.sql-match-score{flex:0 0 auto;border-radius:9px;background:#0a1727;border:1px solid #36516a;padding:.46rem .6rem;color:#fff;font-size:1.06rem;font-weight:950;font-variant-numeric:tabular-nums}
.sql-result-note{color:#7b8b9d;font-size:.72rem;margin:.45rem 0 .8rem}
@media(max-width:650px){.sql-centre-top{align-items:flex-start;flex-direction:column}.sql-player-row{gap:.42rem;padding:.62rem}.sql-player-stat{padding-left:.42rem;min-width:34px}.sql-player-meta{max-width:180px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
</style>"""


def result_header_markup(title: str, rows: int, columns: int, elapsed: float, truncated: bool) -> str:
    status = "DISPLAY LIMIT REACHED" if truncated else "QUERY COMPLETE"
    return (
        '<div class="sql-centre">'
        '<div class="sql-centre-top"><div>'
        '<div class="sql-centre-kicker">BUNDESLIGA INTELLIGENCE · SQL MATCH CENTRE</div>'
        f'<div class="sql-centre-title">{html.escape(title)}</div></div>'
        f'<div class="sql-centre-status">{status}</div></div>'
        '<div class="sql-centre-stats">'
        f'<span><b>{rows:,}</b> rows</span><span><b>{columns:,}</b> fields</span>'
        f'<span><b>{elapsed:.3f}s</b> query time</span>'
        '<span>READ-ONLY DATA</span></div></div>'
    )


def render_football_view(
    frame: pd.DataFrame,
    result_type: str,
    team_lookup: dict[str, dict[str, str]] | None = None,
    widget_key: str | None = None,
) -> bool:
    """Render the semantic football view. Return False if the result has no supported renderer."""
    import streamlit as st

    display = enrich_team_labels(frame, team_lookup)
    if result_type == "standings":
        groups = split_standings_groups(display)
        if len(groups) > 1:
            options = [label for label, _ in groups]
            selected_label = st.selectbox(
                "Competition / season", options,
                key=f"sql_standings_group_{widget_key or len(frame)}",
            )
            selected_frame = next(group for label, group in groups if label == selected_label)
        else:
            selected_label, selected_frame = groups[0]
        group_title = html.escape(selected_label.upper())
        st.markdown(
            f'<div class="sql-board-label"><span>LEAGUE TABLE</span><span>{group_title} · CLUB PERFORMANCE</span></div>',
            unsafe_allow_html=True,
        )
        st.markdown(standings_markup(selected_frame), unsafe_allow_html=True)
        if len(selected_frame) > 40:
            st.caption("Football table preview shows the first 40 clubs. Download the full query result for all rows.")
        return True
    if result_type == "players":
        st.markdown('<div class="sql-board-label"><span>PLAYER LEADERBOARD</span><span>INDIVIDUAL PERFORMANCE</span></div>', unsafe_allow_html=True)
        markup = players_markup(display)
        if not markup:
            return False
        st.markdown(markup, unsafe_allow_html=True)
        if len(display) > 30:
            st.caption("Leaderboard preview shows the first 30 players. Download the full query result for all rows.")
        return True
    if result_type == "matches":
        st.markdown('<div class="sql-board-label"><span>MATCH CENTRE</span><span>FIXTURE RESULTS</span></div>', unsafe_allow_html=True)
        markup = matches_markup(display, team_lookup)
        if not markup:
            return False
        st.markdown(markup, unsafe_allow_html=True)
        if len(display) > 24:
            st.caption("Match centre preview shows the first 24 fixtures. Download the full query result for all rows.")
        return True
    if result_type in {"team_comparison", "match_data"}:
        st.markdown('<div class="sql-board-label"><span>FOOTBALL DATA BOARD</span><span>QUERY OUTPUT</span></div>', unsafe_allow_html=True)
        _render_styled_table(st, display.head(40))
        if len(display) > 40:
            st.caption("Preview shows the first 40 rows. Use Data grid or download for complete results.")
        return True
    if result_type == "generic":
        st.markdown('<div class="sql-board-label"><span>QUERY DATA</span><span>FOOTBALL INTELLIGENCE</span></div>', unsafe_allow_html=True)
        _render_styled_table(st, display.head(40))
        if len(display) > 40:
            st.caption("Styled preview shows the first 40 rows. Use Data grid or download for complete results.")
        return True
    return False


def _render_styled_table(st: Any, frame: pd.DataFrame, max_columns: int = 12) -> None:
    shown = frame.iloc[:, :max_columns]
    head = "".join(f"<th>{html.escape(str(column))}</th>" for column in shown.columns)
    rows = []
    for _, row in shown.iterrows():
        cells = "".join(f"<td>{html.escape(_safe_text(value))}</td>" for value in row.tolist())
        rows.append(f"<tr>{cells}</tr>")
    st.markdown(
        '<div class="sql-table-shell"><table class="sql-football-table"><thead><tr>'
        f'{head}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>',
        unsafe_allow_html=True,
    )
    if len(frame.columns) > max_columns:
        st.caption(f"Styled preview shows {max_columns} columns. The Data grid includes all columns.")


def build_chart(frame: pd.DataFrame, x_col: str, y_col: str, chart_kind: str = "Bar"):
    """Build a dark, football-branded Plotly figure for an analyst-selected result pair."""
    import plotly.express as px

    chart_frame = frame[[x_col, y_col]].copy().dropna().head(60)
    if chart_kind == "Line":
        fig = px.line(chart_frame, x=x_col, y=y_col, markers=True, color_discrete_sequence=["#45c48c"])
    elif chart_kind == "Area":
        fig = px.area(chart_frame, x=x_col, y=y_col, color_discrete_sequence=["#45c48c"])
    else:
        fig = px.bar(chart_frame, x=x_col, y=y_col, color_discrete_sequence=["#36ad7b"])
    fig.update_layout(
        template="plotly_dark", paper_bgcolor="#0d1b2e", plot_bgcolor="#10263c",
        font=dict(family="Inter, Segoe UI, Arial, sans-serif", color="#dce7f1", size=12),
        height=430, margin=dict(l=28, r=24, t=30, b=68),
        xaxis_title=x_col.replace("_", " ").title(),
        yaxis_title=y_col.replace("_", " ").title(),
        hoverlabel=dict(bgcolor="#152f49", font=dict(color="#ffffff"), bordercolor="#34536e"),
    )
    fig.update_xaxes(showgrid=False, linecolor="#456079", tickfont=dict(color="#a9bed1"), automargin=True)
    fig.update_yaxes(showgrid=True, gridcolor="rgba(180,205,225,.12)", zerolinecolor="#456079", tickfont=dict(color="#a9bed1"))
    return fig
