"""Single-entry dashboard shell with a dedicated Home landing page."""
from __future__ import annotations

import html
import runpy
from pathlib import Path

import streamlit as st

from app_pages.common import inject_global_styles, sidebar_brand
from app_pages.sidebar_live import capture_sidebar_page, sidebar_metrics_for_workspace

ROOT = Path(__file__).resolve().parent

st.set_page_config(
    page_title="Bundesliga Match Intelligence",
    page_icon="⚽",
    layout="wide",
    initial_sidebar_state="expanded",
)
# The embedded-page flag is only valid while a section wrapper executes one
# child page. Streamlit can rerun the entrypoint while a child is being rendered;
# clear any stale value before this run so top-level page banners never vanish.
st.session_state.pop("_bmi_embedded_page", None)
inject_global_styles()

# Keep Home as the landing page and the Executive Overview as the all-club
# management command centre. Existing work areas remain separate destinations.
NAVIGATION = {
    "🏠  Home": "analysis_pages/0_Home.py",
    "📌  Executive Overview": "analysis_pages/1_Executive_Overview.py",
    "🏆  League Explorer": "sections/league_explorer.py",
    "🎯  Predictions & Scenarios": "sections/predictions_scenarios.py",
    "⚽  Players": "sections/players_matches.py",
    "📊  Research Workbench": "sections/research_workbench.py",
}

sidebar_brand()
st.sidebar.markdown(
    '<div class="bmi-nav-label">WORKSPACE</div>',
    unsafe_allow_html=True,
)
# The sidebar information panel follows the selected top-level workspace.
# Keep this metadata local and deterministic; live metrics remain on their pages.
SIDEBAR_CONTEXT = {
    "🏠  Home": {
        "kicker": "PROJECT GUIDE",
        "title": "Start here",
        "description": "Project purpose, architecture and instructions for reproducing the environment.",
        "areas": ("Overview", "Launch", "Pipeline", "Structure", "Reproducibility"),
        "note": "Use the launch and reproducibility tabs when setting up a fresh environment.",
    },
    "📌  Executive Overview": {
        "kicker": "LEAGUE INTELLIGENCE",
        "title": "Competition briefing",
        "description": "A league-wide view of sporting performance, competitiveness and season direction.",
        "areas": ("Competition pulse", "Competitive balance", "Club & player output", "Matchday operations", "Historical context"),
        "note": "Keep observed standings separate from simulated season probabilities.",
    },
    "🏆  League Explorer": {
        "kicker": "COMPETITION WORKSPACE",
        "title": "Explore the league",
        "description": "Move between standings, club profiles, historical matches and fixture schedules.",
        "areas": ("Standings", "Clubs", "Team profiles", "Match explorer", "Fixtures"),
        "note": "Use the season selector in each view to compare like-for-like competition periods.",
    },
    "🎯  Predictions & Scenarios": {
        "kicker": "FORECAST WORKSPACE",
        "title": "Model outlook",
        "description": "Inspect match probabilities, team-strength signals and Monte Carlo season scenarios.",
        "areas": ("Match probabilities", "Expected goals", "Season simulations", "Home advantage"),
        "note": "Forecasts are model estimates, not observed results or guarantees.",
    },
    "⚽  Players": {
        "kicker": "PLAYER INTELLIGENCE",
        "title": "Squad & scoring",
        "description": "Explore player profiles, recorded scoring contributions and seasonal trends.",
        "areas": ("Player profiles", "Scoring leaders", "Club filters", "Event records"),
        "note": "Portraits are displayed only when a player identity and image source are verified.",
    },
    "📊  Research Workbench": {
        "kicker": "RESEARCH & GOVERNANCE",
        "title": "Validate the evidence",
        "description": "Review model evaluation, calibration, pipeline health and the read-only SQL workspace.",
        "areas": ("Model report card", "Data health", "ETL checks", "SQL Lab"),
        "note": "Check data coverage and model evaluation before interpreting analytical outputs.",
    },
}

COMPETITION_LABELS = {
    "BL1": "1. Bundesliga", "BL2": "2. Bundesliga",
    "bl1": "1. Bundesliga", "bl2": "2. Bundesliga",
}

def _sidebar_filter_context(section: str) -> str:
    """Return the relevant competition/season currently selected in this workspace."""
    league = None
    season = None
    if section == "🏠  Home":
        league = st.session_state.get("home_league")
        if league:
            season = st.session_state.get(f"home_season_{league}")
    elif section == "📌  Executive Overview":
        league = st.session_state.get("overview_league")
        season = st.session_state.get("overview_season")
    elif section == "🏆  League Explorer":
        for league_key, season_prefix in (
            ("v18_table_league", "v18_table_season_"),
            ("club_league", "club_season"),
            ("match_league", "match_season_"),
            ("fixture_league_v18", "fixture_season_v18_"),
        ):
            candidate = st.session_state.get(league_key)
            if candidate:
                league = candidate
                season = (
                    st.session_state.get(f"{season_prefix}{candidate}")
                    if season_prefix.endswith("_")
                    else st.session_state.get(season_prefix)
                )
                break
    elif section == "🎯  Predictions & Scenarios":
        league = (
            st.session_state.get("pred_league_v15")
            or st.session_state.get("race_league")
            or st.session_state.get("ha_league_v15")
        )
        if league:
            season = (
                st.session_state.get("race_season")
                or st.session_state.get("ha_season_v15")
            )
    elif section == "⚽  Players":
        league = st.session_state.get("player_league_v18")
        if league:
            season = st.session_state.get(f"player_season_v18_{league}")

    parts = []
    if league:
        parts.append(COMPETITION_LABELS.get(str(league), str(league)))
    if season is not None and str(season).strip():
        season_text = str(season)
        try:
            season_year = int(season_text)
            season_text = f"{season_year}/{str(season_year + 1)[-2:]}"
        except (TypeError, ValueError):
            pass
        parts.append(season_text)
    if not parts:
        return ""
    return " · ".join(parts)

def _render_sidebar_context(section: str) -> None:
    """Render a compact page-aware information panel below the workspace navigation."""
    context = SIDEBAR_CONTEXT.get(section, SIDEBAR_CONTEXT[DEFAULT_SECTION])
    areas = "".join(
        f'<span class="bmi-sidebar-chip">{html.escape(area)}</span>'
        for area in context["areas"]
    )
    filter_context = _sidebar_filter_context(section)
    filter_html = (
        '<div class="bmi-sidebar-filter"><span>SELECTED CONTEXT</span>'
        f'<strong>{html.escape(filter_context)}</strong></div>'
        if filter_context else ""
    )
    # Read the tab selection captured by the active page after it has rendered.
    # This makes the sidebar identify both the workspace tab and a nested tab.
    page_data = st.session_state.get("_bmi_sidebar_page_data", {})
    active_record = page_data.get("_active", {}) if isinstance(page_data, dict) else {}
    primary_view = active_record.get("primary_tab")
    inner_view = active_record.get("inner_tab")
    if primary_view and inner_view and primary_view != inner_view:
        current_view = f"{primary_view} · {inner_view}"
    else:
        current_view = (
            inner_view
            or primary_view
            or active_record.get("active_tab")
            or st.session_state.get("_bmi_sidebar_inner_tab")
            or st.session_state.get("_bmi_sidebar_primary_tab")
        )
    current_view_html = (
        '<div class="bmi-sidebar-filter bmi-sidebar-current-view">'
        '<span>CURRENT VIEW</span>'
        f'<strong>{html.escape(str(current_view))}</strong></div>'
        if current_view else ""
    )
    page_number = list(NAVIGATION).index(section) + 1
    live_rows = sidebar_metrics_for_workspace(section, page_data)
    live_html = "".join(
        '<div class="bmi-sidebar-live-row">'
        f'<span>{html.escape(item["label"])}</span>'
        f'<strong>{html.escape(item["value"])}</strong>'
        f'<small>{html.escape(item.get("detail", ""))}</small>'
        '</div>'
        for item in live_rows
    )
    live_block = (
        '<div class="bmi-sidebar-live">'
        '<div class="bmi-sidebar-context-label">LIVE DATA FROM THIS WORKSPACE</div>'
        f'{live_html}</div>'
        if live_rows else
        '<div class="bmi-sidebar-live-empty">Live page data will appear here when this workspace has loaded its results.</div>'
    )
    st.sidebar.markdown(
        f'<section class="bmi-sidebar-context">'
        f'<div class="bmi-sidebar-context-top"><span>{html.escape(context["kicker"])}</span>'
        f'<span>{page_number:02d} / {len(NAVIGATION):02d}</span></div>'
        f'<div class="bmi-sidebar-context-title">{html.escape(context["title"])}</div>'
        f'<div class="bmi-sidebar-context-copy">{html.escape(context["description"])}</div>'
        f'{filter_html}'
        f'{current_view_html}'
        f'{live_block}'
        f'<div class="bmi-sidebar-context-label">INSIDE THIS WORKSPACE</div>'
        f'<div class="bmi-sidebar-context-chips">{areas}</div>'
        f'<div class="bmi-sidebar-context-note"><strong>QUICK NOTE</strong>'
        f'{html.escape(context["note"])}</div>'
        f'</section>',
        unsafe_allow_html=True,
    )

def _set_active_navigation(section: str) -> None:
    """Persist the selected main section without rendering radio markers."""
    st.session_state["bmi_main_navigation"] = section


DEFAULT_SECTION = "🏠  Home"
if st.session_state.get("bmi_main_navigation") not in NAVIGATION:
    st.session_state["bmi_main_navigation"] = DEFAULT_SECTION
selected = st.session_state["bmi_main_navigation"]

for nav_index, nav_label in enumerate(NAVIGATION):
    st.sidebar.button(
        nav_label,
        key=f"bmi_main_navigation_button_{nav_index}",
        type="primary" if nav_label == selected else "secondary",
        use_container_width=True,
        on_click=_set_active_navigation,
        args=(nav_label,),
    )

selected = st.session_state["bmi_main_navigation"]
# A fresh capture is created on every rerun. Section wrappers add each child
# page's already-computed values to this dictionary before the sidebar renders.
st.session_state["_bmi_sidebar_active_section"] = selected
st.session_state["_bmi_sidebar_page_data"] = {}
script_path = (ROOT / NAVIGATION[selected]).resolve()
if ROOT.resolve() not in script_path.parents:
    st.error("The selected dashboard section is outside the project directory.")
else:
    try:
        page_namespace = runpy.run_path(str(script_path))
        capture_sidebar_page(
            selected, script_path, page_namespace,
            st.session_state["_bmi_sidebar_page_data"],
        )
    finally:
        # Render after page execution so the panel reads the current run's filters
        # and calculated values, never a stale copy from the previous workspace.
        _render_sidebar_context(selected)
        # Do not let an interrupted embedded render hide headers on the next run.
        st.session_state.pop("_bmi_embedded_page", None)
