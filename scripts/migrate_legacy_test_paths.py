"""Retarget legacy tests to V8's renamed analysis_pages directory.

V8 deliberately moves page scripts out of Streamlit's reserved ``pages/``
directory so the app can use its own five-section navigation. Two pre-existing
repository tests still referenced the old filesystem path. This migration only
updates those stale path assertions; it does not change application behaviour.
"""
from __future__ import annotations

from pathlib import Path


PATCHES = {
    Path("tests/test_submission_artifacts.py"): (
        'pages = ROOT / "pages"',
        'pages = ROOT / "analysis_pages"',
    ),
    Path("tests/test_validation_scripts.py"): (
        ' / "pages" / "7_Model_Report_Card.py"',
        ' / "analysis_pages" / "7_Model_Report_Card.py"',
    ),
}


def _replace_exactly_once(path: Path, old: str, new: str) -> None:
    if not path.is_file():
        raise FileNotFoundError(f"Required project regression test not found: {path}")

    content = path.read_text(encoding="utf-8")
    old_count = content.count(old)
    if old_count == 0 and new in content:
        return  # Already migrated; safe to run the installer again.
    if old_count != 1:
        raise RuntimeError(
            f"Expected exactly one legacy page path in {path}, found {old_count}. "
            "No test file was changed."
        )

    path.write_text(content.replace(old, new, 1), encoding="utf-8")


def migrate_test_paths(project_root: Path) -> list[str]:
    """Update the two stale regression-test paths and return changed files."""
    changed: list[str] = []
    for relative_path, (old, new) in PATCHES.items():
        target = project_root / relative_path
        before = target.read_text(encoding="utf-8") if target.is_file() else None
        _replace_exactly_once(target, old, new)
        after = target.read_text(encoding="utf-8")
        if before != after:
            changed.append(str(relative_path))
    return changed


def main() -> None:
    project_root = Path(__file__).resolve().parents[1]
    changed = migrate_test_paths(project_root)
    if changed:
        print("PASS: updated legacy test paths: " + ", ".join(changed))
    else:
        print("PASS: legacy test paths were already current")


if __name__ == "__main__":
    main()
