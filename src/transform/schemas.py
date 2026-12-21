"""Optional Pandera dataframe validation before PostgreSQL loads."""
from __future__ import annotations
import pandas as pd


def validate_parsed_data(parsed: dict[str, list[dict]]) -> None:
    """Validate important match invariants with Pandera (included in requirements).

    The raw JSON is retained even when validation fails, so bad source records are reviewable.
    """
    try:
        import pandera.pandas as pa
    except ImportError:
        # Parser and PostgreSQL constraints remain active if the optional local validator is absent.
        return
    rows = parsed.get("matches", [])
    if not rows:
        return
    frame = pd.DataFrame(rows)
    # The parser returns timezone-aware UTC datetimes for TIMESTAMPTZ. Pandera's
    # pa.DateTime check here is timezone-naive, so validate a UTC-naive view only;
    # parsed rows themselves remain timezone-aware for PostgreSQL loading.
    frame["kickoff_utc"] = pd.to_datetime(frame["kickoff_utc"], utc=True).dt.tz_localize(None)
    schema = pa.DataFrameSchema(
        {
            "match_id": pa.Column(int, nullable=False),
            "league_shortcut": pa.Column(str, nullable=False),
            "season_start_year": pa.Column(int, nullable=False),
            "kickoff_utc": pa.Column(pa.DateTime, nullable=False),
            "home_team_id": pa.Column(int, nullable=False),
            "away_team_id": pa.Column(int, nullable=False),
            "is_finished": pa.Column(bool, nullable=False),
            "home_goals_ft": pa.Column(float, nullable=True, coerce=True, checks=pa.Check.ge(0)),
            "away_goals_ft": pa.Column(float, nullable=True, coerce=True, checks=pa.Check.ge(0)),
        },
        checks=pa.Check(lambda df: (df["home_team_id"] != df["away_team_id"]).all(), error="Home and away teams must differ"),
        strict=False,
    )
    schema.validate(frame, lazy=True)
