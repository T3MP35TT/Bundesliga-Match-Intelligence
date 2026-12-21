"""Official-style, date-grouped Bundesliga matchday and fixture centre."""
from __future__ import annotations

import html

import pandas as pd
import streamlit as st

from app_pages.common import (
    available_leagues, available_seasons, metric_cards, page_header,
    query_df, require_database, season_label, section_heading,
)
from app_pages.match_centre import render_match_centre
from app_pages.page_analytics_v18 import completed_mask, default_fixture_matchday, fixtures_with_local_time


FIXTURE_CSS = """
<style>
.bmi-md-hero{background:linear-gradient(115deg,#06141f 0%,#0d2637 58%,#123a3c 100%);color:#fff;border-radius:16px;padding:1.25rem 1.45rem;margin:.2rem 0 .9rem;display:flex;align-items:center;justify-content:space-between;gap:1rem}
.bmi-md-kicker{font-size:.65rem;letter-spacing:.19em;color:#a9bdca;font-weight:850;text-transform:uppercase}
.bmi-md-number{font-size:2.2rem;font-weight:950;line-height:1;margin-top:.25rem;letter-spacing:-.04em}
.bmi-md-season{font-size:.88rem;color:#c6d4dd;margin-top:.3rem}
.bmi-md-hero-mark{font-size:2.3rem;font-weight:950;color:#d71920;background:#fff;border-radius:12px;padding:.55rem .85rem;box-shadow:0 7px 20px #0004}
.bmi-md-date{display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid #dfe5ec;padding:.85rem .25rem .5rem;margin:.5rem 0 .25rem}
.bmi-md-date strong{font-size:.94rem;color:#16263a;letter-spacing:.04em;text-transform:uppercase}
.bmi-md-date span{font-size:.78rem;color:#758398;font-weight:700}
.bmi-md-fixture{display:flex;align-items:center;gap:.55rem;min-height:72px;padding:.55rem .55rem;border-bottom:1px solid #e7ebf0;background:#fff;transition:background .15s ease}
.bmi-md-fixture:hover{background:#f6f8fb}
.bmi-md-kickoff{flex:0 0 62px;color:#4e5f73;font-size:.78rem;font-weight:850;font-variant-numeric:tabular-nums}
.bmi-md-team{flex:1;min-width:0;display:flex;align-items:center;gap:.55rem;color:#182b41;font-weight:780;font-size:.84rem}
.bmi-md-team.away{justify-content:flex-start}
.bmi-md-team.home{justify-content:flex-end;text-align:right}
.bmi-md-crest{width:34px;height:34px;flex:0 0 34px;object-fit:contain}
.bmi-md-fallback{width:32px;height:32px;flex:0 0 32px;border-radius:50%;background:#edf1f5;color:#34465d;display:inline-flex;align-items:center;justify-content:center;font-size:.63rem;font-weight:900}
.bmi-md-name{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.bmi-md-tla{display:inline-flex;align-items:center;justify-content:center;min-width:39px;height:34px;padding:0 .35rem;background:#10263a;color:#fff;font-size:.64rem;font-weight:900;letter-spacing:.02em;border-radius:5px}
.bmi-md-score{flex:0 0 95px;text-align:center;color:#17283d;font-size:1.02rem;font-weight:950;white-space:nowrap}
.bmi-md-score.scheduled{font-size:.67rem;color:#9aa5b3;letter-spacing:.12em}
.bmi-md-status{flex:0 0 66px;text-align:right;color:#738198;font-size:.65rem;font-weight:800;text-transform:uppercase}
.bmi-md-status.finished{color:#168155}
.bmi-md-status.upcoming{color:#9b6d16}
.bmi-md-open-hint{color:#6d7b8e;font-size:.74rem;margin:.35rem .2rem .2rem}
.bmi-md-stages{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;color:#5e6e82;font-size:.56rem;font-weight:850;letter-spacing:.06em;text-transform:uppercase;white-space:nowrap}
.bmi-md-stages strong{font-size:.82rem;color:#263b52;letter-spacing:0}
.bmi-md-stages.empty strong{color:#a0aab7}
@media(max-width:900px){.bmi-md-stages{display:none}}
.bmi-md-selected{border-left:3px solid #d71920!important;background:#fff8f8!important}
@media(max-width:900px){.bmi-md-team{font-size:.75rem}.bmi-md-score{flex-basis:70px}.bmi-md-kickoff{flex-basis:50px}.bmi-md-tla{display:none}.bmi-md-status{display:none}}
@media(max-width:620px){.bmi-md-name{white-space:normal;line-height:1.15}.bmi-md-fixture{gap:.25rem;padding:.55rem .15rem}.bmi-md-crest{width:27px;height:27px;flex-basis:27px}.bmi-md-kickoff{flex-basis:43px;font-size:.7rem}.bmi-md-score{flex-basis:58px;font-size:.9rem}}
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
    team_name = html.escape(_first_text(name, fallback="Unknown club"))
    abbrev = html.escape(_first_text(tla, fallback="FC").upper()[:4])
    logo = _https(icon_url)
    crest = (
        f'<img class="bmi-md-crest" src="{html.escape(logo, quote=True)}" alt="">'
        if logo else f'<span class="bmi-md-fallback">{abbrev}</span>'
    )
    code = f'<span class="bmi-md-tla">{abbrev}</span>'
    if home:
        return f'<div class="bmi-md-team home"><span class="bmi-md-name">{team_name}</span>{code}{crest}</div>'
    return f'<div class="bmi-md-team away">{crest}{code}<span class="bmi-md-name">{team_name}</span></div>'


page_header("Bundesliga Matchday", "Follow each matchday with kickoff times, fixture status, completed scores and match-centre details.", "FIXTURES & RESULTS")
st.markdown(FIXTURE_CSS, unsafe_allow_html=True)

if require_database():
    leagues = available_leagues()
    if leagues.empty:
        st.info("No competitions are loaded yet.")
    else:
        league_names = leagues.set_index("league_shortcut").league_name.to_dict()
        with st.container(border=True):
            c1, c2, c3 = st.columns([1.15, 1.05, 1.2])
            league = c1.selectbox(
                "Competition", leagues.league_shortcut.tolist(),
                format_func=lambda value: league_names[value], key="fixture_league_v18",
            )
            seasons = available_seasons(league)
            season = c2.selectbox(
                "Season", seasons, index=0, format_func=season_label, key=f"fixture_season_v18_{league}",
            ) if seasons else None

        if season is not None:
            all_fixtures = query_df(
                """SELECT m.match_id,m.kickoff_utc,m.matchday,COALESCE(ag.group_name,m.group_name) group_name,
                    m.home_goals_ft,m.away_goals_ft,m.is_finished,m.last_update_utc,
                    m.home_team_id,m.away_team_id,
                    h.team_name home_team,h.short_name home_short,h.tla home_tla,h.icon_url home_icon,
                    a.team_name away_team,a.short_name away_short,a.tla away_tla,a.icon_url away_icon,
                    COALESCE(ge.recorded_goal_events,0)::int recorded_goal_events,
                    COALESCE(rs.result_stage_count,0)::int AS "result_stage_count"
                FROM fact_match m
                JOIN dim_team h ON h.team_id=m.home_team_id
                JOIN dim_team a ON a.team_id=m.away_team_id
                LEFT JOIN ref_available_group ag
                    ON ag.league_shortcut=m.league_shortcut
                    AND ag.season_start_year=m.season_start_year
                    AND ag.group_order_id=m.matchday
                LEFT JOIN LATERAL (
                    SELECT COUNT(*)::int recorded_goal_events FROM fact_goal x WHERE x.match_id=m.match_id
                ) ge ON TRUE
                LEFT JOIN LATERAL (
                    SELECT COUNT(*)::int result_stage_count FROM fact_match_result mr WHERE mr.match_id=m.match_id
                ) rs ON TRUE
                WHERE m.league_shortcut=:league AND m.season_start_year=:season
                ORDER BY m.kickoff_utc,m.match_id""",
                {"league": league, "season": season},
            )
            if all_fixtures.empty:
                st.info("No fixtures are loaded for this season yet.")
            else:
                all_fixtures = fixtures_with_local_time(all_fixtures, "Asia/Kolkata")
                matchday_values = sorted(int(value) for value in all_fixtures.matchday.dropna().unique())
                default_day = default_fixture_matchday(all_fixtures)
                team_rows = query_df(
                    """SELECT DISTINCT team_id,team_name FROM (
                        SELECT m.home_team_id team_id,h.team_name FROM fact_match m JOIN dim_team h ON h.team_id=m.home_team_id
                        WHERE m.league_shortcut=:league AND m.season_start_year=:season
                        UNION
                        SELECT m.away_team_id team_id,a.team_name FROM fact_match m JOIN dim_team a ON a.team_id=m.away_team_id
                        WHERE m.league_shortcut=:league AND m.season_start_year=:season
                    ) clubs ORDER BY team_name""",
                    {"league": league, "season": season},
                )
                team_names = {int(row.team_id): str(row.team_name) for row in team_rows.itertuples(index=False)}
                with st.container(border=True):
                    f1, f2, f3 = st.columns([1.1, 1.15, 1.35])
                    selected_day = f1.selectbox(
                        "Matchday", matchday_values,
                        index=matchday_values.index(default_day) if default_day in matchday_values else max(0, len(matchday_values)-1),
                        format_func=lambda value: f"Matchday {int(value)}",
                        key=f"fixture_matchday_v18_{league}_{season}",
                    )
                    selected_team = f2.selectbox(
                        "Club", [None] + list(team_names),
                        format_func=lambda value: "All clubs" if value is None else team_names.get(int(value), str(value)),
                        key=f"fixture_team_v18_{league}_{season}_{selected_day}",
                    )
                    status_filter = f3.selectbox(
                        "Status", ["All fixtures", "Upcoming", "Completed"],
                        key=f"fixture_status_v18_{league}_{season}_{selected_day}",
                    )

                selected = all_fixtures.loc[all_fixtures.matchday.eq(selected_day)].copy()
                if selected_team is not None:
                    selected = selected.loc[
                        selected.home_team_id.eq(int(selected_team)) | selected.away_team_id.eq(int(selected_team))
                    ]
                if status_filter == "Upcoming":
                    selected = selected.loc[~selected.is_finished.fillna(False)]
                elif status_filter == "Completed":
                    selected = selected.loc[selected.is_finished.fillna(False)]
                selected = selected.sort_values(["kickoff_local", "match_id"], na_position="last").reset_index(drop=True)

                total_round = all_fixtures.loc[all_fixtures.matchday.eq(selected_day)]
                round_completed = total_round.loc[completed_mask(total_round)]
                round_scored = round_completed.dropna(subset=["home_goals_ft", "away_goals_ft"])
                round_goals = int((round_scored.home_goals_ft + round_scored.away_goals_ft).sum()) if not round_scored.empty else 0
                upcoming_count = int((~total_round.is_finished.fillna(False)).sum())
                metric_cards([
                    ("Fixtures", f"{len(total_round):,}", f"Matchday {selected_day}"),
                    ("Completed", f"{len(round_completed):,}", f"{upcoming_count:,} upcoming"),
                    ("Goals", f"{round_goals:,}", "From available full-time scores"),
                    ("Goal events", f"{int(total_round.recorded_goal_events.sum()):,}",
                     f"Event rows · {int(total_round.result_stage_count.sum()):,} result stages"),
                ])

                st.markdown(
                    f'<div class="bmi-md-hero"><div><div class="bmi-md-kicker">1. BUNDESLIGA · {html.escape(season_label(season))}</div>'
                    f'<div class="bmi-md-number">MATCHDAY {int(selected_day)}</div>'
                    f'<div class="bmi-md-season">Kick-off times shown in India Standard Time · {len(total_round):,} fixtures</div></div>'
                    f'<div class="bmi-md-hero-mark">{int(selected_day):02d}</div></div>',
                    unsafe_allow_html=True,
                )
                if selected.empty:
                    st.info("No fixtures match the current club and status filters.")
                else:
                    selected_ids = set(selected.match_id.astype(int))
                    state_key = "fixture_selected_match_id"
                    current_selected = st.session_state.get(state_key)
                    if current_selected is not None and int(current_selected) not in selected_ids:
                        st.session_state.pop(state_key, None)
                        current_selected = None
                    selected_groups = selected.groupby(["local_date", "local_day", "local_date_label"], dropna=False, sort=True)
                    for (date_key, weekday, date_label), day_fixtures in selected_groups:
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
                            finished = bool(match.is_finished) and pd.notna(match.home_goals_ft) and pd.notna(match.away_goals_ft)
                            score_text = f"{int(match.home_goals_ft)} – {int(match.away_goals_ft)}" if finished else "VS"
                            status_text = "FULL TIME" if finished else "SCHEDULED"
                            stage_value = int(match.result_stage_count or 0)
                            stage_column = ("Stages", "Stages", .48)
                            status_class = "finished" if finished else "upcoming"
                            kickoff = str(match.local_time) if pd.notna(match.local_time) else "TBC"
                            home_html = _team_markup(match.home_team, _first_text(match.home_tla, match.home_short, fallback="FC"), match.home_icon, True)
                            away_html = _team_markup(match.away_team, _first_text(match.away_tla, match.away_short, fallback="FC"), match.away_icon, False)
                            columns = st.columns([.55, 2.2, .65, 2.2, stage_column[2], .78], vertical_alignment="center")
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
                                stage_class = "bmi-md-stages" if stage_value else "bmi-md-stages empty"
                                st.markdown(
                                    f'<div class="{stage_class}"><span>{html.escape(stage_column[0])}</span><strong>{stage_value}</strong></div>',
                                    unsafe_allow_html=True,
                                )
                            with columns[5]:
                                if st.button("Open", key=f"fixture_open_v18_{match_id}", type="primary" if is_selected else "secondary", use_container_width=True):
                                    st.session_state[state_key] = match_id
                                    st.rerun()
                            if is_selected:
                                st.markdown('<div class="bmi-md-open-hint">Selected match · match centre loaded below</div>', unsafe_allow_html=True)

                    current_selected = st.session_state.get("fixture_selected_match_id")
                    if current_selected is not None and int(current_selected) in selected_ids:
                        st.divider()
                        left, right = st.columns([1, 5])
                        with left:
                            if st.button("Close match centre", key=f"fixture_close_v18_{int(current_selected)}"):
                                st.session_state.pop("fixture_selected_match_id", None)
                                st.rerun()
                        with right:
                            section_heading("Selected match")
                        render_match_centre(int(current_selected), key_prefix=f"fixture_v18_{int(current_selected)}")
                st.caption("Source: OpenLigaDB fixture and result records. Team crests are the image URLs supplied with the team records.")
