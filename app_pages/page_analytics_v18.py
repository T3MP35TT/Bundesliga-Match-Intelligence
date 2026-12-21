"""Pure helpers for the official-style fixtures, player and standings pages."""
from __future__ import annotations

from collections import defaultdict
from typing import Iterable

import pandas as pd


def completed_mask(fixtures: pd.DataFrame) -> pd.Series:
    if fixtures is None or fixtures.empty:
        index = fixtures.index if fixtures is not None else None
        return pd.Series([], dtype=bool, index=index)
    return (
        fixtures["is_finished"].fillna(False).astype(bool)
        & fixtures["home_goals_ft"].notna()
        & fixtures["away_goals_ft"].notna()
    )


def latest_complete_matchday(fixtures: pd.DataFrame) -> int:
    """Highest matchday for which every fixture supplied for that round is finished with a score."""
    if fixtures is None or fixtures.empty or "matchday" not in fixtures:
        return 0
    frame = fixtures.dropna(subset=["matchday"]).copy()
    if frame.empty:
        return 0
    frame["_complete"] = completed_mask(frame).astype(int)
    summary = frame.groupby("matchday", as_index=False).agg(
        fixtures=("match_id", "count"), completed=("_complete", "sum")
    )
    full = summary.loc[summary.fixtures.eq(summary.completed), "matchday"]
    return int(full.max()) if not full.empty else 0


def default_fixture_matchday(fixtures: pd.DataFrame) -> int | None:
    """Choose the first matchday containing unfinished fixtures, otherwise the latest round."""
    if fixtures is None or fixtures.empty or "matchday" not in fixtures:
        return None
    frame = fixtures.dropna(subset=["matchday"]).copy()
    if frame.empty:
        return None
    frame["_complete"] = completed_mask(frame)
    open_rounds = sorted(int(value) for value in frame.loc[~frame._complete, "matchday"].dropna().unique())
    if open_rounds:
        return open_rounds[0]
    return int(frame.matchday.max())


def fixtures_with_local_time(fixtures: pd.DataFrame, timezone_name: str = "Asia/Kolkata") -> pd.DataFrame:
    """Add local kickoff/day/date fields while preserving the original UTC timestamp."""
    frame = fixtures.copy() if fixtures is not None else pd.DataFrame()
    if frame.empty:
        for column in ("kickoff_local", "local_date", "local_day", "local_date_label", "local_time"):
            frame[column] = pd.Series(dtype="object")
        return frame
    utc = pd.to_datetime(frame["kickoff_utc"], utc=True, errors="coerce")
    local = utc.dt.tz_convert(timezone_name)
    frame["kickoff_local"] = local
    frame["local_date"] = local.dt.strftime("%Y-%m-%d")
    frame["local_day"] = local.dt.strftime("%A")
    frame["local_date_label"] = local.dt.strftime("%d %B %Y")
    frame["local_time"] = local.dt.strftime("%H:%M")
    return frame


def calculate_table_view(fixtures: pd.DataFrame, view: str = "Full", form_matches: int = 5) -> pd.DataFrame:
    """Reconstruct full, home-only, away-only or last-N form tables from completed scores."""
    columns = ["team_id", "played", "wins", "draws", "losses", "gf", "ga", "gd", "points", "form", "rank"]
    if fixtures is None or fixtures.empty:
        return pd.DataFrame(columns=columns)

    frame = fixtures.loc[completed_mask(fixtures)].copy()
    if frame.empty:
        return pd.DataFrame(columns=columns)
    frame["kickoff_utc"] = pd.to_datetime(frame["kickoff_utc"], utc=True, errors="coerce")
    mode = str(view or "Full").strip().casefold()
    records: list[dict] = []

    if mode == "form":
        frame = frame.sort_values(["kickoff_utc", "match_id"])
        by_team: dict[int, list[dict]] = defaultdict(list)
        for match in frame.itertuples(index=False):
            hg, ag = int(match.home_goals_ft), int(match.away_goals_ft)
            if hg > ag:
                home_result, away_result = "W", "L"
            elif hg < ag:
                home_result, away_result = "L", "W"
            else:
                home_result = away_result = "D"
            by_team[int(match.home_team_id)].append({"result": home_result, "gf": hg, "ga": ag, "kickoff": match.kickoff_utc})
            by_team[int(match.away_team_id)].append({"result": away_result, "gf": ag, "ga": hg, "kickoff": match.kickoff_utc})
        for team_id, results in by_team.items():
            selected = results[-max(1, int(form_matches)):]
            records.append(_summarise_team(team_id, selected))
    else:
        for match in frame.itertuples(index=False):
            hg, ag = int(match.home_goals_ft), int(match.away_goals_ft)
            if mode in {"full", "home"}:
                records.append(_team_result(int(match.home_team_id), hg, ag, match.kickoff_utc))
            if mode in {"full", "away"}:
                records.append(_team_result(int(match.away_team_id), ag, hg, match.kickoff_utc))
        grouped: dict[int, list[dict]] = defaultdict(list)
        for record in records:
            grouped[record["team_id"]].append(record)
        records = [_summarise_team(team_id, rows) for team_id, rows in grouped.items()]

    if not records:
        return pd.DataFrame(columns=columns)
    table = pd.DataFrame(records)
    table["gd"] = table["gf"] - table["ga"]
    table = table.sort_values(["points", "gd", "gf", "team_id"], ascending=[False, False, False, True]).reset_index(drop=True)
    table["rank"] = table[["points", "gd", "gf"]].apply(tuple, axis=1).rank(method="min", ascending=False).astype(int)
    return table.reindex(columns=columns)


def _team_result(team_id: int, gf: int, ga: int, kickoff) -> dict:
    result = "W" if gf > ga else "L" if gf < ga else "D"
    return {"team_id": team_id, "result": result, "gf": gf, "ga": ga, "kickoff": kickoff}


def _summarise_team(team_id: int, rows: Iterable[dict]) -> dict:
    rows = list(rows)
    results = [str(row["result"]) for row in rows]
    wins, draws, losses = results.count("W"), results.count("D"), results.count("L")
    return {
        "team_id": int(team_id), "played": len(rows), "wins": wins, "draws": draws, "losses": losses,
        "gf": sum(int(row["gf"]) for row in rows), "ga": sum(int(row["ga"]) for row in rows),
        "points": wins * 3 + draws, "form": "".join(results),
    }


def source_standings_table(official: pd.DataFrame, teams: pd.DataFrame) -> pd.DataFrame:
    """Build a standings table from the stored OpenLigaDB table snapshot, if it is usable."""
    columns = ["team_id", "played", "wins", "draws", "losses", "gf", "ga", "gd", "points", "form", "rank"]
    if official is None or official.empty or teams is None or teams.empty:
        return pd.DataFrame(columns=columns)
    source = official.copy()
    if "official_data_status" in source:
        source = source.loc[source.official_data_status.eq("VALID")].copy()
    required = ["official_matches", "official_wins", "official_draws", "official_losses",
                "official_goals_for", "official_goals_against", "official_points"]
    if source.empty or any(column not in source for column in required):
        return pd.DataFrame(columns=columns)
    for column in required:
        source[column] = pd.to_numeric(source[column], errors="coerce")
    source = source.dropna(subset=required).drop_duplicates("team_id", keep="last")
    if source.empty:
        return pd.DataFrame(columns=columns)
    source = source.rename(columns={
        "official_matches": "played", "official_wins": "wins", "official_draws": "draws",
        "official_losses": "losses", "official_goals_for": "gf", "official_goals_against": "ga",
        "official_points": "points",
    })
    source["gd"] = source["gf"] - source["ga"]
    # Bundesliga table tie order starts with points, goal difference and goals scored.
    source = source.sort_values(["points", "gd", "gf", "team_id"], ascending=[False, False, False, True]).reset_index(drop=True)
    source["rank"] = source[["points", "gd", "gf"]].apply(tuple, axis=1).rank(method="min", ascending=False).astype(int)
    source["form"] = ""
    merged = teams.merge(source[columns], on="team_id", how="inner")
    if len(merged) < min(16, len(teams)):
        return pd.DataFrame(columns=columns)
    return merged.sort_values(["rank", "team_name"]).reset_index(drop=True)


def reconcile_table(computed: pd.DataFrame, official: pd.DataFrame) -> tuple[int, int, pd.DataFrame]:
    """Return exact club matches, comparable clubs and a compact difference table."""
    if computed is None or computed.empty or official is None or official.empty:
        return 0, 0, pd.DataFrame()
    usable = official.copy()
    if "official_data_status" in usable:
        usable = usable.loc[usable.official_data_status.eq("VALID")]
    if usable.empty:
        return 0, 0, pd.DataFrame()
    merged = computed.merge(usable, on="team_id", how="inner")
    comparisons = {
        "played": "official_matches", "wins": "official_wins", "draws": "official_draws",
        "losses": "official_losses", "gf": "official_goals_for", "ga": "official_goals_against",
        "points": "official_points",
    }
    matched = pd.Series(True, index=merged.index)
    diff_rows = []
    for local, source in comparisons.items():
        if source not in merged:
            continue
        equal = pd.to_numeric(merged[local], errors="coerce").fillna(-999).eq(
            pd.to_numeric(merged[source], errors="coerce").fillna(-998)
        )
        matched &= equal
        for row in merged.loc[~equal, ["team_id", local, source]].itertuples(index=False):
            diff_rows.append({"team_id": int(row.team_id), "metric": local, "dashboard": row[1], "source_table": row[2]})
    return int(matched.sum()), len(merged), pd.DataFrame(diff_rows)
