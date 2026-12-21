"""Pure helpers for safe, source-grounded match event presentation."""
from __future__ import annotations

import pandas as pd

def goal_minute_label(row) -> str:
    minute = row.get("minute")
    if minute is None or pd.isna(minute):
        label = "Minute unavailable"
    else:
        label = f"{int(minute)}′"
    if bool(row.get("is_overtime", False)):
        label += " · added time"
    return label


def enrich_goal_events(events: pd.DataFrame, home_team_id: int, away_team_id: int) -> pd.DataFrame:
    """Resolve the credited side from source team IDs, with score-step fallback."""
    if events is None or events.empty:
        empty = pd.DataFrame() if events is None else events.copy()
        if not empty.empty:
            empty["scoring_side"] = pd.Series(dtype="object")
        return empty
    frame = events.copy().sort_values(["minute", "goal_id"], na_position="last").reset_index(drop=True)
    sides = []
    previous_home, previous_away = 0, 0
    previous_score_known = True
    for _, row in frame.iterrows():
        team_id = row.get("scoring_team_id")
        side = None
        if pd.notna(team_id):
            if int(team_id) == int(home_team_id):
                side = "Home"
            elif int(team_id) == int(away_team_id):
                side = "Away"
        current_home, current_away = row.get("score_home_after"), row.get("score_away_after")
        score_known = pd.notna(current_home) and pd.notna(current_away)
        if side is None and score_known:
            if previous_score_known:
                delta_home = int(current_home) - previous_home
                delta_away = int(current_away) - previous_away
                if delta_home > 0 and delta_away == 0:
                    side = "Home"
                elif delta_away > 0 and delta_home == 0:
                    side = "Away"
            # If no reliable prior running score exists, do not guess the scoring side.
        sides.append(side or "Unknown")
        if score_known:
            previous_home, previous_away = int(current_home), int(current_away)
            previous_score_known = True
        else:
            previous_score_known = False
    frame["scoring_side"] = sides
    frame["minute_label"] = frame.apply(goal_minute_label, axis=1)
    frame["event_type"] = frame.apply(
        lambda row: "Own goal" if bool(row.get("is_own_goal", False)) else (
            "Penalty" if bool(row.get("is_penalty", False)) else "Goal"
        ), axis=1,
    )
    frame["score_after"] = frame.apply(
        lambda row: f"{int(row.score_home_after)}–{int(row.score_away_after)}"
        if pd.notna(row.score_home_after) and pd.notna(row.score_away_after) else "Score not recorded", axis=1,
    )
    return frame
