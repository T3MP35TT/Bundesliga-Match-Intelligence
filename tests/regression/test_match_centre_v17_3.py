from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_matchday_fixture_page_retains_result_stage_fact_dependency():
    source = (ROOT / "analysis_pages" / "13_Matchday_Fixtures.py").read_text(encoding="utf-8")
    assert "fact_match_result" in source
    assert "result_stage_count" in source
    assert "Stages" in source
    assert "mr.match_id=m.match_id" in source


def test_matchday_fixture_table_exposes_source_result_stage_count():
    source = (ROOT / "analysis_pages" / "13_Matchday_Fixtures.py").read_text(encoding="utf-8")
    assert '"result_stage_count"' in source
    assert '("Stages", "Stages", .48)' in source


def test_current_docker_runbook_and_verifier_prepare_database_integration():
    runbook = (ROOT / "docs" / "docker_runbook.md").read_text(encoding="utf-8")
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    verifier = (ROOT / "VERIFY_FINAL.ps1").read_text(encoding="utf-8")

    assert "docker compose up -d" in runbook
    assert "pg_isready" in compose
    assert "condition: service_healthy" in compose
    assert "docker compose up -d db" in verifier
    assert "docker inspect --format" in verifier
    assert "$env:RUN_DB_INTEGRATION = '1'" in verifier
    assert "python" in verifier.lower()
    assert "pytest" in verifier
