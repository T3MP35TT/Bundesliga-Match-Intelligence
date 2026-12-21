"""Validate the five-section button navigation and all dashboard pages."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import traceback

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))
PAGE_FILES = sorted((ROOT / "analysis_pages").glob("*.py"))
SECTION_FILES = sorted(
    path for path in (ROOT / "sections").glob("*.py")
    if path.name not in {"common.py", "__init__.py"}
)
ENTRYPOINT = ROOT / "app.py"

EXPECTED_NAV_ITEMS = (
    "🏠  Overview",
    "🏆  League Explorer",
    "🎯  Predictions & Scenarios",
    "⚽  Players",
    "📊  Research Workbench",
)


def main() -> None:
    try:
        from streamlit.testing.v1 import AppTest
    except ImportError as exc:
        raise RuntimeError(
            "Streamlit AppTest is unavailable. Install requirements.txt in the project .venv."
        ) from exc

    if not ENTRYPOINT.exists() or not PAGE_FILES or len(SECTION_FILES) != 4:
        raise RuntimeError(
            "The dashboard entrypoint, original pages, or four section wrappers are missing"
        )

    entry_source = ENTRYPOINT.read_text(encoding="utf-8")
    button_navigation_contract = (
        "st.sidebar.button(" in entry_source
        and "st.sidebar.radio(" not in entry_source
        and "NAVIGATION = {" in entry_source
        and "for nav_index, nav_label in enumerate(NAVIGATION)" in entry_source
        and 'st.session_state["bmi_main_navigation"]' in entry_source
        and "on_click=_set_active_navigation" in entry_source
        and 'type="primary" if nav_label == selected else "secondary"' in entry_source
    )
    navigation_contract = {
        # Five stateful sidebar buttons are the current approved navigation pattern.
        # Do not require the retired radio widget: its circular markers were removed in V13.1.
        "uses_controlled_sidebar_navigation": button_navigation_contract,
        "has_exactly_five_navigation_items": all(
            item in entry_source for item in EXPECTED_NAV_ITEMS
        ),
        "executes_selected_section": "runpy.run_path(str(script_path))" in entry_source,
        "removes_automatic_multipage_navigation": (
            "st.navigation(" not in entry_source and "st.Page(" not in entry_source
        ),
        "uses_no_invalid_hash_icon": 'icon="#"' not in entry_source,
        "has_four_grouped_sections": len(SECTION_FILES) == 4,
        "does_not_use_reserved_pages_folder": not (ROOT / "pages").exists(),
    }
    navigation_contract["passed"] = all(navigation_contract.values())

    targets = [ENTRYPOINT, *SECTION_FILES, *PAGE_FILES]
    checks = []
    runtime_navigation_button_count = None

    for path in targets:
        try:
            app = AppTest.from_file(str(path), default_timeout=180).run(timeout=180)
            exceptions = [str(item.value) for item in list(app.exception)]
            visible_errors = [str(item.value) for item in list(app.error)]
            database_errors = [
                message for message in visible_errors + exceptions
                if "Cannot connect to PostgreSQL" in message or "OperationalError" in message
            ]
            button_count = len(list(app.button))
            if path == ENTRYPOINT:
                runtime_navigation_button_count = button_count
                if button_count != len(EXPECTED_NAV_ITEMS):
                    visible_errors.append(
                        "Expected exactly five rendered sidebar navigation buttons; "
                        f"found {button_count}."
                    )
            passed = not exceptions and not visible_errors and not database_errors
            checks.append({
                "page": str(path.relative_to(ROOT)),
                "passed": passed,
                "exceptions": exceptions,
                "database_errors": database_errors,
                "visible_errors": visible_errors,
                "widgets_rendered": {
                    "selectboxes": len(list(app.selectbox)),
                    "sliders": len(list(app.slider)),
                    "buttons": button_count,
                },
            })
        except Exception as exc:
            checks.append({
                "page": str(path.relative_to(ROOT)),
                "passed": False,
                "exceptions": [f"{type(exc).__name__}: {exc}", traceback.format_exc()],
                "database_errors": [],
                "visible_errors": [],
                "widgets_rendered": {},
            })

    report = {
        "status": (
            "PASS" if navigation_contract["passed"] and checks
            and all(item["passed"] for item in checks) else "FAIL"
        ),
        "navigation_contract": navigation_contract,
        "navigation_items": list(EXPECTED_NAV_ITEMS),
        "runtime_navigation_button_count": runtime_navigation_button_count,
        "original_analysis_modules_tested": len(PAGE_FILES),
        "section_pages_tested": len(SECTION_FILES),
        "entrypoint_tested": True,
        "scripts_tested": len(checks),
        "checks": checks,
    }
    out = ROOT / "reports" / "dashboard_validation.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    failed = [item for item in checks if not item["passed"]]
    print(json.dumps(report, indent=2))
    if not navigation_contract["passed"] or failed:
        raise RuntimeError(
            "Five-button navigation/page validation failed; see reports/dashboard_validation.json"
        )
    print(
        f"PASS: validated five sidebar buttons, {len(SECTION_FILES)} section tabs, "
        f"and {len(PAGE_FILES)} original analytical modules; "
        "report: reports/dashboard_validation.json"
    )


if __name__ == "__main__":
    main()
