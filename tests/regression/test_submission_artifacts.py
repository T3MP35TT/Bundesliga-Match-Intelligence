import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_required_root_docker_files_exist():
    assert (ROOT / "docker-compose.yml").is_file()
    assert (ROOT / "Dockerfile").is_file()
    assert (ROOT / ".dockerignore").is_file()


def test_notebook_is_valid_and_inspects_full_match_and_result_types():
    path = ROOT / "notebooks" / "01_openligadb_api_exploration.ipynb"
    notebook = json.loads(path.read_text(encoding="utf-8"))
    code = "\n".join("".join(cell.get("source", [])) for cell in notebook["cells"] if cell["cell_type"] == "code")
    assert notebook["nbformat"] == 4
    assert "json.dumps(matches[0]" in code
    assert "resultName" in code or "result_name" in code
    assert "resultTypeID" in code or "result_type_id" in code


def test_new_dashboard_sections_are_present():
    pages = ROOT / "analysis_pages"
    assert (pages / "10_Club_Directory.py").is_file()
    assert (pages / "11_Player_Statistics.py").is_file()
    assert (pages / "12_SQL_Lab.py").is_file()


def test_requirement_traceability_and_docker_runbook_exist():
    assert (ROOT / "docs" / "requirements_traceability.md").is_file()
    assert (ROOT / "docs" / "docker_runbook.md").is_file()
    assert (ROOT / "docs" / "SQL_Analysis_Queries.sql").is_file()
