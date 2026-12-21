from src.transform.parser import parse_match, parse_season
from src.transform.schemas import validate_parsed_data


def test_timezone_aware_utc_datetime_passes_pandera(sample_match_json):
    parsed = parse_season([sample_match_json], "bl1", 2024)
    # No exception: UTC-aware source timestamps are validated without changing load values.
    validate_parsed_data(parsed)
    assert str(parsed["matches"][0]["kickoff_utc"].tzinfo) == "UTC"
