r"""Move detailed tests into tests/regression and install concise project test suites.

Run once from the project root with:
    .\.venv\Scripts\python.exe scripts\reorganize_tests.py

The script preserves every existing tests/test_*.py file. It adjusts only
Path(__file__).resolve().parents[1] expressions in moved tests so they still
resolve to the project root one directory deeper.
"""
from __future__ import annotations

import io
import re
import shutil
import sys
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / "tests"
REGRESSION = TESTS / "regression"
TEMPLATES = ROOT / "test_reorganization" / "main_tests"

MAIN_TEST_FILES = {
    "test_dashboard.py",
    "test_sql_lab.py",
    "test_models.py",
    "test_api.py",
    "test_analytics.py",
    "test_etl_pipeline.py",
    "test_postgres.py",
    "test_project.py",
}

# Token sequence for Path(__file__).resolve().parents[1]. String literals are
# single STRING tokens, so assertions containing this text are not rewritten.
ROOT_EXPR = [
    (tokenize.NAME, "Path"),
    (tokenize.OP, "("),
    (tokenize.NAME, "__file__"),
    (tokenize.OP, ")"),
    (tokenize.OP, "."),
    (tokenize.NAME, "resolve"),
    (tokenize.OP, "("),
    (tokenize.OP, ")"),
    (tokenize.OP, "."),
    (tokenize.NAME, "parents"),
    (tokenize.OP, "["),
    (tokenize.NUMBER, "1"),
    (tokenize.OP, "]"),
]


def _line_offsets(source: str) -> list[int]:
    offsets = [0]
    for line in source.splitlines(keepends=True):
        offsets.append(offsets[-1] + len(line))
    return offsets


def adjust_project_root_expression(source: str) -> tuple[str, int]:
    """Change code expressions parents[1] to parents[2], never string literals."""
    tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    significant = [
        item for item in tokens
        if item.type not in {
            tokenize.ENCODING, tokenize.NL, tokenize.NEWLINE,
            tokenize.INDENT, tokenize.DEDENT, tokenize.COMMENT,
            tokenize.ENDMARKER,
        }
    ]
    offsets = _line_offsets(source)
    replacements: list[tuple[int, int, str]] = []

    for index in range(len(significant) - len(ROOT_EXPR) + 1):
        window = significant[index:index + len(ROOT_EXPR)]
        if all(
            token.type == expected_type and token.string == expected_text
            for token, (expected_type, expected_text) in zip(window, ROOT_EXPR)
        ):
            token = window[-2]
            start = offsets[token.start[0] - 1] + token.start[1]
            end = offsets[token.end[0] - 1] + token.end[1]
            replacements.append((start, end, "2"))

    for start, end, value in reversed(replacements):
        source = source[:start] + value + source[end:]

    return source, len(replacements)


def update_pytest_config(pyproject: Path) -> bool:
    """Exclude tests/regression from default collection without replacing config."""
    if not pyproject.exists():
        raise FileNotFoundError(f"Missing {pyproject}")

    source = pyproject.read_text(encoding="utf-8")
    section = re.search(
        r"(?ms)^\[tool\.pytest\.ini_options\]\s*\n(.*?)(?=^\[|\Z)",
        source,
    )
    if not section:
        raise RuntimeError("[tool.pytest.ini_options] section not found in pyproject.toml")

    body = section.group(1)
    setting = re.search(r"(?m)^norecursedirs\s*=.*$", body)
    desired = 'norecursedirs = ["regression"]'

    if setting:
        new_body = body[:setting.start()] + desired + body[setting.end():]
    else:
        # Keep the setting next to testpaths when present; otherwise append it.
        testpaths = re.search(r"(?m)^testpaths\s*=.*$", body)
        insert_at = testpaths.end() if testpaths else len(body.rstrip())
        new_body = body[:insert_at] + "\n" + desired + body[insert_at:]

    updated = source[:section.start(1)] + new_body + source[section.end(1):]
    if updated != source:
        pyproject.write_text(updated, encoding="utf-8")
        return True
    return False


def main() -> int:
    if not TESTS.is_dir():
        print(f"ERROR: tests folder not found: {TESTS}")
        return 1
    if not TEMPLATES.is_dir():
        already_installed = all(
            (TESTS / name).is_file()
            and (TESTS / name).read_text(encoding="utf-8").lstrip().startswith(
                '"""MAIN PROJECT TEST SUITE:'
            )
            for name in MAIN_TEST_FILES
        )
        if already_installed and REGRESSION.is_dir():
            update_pytest_config(ROOT / "pyproject.toml")
            print("Test structure is already installed; no files moved or overwritten.")
            return 0
        print(f"ERROR: test suite templates not found: {TEMPLATES}")
        return 1

    template_files = sorted(TEMPLATES.glob("test_*.py"))
    template_names = {path.name for path in template_files}
    if template_names != MAIN_TEST_FILES:
        print("ERROR: the new main test suite templates are incomplete.")
        print("Expected:", sorted(MAIN_TEST_FILES))
        print("Found:   ", sorted(template_names))
        return 1

    REGRESSION.mkdir(parents=True, exist_ok=True)
    (REGRESSION / "__init__.py").write_text(
        '"""Detailed historical regression tests retained separately."""\n',
        encoding="utf-8",
    )

    moved = 0
    adjusted = 0
    for source_path in sorted(TESTS.glob("test_*.py")):
        existing_content = source_path.read_text(encoding="utf-8")
        is_installed_main_suite = (
            source_path.name in MAIN_TEST_FILES
            and existing_content.lstrip().startswith('"""MAIN PROJECT TEST SUITE:')
        )
        if is_installed_main_suite:
            continue

        destination = REGRESSION / source_path.name
        if destination.exists():
            print(f"ERROR: refusing to overwrite existing regression test: {destination}")
            return 1

        content = existing_content
        updated, changes = adjust_project_root_expression(content)
        # A small number of historical tests inspect sibling test source files.
        # Those files now live under tests/regression/.
        updated, sibling_changes = re.subn(
            r'(ROOT\s*/\s*"tests"\s*/\s*)("test_[A-Za-z0-9_]+\.py")',
            r'\1"regression" / \2',
            updated,
        )
        adjusted += sibling_changes
        destination.write_text(updated, encoding="utf-8")
        source_path.unlink()
        moved += 1
        adjusted += changes

    installed = 0
    for template in template_files:
        destination = TESTS / template.name
        if destination.exists():
            # Idempotent rerun: only leave an already-installed main test alone.
            continue
        shutil.copy2(template, destination)
        installed += 1

    config_changed = update_pytest_config(ROOT / "pyproject.toml")

    # Remove only this patch's temporary template directory after successful install.
    shutil.rmtree(TEMPLATES.parent, ignore_errors=True)

    print("\n===== TEST STRUCTURE UPDATED =====")
    print("Existing tests moved to:", REGRESSION.relative_to(ROOT))
    print("Existing test files moved:", moved)
    print("Project-root path references adjusted:", adjusted)
    print("New main test suites installed:", installed)
    print("Default pytest excludes tests/regression:", config_changed or True)
    print("\nMain test files:")
    for name in sorted(MAIN_TEST_FILES):
        print("  tests/" + name)
    print("\nRun main project tests:")
    print(r"  .\.venv\Scripts\python.exe -m pytest tests -v")
    print("\nRun all detailed regression tests:")
    print(r'  .\.venv\Scripts\python.exe -m pytest --override-ini="norecursedirs=" tests/regression -v')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
