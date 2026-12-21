"""Pure formatting helpers for recorded player goal-event logs."""
from __future__ import annotations

import pandas as pd


def _minute_label(value: object) -> str:
    if value is None or pd.isna(value):
        return "—"
    try:
        number = int(value)
    except (TypeError, ValueError, OverflowError):
        return "—"
    return f"{number}'" if number <= 90 else "90+'"


def _truthy(value: object) -> bool:
    if value is None or pd.isna(value):
        return False
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "t", "yes", "y"}


def build_player_match_log(goals: pd.DataFrame, selected_team: int | None) -> pd.DataFrame:
    """Return a display-ready player match log.

    SQLAlchemy/PostgreSQL exposes the selected SQL alias ``matchday`` in lowercase.
    Some older extracts have ``Matchday`` and some event feeds have no matchday at
    all. Support all three without allowing a missing optional field to break the page.
    """
    columns = ["Date", "MD", "Venue", "Opponent", "Score", "Minute", "Penalty"]
    if goals is None or goals.empty:
        return pd.DataFrame(columns=columns)

    log = goals.copy()

    kickoff = pd.to_datetime(log.get("kickoff_utc"), utc=True, errors="coerce")
    if isinstance(kickoff, pd.Series):
        local_dates = kickoff.dt.tz_convert("Asia/Kolkata").dt.strftime("%d %b %Y")
        log["Date"] = local_dates.fillna("—")
    else:
        log["Date"] = "—"

    matchday_source = None
    for candidate in ("matchday", "Matchday", "match_day", "round_number"):
        if candidate in log.columns:
            matchday_source = candidate
            break
    if matchday_source is None:
        log["MD"] = "—"
    else:
        values = pd.to_numeric(log[matchday_source], errors="coerce")
        log["MD"] = values.map(lambda value: str(int(value)) if pd.notna(value) else "—")

    home_ids = pd.to_numeric(log.get("home_team_id", pd.Series(index=log.index, dtype="float64")), errors="coerce")
    away_ids = pd.to_numeric(log.get("away_team_id", pd.Series(index=log.index, dtype="float64")), errors="coerce")
    if selected_team is not None:
        is_home = home_ids.eq(int(selected_team))
    elif "scoring_team_id" in log.columns:
        scoring_ids = pd.to_numeric(log["scoring_team_id"], errors="coerce")
        is_home = scoring_ids.eq(home_ids)
    else:
        is_home = pd.Series(False, index=log.index)

    home_names = log.get("home_team", pd.Series("—", index=log.index)).fillna("—").astype(str)
    away_names = log.get("away_team", pd.Series("—", index=log.index)).fillna("—").astype(str)
    log["Opponent"] = away_names.where(is_home, home_names)
    log["Venue"] = is_home.map({True: "Home", False: "Away"})

    home_goals = pd.to_numeric(log.get("home_goals_ft", pd.Series(index=log.index, dtype="float64")), errors="coerce")
    away_goals = pd.to_numeric(log.get("away_goals_ft", pd.Series(index=log.index, dtype="float64")), errors="coerce")
    log["Score"] = [
        f"{int(h)}–{int(a)}" if pd.notna(h) and pd.notna(a) else "—"
        for h, a in zip(home_goals, away_goals)
    ]

    log["Minute"] = log.get("minute", pd.Series(index=log.index, dtype="float64")).map(_minute_label)
    log["Penalty"] = log.get("is_penalty", pd.Series(False, index=log.index)).map(
        lambda value: "Yes" if _truthy(value) else "—"
    )

    return log[columns].reset_index(drop=True)
