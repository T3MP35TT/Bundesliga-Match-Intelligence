"""Plain-language state classification for saved season simulations."""


def classify_race_view(
    fixtures: int,
    completed: int,
    selected_day: int | None,
    final_snapshot_day: int | None,
) -> str:
    """Return final_results, historical_replay, or season_projection.

    A completed season at its last saved simulation snapshot is not a forecast.
    Earlier snapshots from a completed season remain useful as historical replay.
    """
    fixtures = int(fixtures or 0)
    completed = int(completed or 0)
    if fixtures > 0 and completed >= fixtures:
        if (
            selected_day is not None
            and final_snapshot_day is not None
            and int(selected_day) == int(final_snapshot_day)
        ):
            return "final_results"
        return "historical_replay"
    return "season_projection"
