from src.quality.checks import _core_rules


def test_306_match_completeness_gate_only_checks_historical_seasons():
    rules = {name: (table, severity, sql) for name, table, severity, sql in _core_rules()}
    table, severity, sql = rules["complete_season_306_matches"]

    assert table == "fact_match"
    assert severity == "ERROR"
    assert "WHERE season_start_year BETWEEN 2010 AND 2025" in sql
    assert "GROUP BY 1,2 HAVING COUNT(*)<>306" in sql
    assert "COUNT(*) FILTER (WHERE is_finished)<>306" in sql


def test_in_progress_2026_27_is_excluded_from_full_season_gate():
    rules = {name: sql for name, _, _, sql in _core_rules()}
    sql = rules["complete_season_306_matches"]

    # The historical validation range ends at season start year 2025 (2025/26).
    # Current 2026/27 facts remain available to model and simulation stages.
    assert "BETWEEN 2010 AND 2025" in sql
    assert "BETWEEN 2010 AND 2026" not in sql
