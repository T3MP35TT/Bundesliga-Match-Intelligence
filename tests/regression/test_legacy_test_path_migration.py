from pathlib import Path

from scripts.migrate_legacy_test_paths import migrate_test_paths


def test_legacy_tests_are_retargeted_to_analysis_pages(tmp_path: Path):
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_submission_artifacts.py").write_text(
        'def check():\n    pages = ROOT / "pages"\n', encoding="utf-8"
    )
    (tests / "test_validation_scripts.py").write_text(
        'page = (ROOT / "pages" / "7_Model_Report_Card.py").read_text()\n',
        encoding="utf-8",
    )

    changed = migrate_test_paths(tmp_path)

    assert len(changed) == 2
    assert 'pages = ROOT / "analysis_pages"' in (tests / "test_submission_artifacts.py").read_text(encoding="utf-8")
    assert ' / "analysis_pages" / "7_Model_Report_Card.py"' in (tests / "test_validation_scripts.py").read_text(encoding="utf-8")


def test_legacy_test_path_migration_is_idempotent(tmp_path: Path):
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_submission_artifacts.py").write_text(
        'pages = ROOT / "analysis_pages"\n', encoding="utf-8"
    )
    (tests / "test_validation_scripts.py").write_text(
        'page = (ROOT / "analysis_pages" / "7_Model_Report_Card.py").read_text()\n',
        encoding="utf-8",
    )

    assert migrate_test_paths(tmp_path) == []
