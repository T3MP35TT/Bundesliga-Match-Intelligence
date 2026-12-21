"""Small, testable helpers for the interactive Season Mode view."""
from __future__ import annotations

from collections.abc import Iterable


def visible_snapshot_days(
    snapshot_days: Iterable[int],
    *,
    season_complete: bool,
    latest_completed_matchday: int | None,
) -> list[int]:
    """Hide future placeholder snapshots for an in-progress season.

    Saved rows after the latest matchday with an actual completed result can be
    identical copies of today's forecast. They are not historical observations
    and must not be presented as future matchday forecasts.
    """
    days = sorted({int(day) for day in snapshot_days})
    if season_complete:
        return days
    if latest_completed_matchday is None:
        return [day for day in days if day == 0]
    return [day for day in days if day <= int(latest_completed_matchday)]


def fair_decimal_odds(probability: float | int | None) -> float | None:
    """Return probability-derived fair decimal odds (no bookmaker margin)."""
    try:
        value = float(probability)
    except (TypeError, ValueError):
        return None
    if value <= 0 or value > 1:
        return None
    return 1.0 / value


def manager_scenario_scoreline(club_is_home: bool, outcome: str) -> tuple[int, int]:
    """Representative scoreline for a selected club-perspective what-if."""
    key = str(outcome).strip().lower()
    if key == "win":
        return (2, 0) if club_is_home else (0, 2)
    if key == "draw":
        return (1, 1)
    if key == "loss":
        return (0, 2) if club_is_home else (2, 0)
    raise ValueError("outcome must be Win, Draw, or Loss")
