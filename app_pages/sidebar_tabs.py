"""State-aware Streamlit tabs that publish the current view to the sidebar.

Streamlit's tab selection is frontend-only by default.  Adding a widget key and
on_change='rerun' makes the selected label available in Session State so the
page-context sidebar can follow both workspace tabs and nested analysis tabs.
"""
from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

import streamlit as st


def capture_tab_selection(
    key: str,
    labels: Sequence[str],
    *,
    scope: Literal["section", "inner"] = "inner",
) -> str:
    """Publish a keyed st.tabs selection without changing page calculations.

    The caller creates the visual tabs with ``st.tabs(..., key=key,
    on_change='rerun')`` and calls this immediately afterwards.  Inactive
    section bodies still render for compatibility, but they must not overwrite
    the active sidebar context.
    """
    options = tuple(str(label) for label in labels)
    if not options:
        raise ValueError("At least one tab label is required")

    selected = st.session_state.get(key)
    if selected not in options:
        selected = options[0]

    if st.session_state.get("_bmi_sidebar_capture_enabled", True):
        if scope == "section":
            st.session_state["_bmi_sidebar_primary_tab"] = selected
            st.session_state["_bmi_sidebar_inner_tab"] = None
            st.session_state["_bmi_sidebar_tab_group"] = key
        else:
            st.session_state["_bmi_sidebar_inner_tab"] = selected
            st.session_state["_bmi_sidebar_tab_group"] = key

    return selected
