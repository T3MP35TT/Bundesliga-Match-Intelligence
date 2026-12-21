"""Helpers for rendering analytical pages inside state-aware workspace tabs."""
from __future__ import annotations

import runpy
from pathlib import Path

import streamlit as st

from app_pages.common import inject_global_styles, page_header
from app_pages.sidebar_live import capture_sidebar_page
from app_pages.sidebar_tabs import capture_tab_selection

ROOT = Path(__file__).resolve().parents[1]


def render_section(
    title: str,
    subtitle: str,
    eyebrow: str,
    tabs: list[tuple[str, str]],
) -> None:
    """Render a section whose selected inner page is reflected in the sidebar.

    All tab bodies continue to render as they did previously, preserving current
    page calculations and filters.  The selected tab is now tracked by Streamlit
    and triggers a rerun, allowing the sidebar to display that tab's own data.
    """
    inject_global_styles()
    page_header(title, subtitle, eyebrow)
    labels = [label for label, _ in tabs]
    if len(tabs) > 1:
        tab_key = "bmi_section_" + "_".join(
            part.lower() for part in title.replace("&", "and").split() if part.isalnum()
        )
        tab_contexts = st.tabs(labels, key=tab_key, on_change="rerun")
        active_label = capture_tab_selection(tab_key, labels, scope="section")
    else:
        tab_contexts = [None]
        active_label = labels[0] if labels else title
        st.session_state["_bmi_sidebar_primary_tab"] = active_label
        st.session_state["_bmi_sidebar_inner_tab"] = None

    active_slug = None
    for tab_context, (label, relative_script) in zip(tab_contexts, tabs):
        script_path = (ROOT / relative_script).resolve()
        if ROOT.resolve() not in script_path.parents:
            raise ValueError(f"Dashboard tab script escapes the project root: {relative_script}")

        if tab_context is not None:
            with tab_context:
                if not script_path.is_file():
                    st.error(f"The {label} view is unavailable: {relative_script}")
                    continue
                _run_child_page(script_path, label, active=(label == active_label))
        else:
            if not script_path.is_file():
                st.error(f"The {label} view is unavailable: {relative_script}")
                continue
            _run_child_page(script_path, label, active=True)

        if label == active_label:
            active_slug = script_path.stem

    st.session_state["_bmi_sidebar_primary_tab"] = active_label
    st.session_state["_bmi_sidebar_active_page_slug"] = active_slug
    st.session_state["_bmi_sidebar_capture_enabled"] = True


def _run_child_page(script_path: Path, label: str, *, active: bool) -> None:
    previous_embedded = st.session_state.get("_bmi_embedded_page", False)
    previous_capture = st.session_state.get("_bmi_sidebar_capture_enabled", True)
    st.session_state["_bmi_embedded_page"] = True
    st.session_state["_bmi_sidebar_capture_enabled"] = active
    if active:
        st.session_state["_bmi_sidebar_primary_tab"] = label
        st.session_state["_bmi_sidebar_inner_tab"] = None
        st.session_state["_bmi_sidebar_active_page_slug"] = script_path.stem
    try:
        page_namespace = runpy.run_path(str(script_path))
        if active:
            capture_sidebar_page(
                st.session_state.get("_bmi_sidebar_active_section"),
                script_path,
                page_namespace,
                st.session_state.get("_bmi_sidebar_page_data", {}),
            )
    finally:
        if previous_embedded:
            st.session_state["_bmi_embedded_page"] = previous_embedded
        else:
            st.session_state.pop("_bmi_embedded_page", None)
        st.session_state["_bmi_sidebar_capture_enabled"] = previous_capture
