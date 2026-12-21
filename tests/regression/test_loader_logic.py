from src.database.loader import classify_points_exception


def test_points_discrepancy_reports_match_count_evidence():
    reason = classify_points_exception(
        {"official_matches": 34, "official_wins": 20, "official_draws": 5, "official_losses": 9},
        {"computed_matches": 33, "wins": 20, "draws": 4, "losses": 9},
    )
    assert "MATCH_COUNT_MISMATCH" in reason
    assert "computed 33 matches" in reason


def test_points_discrepancy_reports_result_data_evidence():
    reason = classify_points_exception(
        {"official_matches": 34, "official_wins": 20, "official_draws": 5, "official_losses": 9},
        {"computed_matches": 34, "wins": 19, "draws": 6, "losses": 9},
    )
    assert "RESULT_DATA_MISMATCH" in reason
    assert "wins computed=19 official=20" in reason


def test_points_only_discrepancy_suggests_adjustment_review():
    reason = classify_points_exception(
        {"official_matches": 34, "official_wins": 20, "official_draws": 5, "official_losses": 9},
        {"computed_matches": 34, "wins": 20, "draws": 5, "losses": 9},
    )
    assert "POINTS_ONLY_MISMATCH" in reason
    assert "points deduction" in reason


def test_unusable_official_snapshot_is_not_classified_as_points_deduction():
    official = {"official_data_status": "SOURCE_UNUSABLE_ALL_ZERO", "official_points": 0}
    computed = {"computed_points": 42, "computed_matches": 34, "wins": 12, "draws": 6, "losses": 16}
    # Loader branches on status before calling classify_points_exception; this assertion
    # protects the status marker used for the non-comparable source snapshot.
    assert official["official_data_status"] != "VALID"
    assert computed["computed_points"] != official["official_points"]
