"""Player profiles styled like an official player stats page, using verified event data only."""
from __future__ import annotations

import html

import pandas as pd
import plotly.express as px
import streamlit as st

from app_pages.sidebar_tabs import capture_tab_selection

from app_pages.common import (
    available_leagues, available_seasons, metric_cards, page_header,
    query_df, require_database, season_label, section_heading,
)
from app_pages.api_football_player_photos import find_downloaded_player_photo
from app_pages.external_player_profiles import find_external_player_profile
from app_pages.player_event_log import build_player_match_log
from app_pages.player_roles import build_player_options, format_player_label, load_player_roles


PLAYER_CSS = """
<style>
.bmi-player-hero{position:relative;overflow:hidden;display:grid;grid-template-columns:minmax(0,1fr) 245px;min-height:255px;margin:.35rem 0 1rem;border-radius:16px;background:linear-gradient(108deg,#063e31 0%,#075b43 55%,#0b302c 100%);box-shadow:0 10px 24px rgba(9,50,42,.16);color:#fff}
.bmi-player-copy{padding:1.45rem 1.65rem;display:flex;flex-direction:column;justify-content:center;z-index:1}
.bmi-player-overline{font-size:.68rem;font-weight:900;letter-spacing:.18em;color:#a9d9c5;text-transform:uppercase}
.bmi-player-name{font-size:2.45rem;line-height:1.02;font-weight:950;letter-spacing:-.045em;color:#fff;margin:.45rem 0 .4rem}
.bmi-player-club{font-size:1rem;font-weight:780;color:#f0f7f4}
.bmi-player-meta{font-size:.8rem;color:#c6e0d5;margin-top:.45rem}
.bmi-player-tags{display:flex;gap:.4rem;flex-wrap:wrap;margin-top:.75rem}
.bmi-player-tag{display:inline-flex;border:1px solid #ffffff55;background:#ffffff15;border-radius:99px;padding:.25rem .58rem;color:#fff;font-size:.67rem;font-weight:850;letter-spacing:.04em}
.bmi-player-photo{position:relative;display:flex;align-items:flex-end;justify-content:center;overflow:hidden;min-height:255px}
.bmi-player-photo img{max-width:100%;height:245px;object-fit:contain;object-position:bottom center;filter:drop-shadow(0 5px 10px #001e18aa)}
.bmi-player-placeholder{width:150px;height:150px;border-radius:50%;background:#ffffff1c;border:1px solid #ffffff55;display:flex;align-items:center;justify-content:center;font-size:3.3rem;font-weight:950;color:#fff;margin-bottom:2.4rem}
.bmi-player-photo-credit{font-size:.67rem;color:#718096;margin:-.55rem 0 .85rem .25rem}
.bmi-player-stats-title{display:flex;align-items:center;justify-content:space-between;gap:.8rem;margin:.35rem 0 .7rem}
.bmi-player-stats-title strong{font-size:1rem;color:#182b41}
.bmi-player-source{border:1px solid #dce5ee;background:#f5f8fb;color:#53657b;padding:.65rem .85rem;border-radius:10px;font-size:.74rem;margin:.55rem 0 .85rem}
.bmi-player-bio{display:flex;gap:20px;flex-wrap:wrap;background:#f5f8fb;border:1px solid #dce5ee;border-radius:10px;padding:10px 14px;margin:.3rem 0 .85rem;color:#33465d;font-size:.76rem}
.bmi-player-bio span{display:flex;flex-direction:column;gap:2px}.bmi-player-bio b{font-size:.61rem;letter-spacing:.08em;color:#758398;text-transform:uppercase}
.bmi-player-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:9px;margin:.65rem 0 1rem}
.bmi-player-stat{background:#18212a;color:#fff;border-radius:6px;padding:11px 13px;min-height:68px;border-bottom:3px solid #008d59}
.bmi-player-stat small{display:block;color:#b8c5d0;font-size:.58rem;text-transform:uppercase;letter-spacing:.09em;font-weight:850}
.bmi-player-stat strong{display:block;font-size:1.23rem;line-height:1.2;margin-top:5px;font-weight:950}
.bmi-player-stat em{display:block;color:#b8c5d0;font-size:.62rem;font-style:normal;margin-top:3px}
@media(max-width:850px){.bmi-player-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
.bmi-player-log{background:#fff;border:1px solid #e3e9f0;border-radius:12px;padding:.3rem .6rem;margin:.4rem 0}
@media(max-width:700px){.bmi-player-hero{grid-template-columns:1fr 125px;min-height:200px}.bmi-player-name{font-size:1.7rem}.bmi-player-copy{padding:1rem}.bmi-player-photo{min-height:200px}.bmi-player-photo img{height:190px}.bmi-player-placeholder{width:90px;height:90px;font-size:2rem}}
</style>
"""


def _safe_https(value: object) -> str | None:
    if value is None or pd.isna(value):
        return None
    url = str(value).strip()
    return url if url.startswith("https://") else None


def _minute_label(value: object) -> str:
    if value is None or pd.isna(value):
        return "—"
    number = int(value)
    return f"{number}'" if number <= 90 else f"90+'"


page_header("Player Statistics", "Explore player profiles, recorded goals, scoring trends and verified role information for the selected season.", "PLAYER PROFILES & SEASON STATS")
st.markdown(PLAYER_CSS, unsafe_allow_html=True)

if require_database():
    leagues = available_leagues()
    if leagues.empty:
        st.info("No competitions are loaded yet.")
    else:
        league_names = leagues.set_index("league_shortcut").league_name.to_dict()
        with st.container(border=True):
            c1, c2, c3, c4, c5 = st.columns([1.05, .98, 1.08, 1.2, 1.55])
            league = c1.selectbox(
                "Competition", leagues.league_shortcut.tolist(),
                format_func=lambda value: league_names[value], key="player_league_v18",
            )
            seasons = available_seasons(league)
            season = c2.selectbox(
                "Season", seasons, index=0, format_func=season_label,
                key=f"player_season_v18_{league}",
            ) if seasons else None
            minimum = c3.slider("Minimum recorded goals", 1, 15, 1, key="player_min_goals_v18")

            if season is not None:
                teams = query_df(
                    """SELECT DISTINCT t.team_id,MAX(t.team_name) team_name,MAX(t.icon_url) icon_url
                    FROM dim_team t JOIN fact_match m ON t.team_id IN (m.home_team_id,m.away_team_id)
                    WHERE m.league_shortcut=:league AND m.season_start_year=:season
                    GROUP BY t.team_id ORDER BY MAX(t.team_name)""",
                    {"league": league, "season": season},
                )
                team_names = {int(row.team_id): str(row.team_name) for row in teams.itertuples(index=False)} if not teams.empty else {}
                team_options = [None] + list(team_names)
                selected_team_id = c4.selectbox(
                    "Team", team_options,
                    format_func=lambda value: "All teams" if value is None else team_names.get(int(value), str(value)),
                    key=f"player_team_v18_{league}_{season}",
                )
                scorer_players = query_df(
                    """SELECT g.scorer_id player_id,BTRIM(g.scorer_name) player_name,g.scoring_team_id team_id,
                        MAX(t.team_name) team_name,COUNT(*)::int recorded_goals
                    FROM fact_goal g JOIN fact_match m USING(match_id)
                    LEFT JOIN dim_team t ON t.team_id=g.scoring_team_id
                    WHERE m.league_shortcut=:league AND m.season_start_year=:season
                      AND NOT g.is_own_goal AND NULLIF(BTRIM(g.scorer_name),'') IS NOT NULL
                    GROUP BY g.scorer_id,BTRIM(g.scorer_name),g.scoring_team_id
                    ORDER BY COUNT(*) DESC,BTRIM(g.scorer_name)""",
                    {"league": league, "season": season},
                )
                role_players = load_player_roles(league, season)
                player_options = build_player_options(scorer_players, role_players, selected_team_id=selected_team_id)
                if not player_options.empty:
                    player_options = player_options.sort_values(
                        ["recorded_goals", "is_captain", "is_goalkeeper", "player_name"],
                        ascending=[False, False, False, True], kind="stable",
                    ).reset_index(drop=True)
                    labels = []
                    for row in player_options.itertuples(index=False):
                        label = format_player_label(
                            row.player_name, team_name=row.team_name,
                            is_captain=bool(row.is_captain), is_goalkeeper=bool(row.is_goalkeeper),
                            include_team=selected_team_id is None and bool(row.team_name),
                        )
                        if label in labels:
                            label = f"{label} · ID {row.player_id}"
                        labels.append(label)
                    player_options["_label"] = labels
                    selected_label = c5.selectbox(
                        "Player", labels,
                        key=f"player_detail_v18_{league}_{season}_{selected_team_id if selected_team_id is not None else 'all'}",
                        help="(C) captain · (G) goalkeeper; labels appear only where season roles are verified.",
                    )
                    selected_player = player_options.loc[player_options._label.eq(selected_label)].iloc[0]
                else:
                    selected_player = None
                    st.info("No recorded scorer or verified captain/goalkeeper entries are available for this selection.")
            else:
                selected_player = None
                teams = pd.DataFrame()

        if season is not None:
            if selected_player is not None:
                section_heading("Player event profile")
                selected_name = str(selected_player.player_name)
                selected_team = int(selected_player.team_id) if pd.notna(selected_player.team_id) else None
                scorer_id_value = selected_player.player_id
                scorer_id = int(scorer_id_value) if scorer_id_value is not None and pd.notna(scorer_id_value) and int(scorer_id_value) != 0 else None
                params = {
                    "league": league, "season": int(season), "scorer_id": scorer_id,
                    "player_name": selected_name, "team_id": selected_team,
                }
                profile = query_df(
                    """SELECT COUNT(*)::int recorded_goals,
                        COUNT(*) FILTER(WHERE g.is_penalty)::int penalties,
                        ROUND(100.0*COUNT(*) FILTER(WHERE g.is_penalty)/NULLIF(COUNT(*),0),1) penalty_share_pct,
                        COUNT(DISTINCT g.match_id)::int matches_with_goal,
                        MIN(g.minute)::int first_goal_minute,MAX(g.minute)::int latest_goal_minute
                    FROM fact_goal g JOIN fact_match m USING(match_id)
                    WHERE m.league_shortcut=:league AND m.season_start_year=:season AND NOT g.is_own_goal
                      AND ((CAST(:scorer_id AS INTEGER) IS NOT NULL AND g.scorer_id=CAST(:scorer_id AS INTEGER))
                           OR (CAST(:scorer_id AS INTEGER) IS NULL AND LOWER(BTRIM(g.scorer_name))=LOWER(:player_name)))
                      AND (CAST(:team_id AS INTEGER) IS NULL OR g.scoring_team_id=CAST(:team_id AS INTEGER))""",
                    params,
                )
                stats = profile.iloc[0] if not profile.empty else {}
                goals = query_df(
                    """SELECT m.match_id,m.kickoff_utc,m.matchday,h.team_name home_team,a.team_name away_team,
                        m.home_team_id,m.away_team_id,m.home_goals_ft,m.away_goals_ft,
                        g.minute,g.is_penalty,g.is_overtime,g.scoring_team_id,g.score_home_after,g.score_away_after,
                        g.event_comment
                    FROM fact_goal g JOIN fact_match m USING(match_id)
                    JOIN dim_team h ON h.team_id=m.home_team_id JOIN dim_team a ON a.team_id=m.away_team_id
                    WHERE m.league_shortcut=:league AND m.season_start_year=:season AND NOT g.is_own_goal
                      AND ((CAST(:scorer_id AS INTEGER) IS NOT NULL AND g.scorer_id=CAST(:scorer_id AS INTEGER))
                           OR (CAST(:scorer_id AS INTEGER) IS NULL AND LOWER(BTRIM(g.scorer_name))=LOWER(:player_name)))
                      AND (CAST(:team_id AS INTEGER) IS NULL OR g.scoring_team_id=CAST(:team_id AS INTEGER))
                    ORDER BY m.kickoff_utc,g.minute NULLS LAST,g.goal_id""",
                    params,
                )
                # Portraits come only from the local API-Football image cache.
                external_profile = find_external_player_profile(selected_name, league, int(season))
                team_row = teams.loc[teams.team_id.eq(selected_team)] if selected_team is not None and not teams.empty else pd.DataFrame()
                if not team_row.empty and pd.notna(team_row.iloc[0].team_name):
                    team_title = str(team_row.iloc[0].team_name)
                else:
                    team_title = str(selected_player.team_name) if pd.notna(selected_player.team_name) else "Club not identified"
                photo = find_downloaded_player_photo(selected_name, expected_team=team_title)
                display_name = (external_profile or {}).get("display_name") or (photo["full_name"] if photo else selected_name)
                team_icon = _safe_https(team_row.iloc[0].icon_url) if not team_row.empty else None
                portrait = photo.get("image_data_uri") if photo else None
                if portrait:
                    portrait_html = f'<img src="{html.escape(portrait, quote=True)}" alt="{html.escape(display_name, quote=True)}">'
                else:
                    initials = "".join(part[0] for part in display_name.split()[:2]).upper() or "FC"
                    portrait_html = f'<div class="bmi-player-placeholder">{html.escape(initials)}</div>'
                tags = []
                if bool(selected_player.is_captain):
                    tags.append("CAPTAIN")
                if bool(selected_player.is_goalkeeper):
                    tags.append("GOALKEEPER")
                if not tags:
                    tags.append("PLAYER EVENT PROFILE")
                tags_html = "".join(f'<span class="bmi-player-tag">{html.escape(tag)}</span>' for tag in tags)
                team_mark = f'<img src="{html.escape(team_icon, quote=True)}" alt="" style="width:34px;height:34px;object-fit:contain;vertical-align:middle;margin-right:8px">' if team_icon else ""
                st.markdown(
                    f'<div class="bmi-player-hero"><div class="bmi-player-copy">'
                    f'<div class="bmi-player-overline">{html.escape(season_label(season))} · PLAYER PROFILE</div>'
                    f'<div class="bmi-player-name">{html.escape(display_name)}</div>'
                    f'<div class="bmi-player-club">{team_mark}{html.escape(team_title)}</div>'
                    f'<div class="bmi-player-meta">{html.escape(league_names[league])} · {html.escape((external_profile or {}).get("position", "Player event profile"))}</div>'
                    f'<div class="bmi-player-tags">{tags_html}</div></div>'
                    f'<div class="bmi-player-photo">{portrait_html}</div></div>',
                    unsafe_allow_html=True,
                )
                if photo:
                    st.markdown(
                        f'<div class="bmi-player-photo-credit">Photo: {html.escape(photo["credit"])} · {html.escape(photo["license"])} · '
                        f'<a href="{html.escape(photo["source_url"], quote=True)}" target="_blank">source</a> · '
                        f'<a href="{html.escape(photo["license_url"], quote=True)}" target="_blank">provider terms</a></div>',
                        unsafe_allow_html=True,
                    )
                else:
                    st.caption("No local API-Football portrait is saved for this player yet. The Docker image collector downloads up to 100 player images per UTC day into the project images/players folder. It resumes automatically on the next day. No alternate image source is substituted.")
                if external_profile:
                    bio_fields = [
                        ("Nationality", external_profile.get("nationality")),
                        ("Date of birth", external_profile.get("date_of_birth")),
                        ("Age", external_profile.get("age")),
                        ("Height", f'{external_profile.get("height_cm")} cm' if external_profile.get("height_cm") else None),
                        ("Weight", f'{external_profile.get("weight_kg")} kg' if external_profile.get("weight_kg") else None),
                        ("Shirt", external_profile.get("shirt_number")),
                    ]
                    bio_html = "".join(
                        f'<span><b>{html.escape(str(label))}</b>{html.escape(str(value))}</span>'
                        for label, value in bio_fields if value not in (None, "")
                    )
                    st.markdown(f'<div class="bmi-player-bio">{bio_html}</div>', unsafe_allow_html=True)
                    st.markdown(
                        f'<div class="bmi-player-source">Official player data snapshot · {html.escape(str(external_profile.get("captured_on", "")))} · '
                        f'<a href="{html.escape(str(external_profile.get("source_url", "")), quote=True)}" target="_blank">Open official Bundesliga profile ↗</a>. '
                        "These profile statistics are separate from OpenLigaDB event records.</div>",
                        unsafe_allow_html=True,
                    )
                    external_stats = external_profile.get("stats", {})
                    featured = [
                        ("Goals", external_stats.get("goals"), "Season total"),
                        ("Assists", external_stats.get("assists"), "Season total"),
                        ("Penalties", external_stats.get("penalties"), f'{external_stats.get("penalties_scored", "—")} scored'),
                        ("Appearances", external_stats.get("appearances"), "Season total"),
                        ("Shots on goal", external_stats.get("shots_on_goal"), "Official player profile"),
                        ("Tackles won", external_stats.get("tackles_won"), "Official player profile"),
                        ("Aerial duels won", external_stats.get("aerial_duels_won"), "Official player profile"),
                        ("Sprints", external_stats.get("sprints"), "Official player profile"),
                    ]
                    stats_html = "".join(
                        f'<div class="bmi-player-stat"><small>{html.escape(label)}</small><strong>{html.escape(str(value if value is not None else "—"))}</strong><em>{html.escape(note)}</em></div>'
                        for label, value, note in featured
                    )
                    st.markdown(f'<div class="bmi-player-grid">{stats_html}</div>', unsafe_allow_html=True)
                    detail_fields = [
                        ("Woodwork", external_stats.get("woodwork")),
                        ("Fouls", external_stats.get("fouls")),
                        ("Yellow cards", external_stats.get("yellow_cards")),
                        ("Intensive runs", external_stats.get("intensive_runs")),
                        ("Distance", f'{external_stats.get("distance_km")} km' if external_stats.get("distance_km") is not None else None),
                        ("Top speed", f'{external_stats.get("top_speed_kmh")} km/h' if external_stats.get("top_speed_kmh") is not None else None),
                        ("Crosses", external_stats.get("crosses")),
                    ]
                    details = pd.DataFrame(
                        [(label, value) for label, value in detail_fields if value is not None],
                        columns=["Metric", "Value"],
                    )
                    with st.expander("More official season metrics", expanded=False):
                        if not details.empty:
                            st.dataframe(details, use_container_width=True, hide_index=True)
                if external_profile and not goals.empty:
                    section_heading("Recorded goal events · project archive")
                if not goals.empty:
                    metric_cards([
                        ("Goals", f"{int(stats.get('recorded_goals', 0) or 0)}", "Recorded non-own-goal events"),
                        ("Penalties", f"{int(stats.get('penalties', 0) or 0)}", "Included in goal total"),
                        ("Scoring matches", f"{int(stats.get('matches_with_goal', 0) or 0)}", "Matches with at least one recorded goal"),
                        ("Penalty share", f"{float(stats.get('penalty_share_pct', 0) or 0):.1f}%", "Share of recorded goals"),
                    ])
                    player_chart_labels = ["Matchday scoring", "Goal timing", "Match log"]
                    charts = st.tabs(player_chart_labels, key="bmi_player_statistics_chart_tabs", on_change="rerun")
                    capture_tab_selection("bmi_player_statistics_chart_tabs", player_chart_labels)
                    with charts[0]:
                        md = goals.dropna(subset=["matchday"]).groupby("matchday", as_index=False).size().rename(columns={"size": "goals"})
                        if not md.empty:
                            fig = px.bar(md, x="matchday", y="goals", text="goals", labels={"matchday": "Matchday", "goals": "Goals"})
                            fig.update_traces(marker_color="#14815a", textposition="outside")
                            fig.update_layout(height=320, xaxis=dict(dtick=1), yaxis_title="Goals scored")
                            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
                        else:
                            st.info("Matchday numbers are not supplied for this player's recorded goal events.")
                    with charts[1]:
                        minutes = pd.to_numeric(goals.minute, errors="coerce").dropna()
                        if not minutes.empty:
                            bins = [-1, 15, 30, 45, 60, 75, 90, 200]
                            labels = ["01–15", "16–30", "31–45", "46–60", "61–75", "76–90", "90+ / extra"]
                            buckets = pd.cut(minutes.clip(lower=0), bins=bins, labels=labels).value_counts().reindex(labels, fill_value=0).rename_axis("Period").reset_index(name="Goals")
                            fig = px.bar(buckets, x="Period", y="Goals", text="Goals", labels={"Period": "Match period", "Goals": "Recorded goals"})
                            fig.update_traces(marker_color="#14815a", textposition="outside")
                            fig.update_layout(height=320, yaxis_title="Goals")
                            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
                        else:
                            st.info("Goal minutes are not available for this player in the selected season.")
                    with charts[2]:
                        # The warehouse returns SQL column labels in lowercase (matchday).
                        # Build a display-safe log so missing round metadata never crashes
                        # the full Player Statistics page for a newly ingested season.
                        render = build_player_match_log(goals, selected_team)
                        st.dataframe(render, use_container_width=True, hide_index=True)
                else:
                    metric_cards([
                        ("Goals", "0", "No recorded goal events"),
                        ("Penalties", "0", "No recorded penalty events"),
                        ("Scoring matches", "0", "No match with a recorded goal"),
                        ("Penalty share", "N/A", "No goal denominator"),
                    ])
                    st.info("No scoring events for this player are currently recorded in the selected season. Verified profile information, where available, is shown separately above.")
                if not external_profile:
                    st.markdown(
                        '<div class="bmi-player-source">Available source coverage: this project stores recorded goal events and goal-getter totals. '
                        'It does not currently contain verified appearances, assists, shots, sprints, distance, height or weight for this player. Those values are not estimated.</div>',
                        unsafe_allow_html=True,
                    )
                else:
                    st.markdown(
                        '<div class="bmi-player-source">The profile snapshot above comes from the linked official Bundesliga player page. '
                        'The match-by-match event log and season-wide scorer leaderboard below are calculated independently from the project database.</div>',
                        unsafe_allow_html=True,
                    )
            else:
                st.info("Choose a club and a player from the filters to open the player profile.")

            # Season-wide scorer statistics stay independent of the Team and Player filters.
            season_scorers = query_df(
                """SELECT COALESCE(NULLIF(BTRIM(g.scorer_name),''),'Unknown scorer') player_name,
                    COUNT(*)::int goals,COUNT(*) FILTER(WHERE g.is_penalty)::int penalties,
                    COUNT(DISTINCT g.match_id)::int scoring_matches,
                    ROUND(100.0*COUNT(*) FILTER(WHERE g.is_penalty)/NULLIF(COUNT(*),0),1) penalty_share
                FROM fact_goal g JOIN fact_match m USING(match_id)
                WHERE m.league_shortcut=:league AND m.season_start_year=:season
                  AND NOT g.is_own_goal AND NULLIF(BTRIM(g.scorer_name),'') IS NOT NULL
                GROUP BY COALESCE(NULLIF(BTRIM(g.scorer_name),''),'Unknown scorer')
                HAVING COUNT(*) >= :minimum
                ORDER BY goals DESC,player_name""",
                {"league": league, "season": int(season), "minimum": int(minimum)},
            )
            if not season_scorers.empty:
                total_filtered_goals = int(pd.to_numeric(season_scorers.goals, errors="coerce").fillna(0).sum())
                top_five_goals = int(pd.to_numeric(season_scorers.head(5).goals, errors="coerce").fillna(0).sum())
                top_five_share = (100.0 * top_five_goals / total_filtered_goals) if total_filtered_goals else 0.0
                section_heading("Season scorer leaderboard")
                metric_cards([
                    ("Identified scorers", f"{len(season_scorers):,}", "Current minimum-goal filter"),
                    ("Recorded goals", f"{total_filtered_goals:,}", "Non-own-goal events"),
                    ("Top-five share", f"{top_five_share:.1f}%", "Share of filtered recorded goals"),
                    ("Top scorer", str(season_scorers.iloc[0].player_name), f"{int(season_scorers.iloc[0].goals)} goals"),
                ])
                st.caption("The current minimum-goal filter applies to this leaderboard. Scorer totals are counts of recorded goal events, not per-90 rates or complete player performance statistics.")
                top = season_scorers.head(15).copy()
                left, right = st.columns([1.35, 1])
                with left:
                    fig = px.bar(top.sort_values("goals"), x="goals", y="player_name", orientation="h", text="goals",
                                 color="penalty_share", color_continuous_scale=["#b8d7c7", "#14815a"],
                                 labels={"goals": "Recorded goals", "player_name": "Player", "penalty_share": "Penalty share %"})
                    fig.update_traces(textposition="outside")
                    fig.update_layout(height=470, yaxis_title="", coloraxis_colorbar_title="Penalty %")
                    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
                with right:
                    st.dataframe(
                        season_scorers[["player_name", "goals", "penalties", "scoring_matches", "penalty_share"]]
                        .rename(columns={"player_name": "Player", "goals": "Goals", "penalties": "Pens", "scoring_matches": "Matches", "penalty_share": "Pen %"}),
                        use_container_width=True, hide_index=True, height=470,
                    )
            else:
                st.info("No scorer rows meet the selected minimum-goal threshold.")

            # Compare API goal-getter snapshots with the independently stored event stream by player ID.
            api_scorers = query_df(
                """SELECT goal_getter_id::bigint player_id,goal_getter_name,
                    goal_count::int api_reported_goals
                FROM ref_goal_getter
                WHERE league_shortcut=:league AND season_start_year=:season
                ORDER BY goal_count DESC,goal_getter_name""",
                {"league": league, "season": int(season)},
            )
            event_scorers = query_df(
                """SELECT g.scorer_id::bigint player_id,MAX(BTRIM(g.scorer_name)) player_name,
                    COUNT(*)::int event_scorers
                FROM fact_goal g JOIN fact_match m USING(match_id)
                WHERE m.league_shortcut=:league AND m.season_start_year=:season
                  AND NOT g.is_own_goal AND g.scorer_id IS NOT NULL
                GROUP BY g.scorer_id""",
                {"league": league, "season": int(season)},
            )
            if not api_scorers.empty or not event_scorers.empty:
                reconciliation = api_scorers.merge(event_scorers, on="player_id", how="outer")
                reconciliation["api_reported_goals"] = pd.to_numeric(
                    reconciliation["api_reported_goals"], errors="coerce"
                ).fillna(0).astype(int)
                reconciliation["event_scorers"] = pd.to_numeric(
                    reconciliation["event_scorers"], errors="coerce"
                ).fillna(0).astype(int)
                reconciliation["event_minus_api"] = (
                    reconciliation["event_scorers"] - reconciliation["api_reported_goals"]
                )
                reconciliation["Player"] = reconciliation["player_name"].fillna(
                    reconciliation["goal_getter_name"]
                )
                section_heading("API scorer totals vs recorded goal events")
                exact_count = int(reconciliation.event_minus_api.eq(0).sum())
                different_count = int(reconciliation.event_minus_api.ne(0).sum())
                metric_cards([
                    ("Players compared", f"{len(reconciliation):,}", "Matched by provider player ID"),
                    ("Exact count matches", f"{exact_count:,}", "API and event totals equal"),
                    ("Count differences", f"{different_count:,}", "Requires source review"),
                    ("Event goal rows", f"{int(reconciliation.event_scorers.sum()):,}", "Non-own-goal scorer IDs"),
                ])
                with st.expander("Inspect scorer source differences", expanded=False):
                    st.dataframe(
                        reconciliation[["player_id", "Player", "api_reported_goals", "event_scorers", "event_minus_api"]]
                        .sort_values(["event_minus_api", "Player"], ascending=[False, True]),
                        use_container_width=True, hide_index=True,
                    )
            else:
                section_heading("API scorer totals vs recorded goal events")
                st.caption("No provider scorer snapshot or player-linked goal events are available for this season.")
            st.caption("Role labels (C) and (G) are shown only when a season-specific reference is verified. The scorer list is not a complete squad roster.")
