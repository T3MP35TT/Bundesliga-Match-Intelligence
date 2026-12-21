from scripts.validate_sql import load_query_blocks


def test_all_read_only_sql_exercises_are_parseable():
    blocks = load_query_blocks()
    assert len(blocks) == 20
    assert blocks[0]["section"] == "01"
    assert blocks[-1]["section"] == "17"
    assert all(block["sql"].strip().upper().startswith(("WITH", "SELECT")) for block in blocks)


def test_goal_event_reconciliation_query_reports_direction_and_percentage():
    block = next(item for item in load_query_blocks() if item["section"] == "12")
    sql = block["sql"].lower()
    assert "too_few_goal_events" in sql
    assert "too_many_goal_events" in sql
    assert "reconciliation_pct" in sql


def test_schema_contains_every_parser_goal_column_and_models_tables():
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    schema = (root / "sql" / "01_schema.sql").read_text(encoding="utf-8").lower()
    for column in ("goal_id", "match_id", "minute", "scoring_team_id", "score_is_reconstructed", "score_home_after", "score_away_after"):
        assert column in schema
    for table in ("elo_rating", "sim_results", "model_prediction", "model_evaluation", "model_calibration", "etl_run_log", "dq_results"):
        assert f"create table if not exists {table}" in schema


def test_database_schema_runner_applies_both_schema_and_indexes():
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    runner = (root / "src" / "database" / "connection.py").read_text(encoding="utf-8")
    assert "01_schema.sql" in runner
    assert "02_indexes.sql" in runner
    assert "04_api_enrichment.sql" in runner


def test_unbeaten_streak_query_returns_one_longest_streak_per_team():
    from scripts.validate_sql import load_query_blocks
    query = next(block["sql"] for block in load_query_blocks() if block["section"] == "13")
    assert "PARTITION BY team_id ORDER BY unbeaten_matches DESC" in query
    assert "WHERE team_streak_rank=1" in query


def test_model_report_card_does_not_treat_zero_modal_draw_rate_as_page_failure():
    from pathlib import Path
    page = (Path(__file__).resolve().parents[2] / "analysis_pages" / "7_Model_Report_Card.py").read_text(encoding="utf-8")
    assert "st.error" not in page
    assert "actual_draw_rate" in page
    assert "draw_probability_gap" in page
    assert "not automatically a calibration failure" in page


def test_direct_database_maintenance_scripts_bootstrap_project_root():
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    for name in ("apply_schema.py", "load_reference_data.py"):
        source = (root / "scripts" / name).read_text(encoding="utf-8")
        assert "Path(__file__).resolve().parents[1]" in source
        assert "sys.path.insert(0, str(ROOT))" in source


def test_verifier_enables_project_import_path_and_live_postgres_test():
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    source = (root / "VERIFY_FINAL.ps1").read_text(encoding="utf-8")
    assert "$env:PYTHONPATH" in source
    assert "$env:RUN_DB_INTEGRATION = '1'" in source
    assert "Complete pytest suite including live PostgreSQL smoke test" in source
    assert "analysis_pages" in source
    assert "scripts" in source
