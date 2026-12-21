"""MAIN PROJECT TEST SUITE: project schema, documentation and data checks."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_database_schema_contains_core_fact_and_dimension_tables():
    schema = (ROOT / "sql" / "01_schema.sql").read_text(encoding="utf-8").lower()
    for table in (
        "dim_league", "dim_team", "fact_match", "fact_goal",
        "elo_rating", "model_prediction", "sim_results", "etl_run_log", "dq_results",
    ):
        assert f"create table if not exists {table}" in schema


def test_required_technical_documentation_exists():
    for relative in (
        "docs/architecture.md",
        "docs/er_diagram.md",
        "docs/data_dictionary.md",
        "docs/SQL_Analysis_Queries.md",
        "README.md",
    ):
        assert (ROOT / relative).is_file(), f"Missing documentation: {relative}"


def test_all_sixteen_historical_seasons_have_raw_match_files():
    raw = ROOT / "data" / "raw"
    for league in ("bl1", "bl2"):
        for season in range(2010, 2026):
            assert (raw / f"{league}_{season}.json").is_file(), f"Missing {league} {season}"


def test_existing_regression_suite_was_retained_separately():
    regression = ROOT / "tests" / "regression"
    assert regression.is_dir()
    assert any(regression.glob("test_*.py"))
