"""Reusable standings reconstruction and match outcome helpers."""
from __future__ import annotations
import pandas as pd


def matchday_cutoff(matches: pd.DataFrame, matchday: int):
    """Timestamp after the last scheduled fixture in a selected matchday.

    Falls back to the last known fixture on or before the selected matchday if
    the provider has no exact matchday bucket. Matchday 0 is preseason.
    """
    if matchday <= 0 or matches.empty or "kickoff_utc" not in matches.columns:
        return None
    frame = matches.copy()
    frame["kickoff_utc"] = pd.to_datetime(frame["kickoff_utc"], utc=True, errors="coerce")
    days = pd.to_numeric(frame["matchday"], errors="coerce")
    current = frame.loc[days == matchday, "kickoff_utc"].dropna()
    if current.empty:
        current = frame.loc[days <= matchday, "kickoff_utc"].dropna()
    if current.empty:
        return None

    cutoff = current.max()
    # A fixture from an earlier round can be postponed until after the next
    # round has already started. Do not let that late fixture push the earlier
    # snapshot forward and pull future-round results into the table.
    next_round = frame.loc[days > matchday, "kickoff_utc"].dropna()
    if not next_round.empty:
        next_start = next_round.min()
        if next_start <= cutoff:
            cutoff = next_start - pd.Timedelta(microseconds=1)
    return cutoff


def matches_as_of_matchday(matches: pd.DataFrame, matchday: int) -> pd.DataFrame:
    """Return only scored, finished matches actually kicked off by the snapshot cutoff."""
    cutoff = matchday_cutoff(matches, matchday)
    if cutoff is None:
        return matches.iloc[0:0].copy()
    frame = matches.copy()
    frame["kickoff_utc"] = pd.to_datetime(frame["kickoff_utc"], utc=True, errors="coerce")
    completed = (
        frame["is_finished"].astype(bool)
        & frame["home_goals_ft"].notna()
        & frame["away_goals_ft"].notna()
        & frame["kickoff_utc"].notna()
        & (frame["kickoff_utc"] <= cutoff)
    )
    return frame.loc[completed].copy()


def calculate_standings(matches: pd.DataFrame) -> pd.DataFrame:
    """Rebuild a table from finished full-time results only."""
    finished = matches.loc[
        matches["is_finished"].astype(bool)
        & matches["home_goals_ft"].notna()
        & matches["away_goals_ft"].notna()
    ].copy()
    rows = []
    for m in finished.itertuples(index=False):
        hg, ag = int(m.home_goals_ft), int(m.away_goals_ft)
        rows.append({"team_id": m.home_team_id, "played": 1, "wins": int(hg > ag), "draws": int(hg == ag),
                     "losses": int(hg < ag), "gf": hg, "ga": ag, "points": 3 if hg > ag else 1 if hg == ag else 0})
        rows.append({"team_id": m.away_team_id, "played": 1, "wins": int(ag > hg), "draws": int(hg == ag),
                     "losses": int(ag < hg), "gf": ag, "ga": hg, "points": 3 if ag > hg else 1 if hg == ag else 0})
    if not rows:
        return pd.DataFrame(columns=["team_id", "played", "wins", "draws", "losses", "gf", "ga", "gd", "points", "rank"])
    table = pd.DataFrame(rows).groupby("team_id", as_index=False).sum()
    table["gd"] = table["gf"] - table["ga"]
    # Exact residual ties share a rank; team_id is only a stable display order.
    table = table.sort_values(["points", "gd", "gf", "team_id"], ascending=[False, False, False, True]).reset_index(drop=True)
    table["rank"] = table[["points", "gd", "gf"]].apply(tuple, axis=1).rank(method="min", ascending=False).astype(int)
    return table
