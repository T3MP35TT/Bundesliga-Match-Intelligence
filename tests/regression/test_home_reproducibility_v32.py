from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[2]
HOME = ROOT / "analysis_pages" / "0_Home.py"


def test_home_is_independent_of_database_availability():
    source = HOME.read_text(encoding="utf-8")
    ast.parse(source)
    for forbidden in ("require_database(", "available_leagues(", "query_df(", "FROM fact_match"):
        assert forbidden not in source


def test_home_explains_docker_launch_and_safe_shutdown():
    source = HOME.read_text(encoding="utf-8")
    for required in (
        "docker compose config --quiet",
        "docker compose up -d --build",
        "docker compose ps",
        "docker compose down",
        "docker compose down -v",
        "persistent PostgreSQL volume",
        "player-image-collector",
    ):
        assert required in source


def test_home_documents_reproducible_pipeline_modes_and_artifacts():
    source = HOME.read_text(encoding="utf-8")
    for required in (
        "--from-raw", "--models-only", "--simulations 10000", "--seed 42",
        "--mode incremental", "pipeline_latest.json", "model_config.json",
        "api_requests.jsonl", "etl_run_log", "dq_results",
    ):
        assert required in source


def test_home_contains_project_structure_and_project_architecture():
    source = HOME.read_text(encoding="utf-8")
    for required in (
        "src/extract/", "src/transform/", "database/", "src/analytics/",
        "src/models/", "src/quality/", "analysis_pages/", "sections/",
        "app_pages/", "sql/", "scripts/", "notebooks/", "images/players/",
        "reports/", "docs/", "tests/",
    ):
        assert required in source
