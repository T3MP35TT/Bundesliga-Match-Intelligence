"""Official-style, date-grouped historical match explorer with match-centre actions."""
from __future__ import annotations

import html
import re

import pandas as pd
import streamlit as st

from app_pages.common import (
    available_leagues,
    available_seasons,
    metric_cards,
    page_header,
    query_df,
    require_database,
    season_label,
    section_heading,
)
from app_pages.match_centre import render_match_centre
from app_pages.page_analytics_v18 import completed_mask, fixtures_with_local_time


ARCHIVE_CSS = """
<style>
.bmi-md-hero{background:linear-gradient(115deg,#06141f 0%,#0d2637 58%,#123a3c 100%);color:#fff;border-radius:16px;padding:1.15rem 1.4rem;margin:.2rem 0 .9rem;display:flex;align-items:center;justify-content:space-between;gap:1rem}
.bmi-md-kicker{font-size:.65rem;letter-spacing:.19em;color:#a9bdca;font-weight:850;text-transform:uppercase}
.bmi-md-number{font-size:2rem;font-weight:950;line-height:1.1;margin-top:.25rem;letter-spacing:-.04em}
.bmi-md-season{font-size:.82rem;color:#c6d4dd;margin-top:.3rem}
.bmi-md-hero-mark{font-size:1.55rem;font-weight:950;color:#d71920;background:#fff;border-radius:12px;padding:.6rem .85rem;box-shadow:0 7px 20px #0004;min-width:3.1rem;text-align:center}
.bmi-md-date{display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid #dfe5ec;padding:.8rem .25rem .5rem;margin:.55rem 0 .2rem}
.bmi-md-date strong{font-size:.9rem;color:#16263a;letter-spacing:.04em;text-transform:uppercase}
.bmi-md-date span{font-size:.76rem;color:#758398;font-weight:700}
.bmi-md-team{flex:1;min-width:0;display:flex;align-items:center;gap:.5rem;color:#182b41;font-weight:780;font-size:.82rem;min-height:48px}
.bmi-md-team.away{justify-content:flex-start}
.bmi-md-team.home{justify-content:flex-end;text-align:right}
.bmi-md-crest{width:32px;height:32px;flex:0 0 32px;object-fit:contain}
.bmi-md-fallback{width:30px;height:30px;flex:0 0 30px;border-radius:50%;background:#edf1f5;color:#34465d;display:inline-flex;align-items:center;justify-content:center;font-size:.6rem;font-weight:900}
.bmi-md-name{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.bmi-md-tla{display:inline-flex;align-items:center;justify-content:center;min-width:38px;height:31px;padding:0 .32rem;background:#10263a;color:#fff;font-size:.62rem;font-weight:900;letter-spacing:.02em;border-radius:5px}
.bmi-md-kickoff{color:#4e5f73;font-size:.76rem;font-weight:850;font-variant-numeric:tabular-nums}
.bmi-md-score{color:#17283d;font-size:1rem;font-weight:950;white-space:nowrap;text-align:center}
.bmi-md-score.scheduled{font-size:.67rem;color:#9aa5b3;letter-spacing:.12em}
.bmi-md-status{text-align:center;color:#738198;font-size:.61rem;font-weight:800;text-transform:uppercase;margin-top:.12rem}
.bmi-md-status.finished{color:#168155}
.bmi-md-status.upcoming{color:#9b6d16}
.bmi-md-open-hint{color:#6d7b8e;font-size:.72rem;margin:.1rem .25rem .35rem}
@media(max-width:900px){.bmi-md-team{font-size:.74rem}.bmi-md-tla{display:none}}
@media(max-width:620px){.bmi-md-name{white-space:normal;line-height:1.15}.bmi-md-crest{width:26px;height:26px;flex-basis:26px}.bmi-md-team{gap:.25rem;font-size:.7rem}.bmi-md-kickoff{font-size:.68rem}.bmi-md-score{font-size:.88rem}}
</style>
"""


def _clean_text(value: object, fallback: str = "") -> str:
    if value is None or pd.isna(value):
        return fallback
    text = str(value).strip()
    return text if text else fallback


def _https(url: object) -> str | None:
    value = _clean_text(url)
    return value if value.startswith("https://") else None


def _first_text(*values: object, fallback: str = "") -> str:
    for value in values:
        candidate = _clean_text(value)
        if candidate:
            return candidate
    return fallback


def _team_markup(name: object, tla: object, icon_url: object, home: bool) -> str:
    team_name = html.escape(_clean_text(name, "Unknown club"))
    abbrev = html.escape(_clean_text(tla, "FC").upper()[:4])
    logo = _https(icon_url)
    crest = (
        f'<img class="bmi-md-crest" src="{html.escape(logo, quote=True)}" alt="">'
        if logo else f'<span class="bmi-md-fallback">{abbrev}</span>'
    )
    code = f'<span class="bmi-md-tla">{abbrev}</span>'
    if home:
        return f'<div class="bmi-md-team home"><span class="bmi-md-name">{team_name}</span>{code}{crest}</div>'
    return f'<div class="bmi-md-team away">{crest}{code}<span class="bmi-md-name">{team_name}</span></div>'


def _score_text(match: object) -> tuple[str, bool]:
    finished_flag = bool(match.is_finished) if pd.notna(match.is_finished) else False
    finished = finished_flag and pd.notna(match.home_goals_ft) and pd.notna(match.away_goals_ft)
    if finished:
        return f"{int(match.home_goals_ft)} – {int(match.away_goals_ft)}", True
    return "VS", False


page_header("Historical Match Explorer", "Search the match archive by club, matchday and result, then open individual match centres.", "MATCH ARCHIVE")
st.markdown(ARCHIVE_CSS, unsafe_allow_html=True)

if require_database():
    leagues = available_leagues()
    if leagues.empty:
        st.info("No competitions are loaded yet.")
    else:
        league_names = leagues.set_index("league_shortcut").league_name.to_dict()
        with st.container(border=True):
            c1, c2 = st.columns([1.15, 1.05])
            league = c1.selectbox(
                "Competition", leagues.league_shortcut.tolist(),
                format_func=lambda value: league_names[value], key="match_league",
            )
            seasons = available_seasons(league)
            season = c2.selectbox(
                "Season", seasons, format_func=season_label, key=f"match_season_{league}",
            ) if seasons else None

        if season is not None:
            matches = query_df(
                """SELECT m.match_id,m.kickoff_utc,m.matchday,
                    COALESCE(NULLIF(m.group_name,''),g.group_name) group_name,
                    m.home_team_id,m.away_team_id,
                    h.team_name home_team,h.short_name home_short,h.tla home_tla,h.icon_url home_icon,
                    a.team_name away_team,a.short_name away_short,a.tla away_tla,a.icon_url away_icon,
                    m.home_goals_ft,m.away_goals_ft,m.is_finished,v.stadium,
                    COALESCE(ge.recorded_goal_events,0)::int recorded_goal_events,
                    COALESCE(rs.result_stage_count,0)::int result_stage_count
                FROM fact_match m
                JOIN dim_team h ON h.team_id=m.home_team_id
                JOIN dim_team a ON a.team_id=m.away_team_id
                LEFT JOIN dim_venue v USING(venue_id)
                LEFT JOIN ref_available_group g ON g.league_shortcut=m.league_shortcut
                  AND g.season_start_year=m.season_start_year AND g.group_order_id=m.matchday
                LEFT JOIN LATERAL (
                    SELECT COUNT(*)::int recorded_goal_events
                    FROM fact_goal x WHERE x.match_id=m.match_id
                ) ge ON TRUE
                LEFT JOIN LATERAL (
                    SELECT COUNT(*)::int result_stage_count
                    FROM fact_match_result r WHERE r.match_id=m.match_id
                ) rs ON TRUE
                WHERE m.league_shortcut=:league AND m.season_start_year=:season
                ORDER BY m.kickoff_utc,m.match_id""",
                {"league": league, "season": season},
            )

            if matches.empty:
                st.info("No fixtures are loaded for this competition and season.")
            else:
                matches = matches.copy()
                matches["home_goals_ft"] = pd.to_numeric(matches.home_goals_ft, errors="coerce")
                matches["away_goals_ft"] = pd.to_numeric(matches.away_goals_ft, errors="coerce")
                matches["matchday_num"] = pd.to_numeric(matches.matchday, errors="coerce")
                complete = completed_mask(matches)
                matches["total_goals"] = (matches.home_goals_ft + matches.away_goals_ft).where(complete)
                matches["outcome"] = "Not completed"
                matches.loc[complete & (matches.home_goals_ft > matches.away_goals_ft), "outcome"] = "Home win"
                matches.loc[complete & (matches.home_goals_ft == matches.away_goals_ft), "outcome"] = "Draw"
                matches.loc[complete & (matches.home_goals_ft < matches.away_goals_ft), "outcome"] = "Away win"
                matches = fixtures_with_local_time(matches, "Asia/Kolkata")

                club_labels: dict[int, str] = {}
                for club_id, club_name in zip(matches.home_team_id, matches.home_team):
                    if pd.notna(club_id):
                        club_labels[int(club_id)] = str(club_name)
                for club_id, club_name in zip(matches.away_team_id, matches.away_team):
                    if pd.notna(club_id):
                        club_labels[int(club_id)] = str(club_name)
                team_options = [None] + sorted(club_labels, key=lambda value: club_labels[value].casefold())
                matchday_values = sorted(matches.matchday_num.dropna().astype(int).unique().tolist())

                with st.container(border=True):
                    f1, f2, f3 = st.columns([1.1, 1.15, 1.35])
                    team = f1.selectbox(
                        "Club", team_options,
                        format_func=lambda value: "All clubs" if value is None else club_labels.get(int(value), str(value)),
                        key=f"match_team_{league}_{season}",
                    )
                    matchday = f2.selectbox(
                        "Matchday", [None] + matchday_values,
                        format_func=lambda value: "All matchdays" if value is None else f"Matchday {int(value)}",
                        key=f"match_day_filter_{league}_{season}",
                    )
                    result_filter = f3.selectbox(
                        "Result", ["All results", "Home win", "Draw", "Away win", "Not completed"],
                        key=f"match_result_filter_{league}_{season}",
                    )
                    search = st.text_input(
                        "Search teams", placeholder="Type a club name", key=f"match_search_{league}_{season}",
                    )

                filtered = matches.copy()
                if team is not None:
                    filtered = filtered.loc[
                        filtered.home_team_id.eq(int(team)) | filtered.away_team_id.eq(int(team))
                    ]
                if matchday is not None:
                    filtered = filtered.loc[filtered.matchday_num.eq(int(matchday))]
                if result_filter != "All results":
                    filtered = filtered.loc[filtered.outcome.eq(result_filter)]
                if search.strip():
                    needle = search.strip().casefold()
                    home_match = filtered.home_team.fillna("").astype(str).str.casefold().str.contains(needle, na=False, regex=False)
                    away_match = filtered.away_team.fillna("").astype(str).str.casefold().str.contains(needle, na=False, regex=False)
                    filtered = filtered.loc[home_match | away_match]
                filtered = filtered.sort_values(["kickoff_local", "match_id"], na_position="last").reset_index(drop=True)

                if filtered.empty:
                    metric_cards([
                        ("Fixtures in view", "0", season_label(season)),
                        ("Completed", "0", "With full-time scores"),
                        ("Goals in view", "0", "From full-time scores"),
                        ("Goal events", "0", "Recorded provider events"),
                    ])
                    st.info("No fixtures match the current club, matchday and result filters.")
                    st.session_state.pop("match_archive_selected_id", None)
                else:
                    filtered_complete = completed_mask(filtered)
                    completed_count = int(filtered_complete.sum())
                    goals_count = int(filtered.loc[filtered_complete, "total_goals"].sum())
                    event_count = int(pd.to_numeric(filtered.recorded_goal_events, errors="coerce").fillna(0).sum())
                    upcoming_count = int((~filtered_complete).sum())
                    metric_cards([
                        ("Fixtures in view", f"{len(filtered):,}", season_label(season)),
                        ("Completed", f"{completed_count:,}", f"{upcoming_count:,} not completed"),
                        ("Goals in view", f"{goals_count:,}", "From full-time scores"),
                        ("Goal events", f"{event_count:,}", "Recorded provider event rows"),
                    ])

                    st.markdown(
                        f'<div class="bmi-md-hero"><div><div class="bmi-md-kicker">{html.escape(str(league_names[league]).upper())} · {html.escape(season_label(season))}</div>'
                        f'<div class="bmi-md-number">MATCH ARCHIVE</div>'
                        f'<div class="bmi-md-season">Kick-off times shown in India Standard Time · {len(filtered):,} fixtures in view</div></div>'
                        f'<div class="bmi-md-hero-mark">{len(filtered):,}</div></div>',
                        unsafe_allow_html=True,
                    )

                    section_heading("Match archive", "Browse fixtures in date order. Select Open to load the full match centre below.")
                    state_key = "match_archive_selected_id"
                    filtered_ids = set(filtered.match_id.astype(int).tolist())
                    current_selected = st.session_state.get(state_key)
                    if current_selected is not None and int(current_selected) not in filtered_ids:
                        st.session_state.pop(state_key, None)
                        current_selected = None

                    search_key = re.sub(r"[^a-z0-9]+", "_", search.strip().casefold()).strip("_")[:24] or "none"
                    page_key = f"match_archive_page_v19_2_{league}_{season}_{team or 'all'}_{matchday or 'all'}_{result_filter.replace(' ', '_')}_{search_key}"
                    page_size = 12
                    page_count = max(1, (len(filtered) + page_size - 1) // page_size)
                    current_page = min(max(int(st.session_state.get(page_key, 0) or 0), 0), page_count - 1)
                    st.session_state[page_key] = current_page
                    nav_left, nav_label, nav_right = st.columns([1, 2, 1])
                    with nav_left:
                        if st.button("← Previous", key=f"{page_key}_previous", disabled=current_page <= 0, use_container_width=True):
                            st.session_state[page_key] = current_page - 1
                            st.rerun()
                    with nav_label:
                        first = current_page * page_size + 1
                        last = min(len(filtered), (current_page + 1) * page_size)
                        st.markdown(
                            f"<div style='text-align:center;padding:.45rem 0;color:#566579'>Showing <b>{first:,}–{last:,}</b> of <b>{len(filtered):,}</b> fixtures · Page <b>{current_page + 1}</b> of <b>{page_count}</b></div>",
                            unsafe_allow_html=True,
                        )
                    with nav_right:
                        if st.button("Next →", key=f"{page_key}_next", disabled=current_page >= page_count - 1, use_container_width=True):
                            st.session_state[page_key] = current_page + 1
                            st.rerun()

                    visible = filtered.iloc[current_page * page_size:(current_page + 1) * page_size].copy()
                    visible_groups = visible.groupby(
                        ["local_date", "local_day", "local_date_label"], dropna=False, sort=True,
                    )
                    for (date_key, weekday, date_label), day_fixtures in visible_groups:
                        if pd.isna(date_key):
                            date_heading = "DATE TO BE CONFIRMED"
                            date_sub = "Kick-off time not supplied"
                        else:
                            date_heading = str(weekday or "FIXTURES").upper()
                            date_sub = str(date_label)
                        st.markdown(
                            f'<div class="bmi-md-date"><strong>{html.escape(date_heading)}</strong><span>{html.escape(date_sub)}</span></div>',
                            unsafe_allow_html=True,
                        )
                        for match in day_fixtures.itertuples(index=False):
                            match_id = int(match.match_id)
                            is_selected = current_selected == match_id
                            score_text, finished = _score_text(match)
                            status_text = "FULL TIME" if finished else "SCHEDULED"
                            status_class = "finished" if finished else "upcoming"
                            kickoff = str(match.local_time) if pd.notna(match.local_time) else "TBC"
                            home_html = _team_markup(match.home_team, _first_text(match.home_tla, match.home_short, fallback="FC"), match.home_icon, True)
                            away_html = _team_markup(match.away_team, _first_text(match.away_tla, match.away_short, fallback="FC"), match.away_icon, False)
                            columns = st.columns([.55, 2.2, .65, 2.2, .78], vertical_alignment="center")
                            with columns[0]:
                                st.markdown(f'<div class="bmi-md-kickoff">{html.escape(kickoff)}</div>', unsafe_allow_html=True)
                            with columns[1]:
                                st.markdown(home_html, unsafe_allow_html=True)
                            with columns[2]:
                                st.markdown(
                                    f'<div class="bmi-md-score {"" if finished else "scheduled"}">{html.escape(score_text)}</div>'
                                    f'<div class="bmi-md-status {status_class}">{status_text}</div>',
                                    unsafe_allow_html=True,
                                )
                            with columns[3]:
                                st.markdown(away_html, unsafe_allow_html=True)
                            with columns[4]:
                                if st.button(
                                    "Open", key=f"match_archive_open_v19_2_{match_id}",
                                    type="primary" if is_selected else "secondary", use_container_width=True,
                                ):
                                    st.session_state[state_key] = match_id
                                    st.rerun()
                            if is_selected:
                                st.markdown('<div class="bmi-md-open-hint">Selected match · match centre loaded below</div>', unsafe_allow_html=True)

                    current_selected = st.session_state.get(state_key)
                    if current_selected is not None and int(current_selected) in filtered_ids:
                        st.divider()
                        left, right = st.columns([1, 5])
                        with left:
                            if st.button("Close match centre", key="match_archive_close_v19_2"):
                                st.session_state.pop(state_key, None)
                                st.rerun()
                        with right:
                            section_heading("Selected match")
                        render_match_centre(
                            int(current_selected), key_prefix=f"match_archive_v19_2_{int(current_selected)}",
                        )

                    st.caption("Source: OpenLigaDB fixture and result records. Team crests are the image URLs stored with the club records; goal-event totals are shown separately from full-time scores.")
