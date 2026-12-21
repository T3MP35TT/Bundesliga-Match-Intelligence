"""Reliable, explicit match-row actions for Streamlit match tables.

Streamlit dataframe selection renders small checkbox controls and requires a
specific click target. This component uses a clear Open button on each visible
fixture row so that one action always opens the selected match centre.
"""
from __future__ import annotations

from math import ceil
from typing import Sequence

import pandas as pd
import streamlit as st


def render_match_selector(
    frame: pd.DataFrame,
    *,
    state_key: str,
    key_prefix: str,
    columns: Sequence[tuple[str, str, float]],
    id_column: str = "Match ID",
    page_size: int = 12,
) -> int | None:
    """Render a paginated, table-like fixture list with explicit Open actions.

    ``columns`` contains (display label, dataframe column, relative width).
    The match ID is retained in session state, rather than a row index, so
    pagination and filtering cannot accidentally open a different fixture.
    """
    if frame.empty:
        st.info("No fixtures are available for the current filters.")
        st.session_state.pop(state_key, None)
        return None
    if id_column not in frame.columns:
        raise KeyError(f"Match selector requires an {id_column!r} column")

    ids = set(pd.to_numeric(frame[id_column], errors="coerce").dropna().astype(int).tolist())
    selected = st.session_state.get(state_key)
    if selected is not None and int(selected) not in ids:
        st.session_state.pop(state_key, None)
        selected = None

    safe_size = max(1, int(page_size))
    page_key = f"{key_prefix}_page"
    page_count = max(1, ceil(len(frame) / safe_size))
    current_page = int(st.session_state.get(page_key, 0) or 0)
    current_page = min(max(current_page, 0), page_count - 1)
    st.session_state[page_key] = current_page

    st.caption("Choose **Open** on a fixture to view its match centre. Use the page controls to browse more fixtures.")
    nav_left, nav_label, nav_right = st.columns([1, 2, 1])
    with nav_left:
        if st.button("← Previous", key=f"{key_prefix}_previous", disabled=current_page <= 0, use_container_width=True):
            st.session_state[page_key] = current_page - 1
            st.rerun()
    with nav_label:
        first = current_page * safe_size + 1
        last = min(len(frame), (current_page + 1) * safe_size)
        st.markdown(
            f"<div style='text-align:center;padding:.45rem 0;color:#566579'>Showing <b>{first:,}–{last:,}</b> of <b>{len(frame):,}</b> fixtures · Page <b>{current_page + 1}</b> of <b>{page_count}</b></div>",
            unsafe_allow_html=True,
        )
    with nav_right:
        if st.button("Next →", key=f"{key_prefix}_next", disabled=current_page >= page_count - 1, use_container_width=True):
            st.session_state[page_key] = current_page + 1
            st.rerun()

    weights = [max(0.35, float(width)) for _, _, width in columns] + [0.72]
    with st.container(border=True):
        header_cells = st.columns(weights)
        for cell, (label, _column, _width) in zip(header_cells, columns):
            with cell:
                st.caption(f"**{label}**")
        with header_cells[-1]:
            st.caption("**Action**")

        start = current_page * safe_size
        visible = frame.iloc[start : start + safe_size]
        for _row_index, source_row in visible.iterrows():
            match_id = int(source_row[id_column])
            row_cells = st.columns(weights)
            for cell, (_label, column, _width) in zip(row_cells, columns):
                with cell:
                    value = source_row.get(column)
                    if value is None or pd.isna(value):
                        value = "—"
                    st.write(str(value))
            with row_cells[-1]:
                if st.button("Open", key=f"{key_prefix}_open_{match_id}", use_container_width=True, type="secondary"):
                    st.session_state[state_key] = match_id
                    st.rerun()

    current = st.session_state.get(state_key)
    return int(current) if current is not None and int(current) in ids else None
