"""Club directory: select a club first, then inspect its complete season profile."""
from __future__ import annotations

import html
import pandas as pd
import plotly.express as px
import streamlit as st

from app_pages.common import (
    available_leagues, available_seasons, metric_cards, page_header,
    query_df, render_chart, render_table, require_database, season_label,
    section_heading, teams_for_league,
)

page_header("Club Directory", "Explore all 18 clubs, compare their season records and open detailed team profiles.", "CLUB INTELLIGENCE")

if require_database():
    leagues = available_leagues()
    if not leagues.empty:
        names = leagues.set_index("league_shortcut").league_name.to_dict()
        with st.container(border=True):
            c1, c2 = st.columns(2)
            league = c1.selectbox(
                "Competition", leagues.league_shortcut.tolist(),
                format_func=lambda value: names[value], key="club_league",
            )
            seasons = available_seasons(league)
            season = c2.selectbox(
                "Season", seasons, format_func=season_label, key="club_season",
            ) if seasons else None

        if season is not None:
            clubs = query_df(
                """SELECT t.team_id,COALESCE(r.team_name,t.team_name) team_name,
                    COALESCE(r.short_name,t.short_name) short_name,
                    COALESCE(t.icon_url,r.team_icon_url) icon_url,
                    COALESCE(r.team_group_name,t.team_group_name) team_group_name,
                    COALESCE(r.tla,t.tla) tla,COALESCE(r.wikidata_id,t.wikidata_id) wikidata_id,
                    s.position,s.played,s.wins,s.draws,s.losses,s.goals_for,
                    s.goals_against,s.goal_difference,s.points,e.rating_after latest_elo
                FROM mart_team_season s JOIN dim_team t USING(team_id)
                LEFT JOIN ref_available_team r ON r.team_id=s.team_id
                    AND r.league_shortcut=s.league_shortcut AND r.season_start_year=s.season_start_year
                LEFT JOIN LATERAL (
                    SELECT er.rating_after FROM elo_rating er JOIN fact_match fm USING(match_id)
                    WHERE er.team_id=s.team_id AND fm.league_shortcut=s.league_shortcut
                      AND fm.season_start_year=s.season_start_year
                    ORDER BY fm.kickoff_utc DESC,fm.match_id DESC LIMIT 1
                ) e ON TRUE
                WHERE s.league_shortcut=:league AND s.season_start_year=:season
                ORDER BY s.position,t.team_name""",
                {"league": league, "season": season},
            )
            if clubs.empty:
                st.info("No club season records are available for this selection.")
            else:
                clubs["latest_elo"] = pd.to_numeric(clubs.latest_elo, errors="coerce")
                clubs["elo_rank"] = clubs.latest_elo.rank(method="min", ascending=False)
                clubs["table_vs_elo_rank"] = clubs["elo_rank"] - clubs["position"]
                club_ids = clubs.team_id.astype(int).tolist()
                state_key = "club_directory_selected"
                selected_id = int(st.session_state.get(state_key, club_ids[0]))
                if selected_id not in club_ids:
                    selected_id = int(club_ids[0])
                st.session_state[state_key] = selected_id

                # Selectable club tiles are deliberately placed immediately after filters.
                section_heading("Clubs")
                tile_cols = st.columns(3)
                for index, row in enumerate(clubs.itertuples(index=False)):
                    col = tile_cols[index % 3]
                    short_label = (
                        str(row.short_name) if pd.notna(row.short_name) and str(row.short_name).strip()
                        else str(row.team_name)
                    )
                    label = (
                        f"#{int(row.position):02d}  {short_label}\n"
                        f"{int(row.points)} pts  ·  GD {int(row.goal_difference):+d}"
                    )
                    with col:
                        if st.button(
                            label,
                            key=f"club_pick_{league}_{season}_{int(row.team_id)}",
                            type="primary" if int(row.team_id) == selected_id else "secondary",
                            use_container_width=True,
                        ):
                            st.session_state[state_key] = int(row.team_id)
                            st.rerun()

                selected = clubs.loc[clubs.team_id.astype(int) == selected_id].iloc[0]
                logo = "⚽"
                if pd.notna(selected.icon_url) and str(selected.icon_url).strip():
                    logo = f"<img src='{html.escape(str(selected.icon_url), quote=True)}' alt='' />"
                meta = [names[league], season_label(season)]
                if pd.notna(selected.team_group_name) and str(selected.team_group_name).strip():
                    meta.append(str(selected.team_group_name))
                if pd.notna(selected.tla) and str(selected.tla).strip():
                    meta.append(f"Club code: {selected.tla}")
                st.markdown(
                    f"""<div class="bmi-profile-hero">
                    <div class="bmi-profile-logo">{logo}</div>
                    <div><div class="bmi-profile-name">{html.escape(str(selected.team_name))}</div>
                    <div class="bmi-profile-meta">{html.escape(' · '.join(meta))}</div>
                    <div class="bmi-profile-tag">LEAGUE POSITION #{int(selected.position)}</div></div>
                    </div>""",
                    unsafe_allow_html=True,
                )
                wikidata_id = str(selected.wikidata_id).strip() if pd.notna(selected.wikidata_id) else ""
                if wikidata_id:
                    st.markdown(
                        f"[Wikidata reference: {html.escape(wikidata_id)}](https://www.wikidata.org/wiki/{html.escape(wikidata_id)})"
                    )

                elo_value = f"{float(selected.latest_elo):.0f}" if pd.notna(selected.latest_elo) else "N/A"
                metric_cards([
                    ("Points", f"{int(selected.points)}", f"Position {int(selected.position)}"),
                    ("Record · W / D / L", f"{int(selected.wins)} / {int(selected.draws)} / {int(selected.losses)}", f"{int(selected.played)} played"),
                    ("Goals · For / Against", f"{int(selected.goals_for)} / {int(selected.goals_against)}", f"GD {int(selected.goal_difference):+d}"),
                    ("Latest Elo", elo_value, "Last rating in selected season"),
                    ("Goals per match", f"{selected.goals_for / max(1, selected.played):.2f}", "Scoring rate"),
                    ("Conceded per match", f"{selected.goals_against / max(1, selected.played):.2f}", "Defensive rate"),
                ])

                # Club-specific match, venue and scorer data.
                home_away = query_df(
                    """SELECT is_home,COUNT(*)::int played,SUM(points)::int points,
                        AVG(points)::numeric(5,2) points_per_match,
                        SUM(goals_for)::int goals_for,SUM(goals_against)::int goals_against
                    FROM fact_team_match
                    WHERE team_id=:team AND league_shortcut=:league AND season_start_year=:season
                    GROUP BY is_home ORDER BY is_home DESC""",
                    {"team": selected_id, "league": league, "season": season},
                )
                recent = query_df(
                    """SELECT ftm.kickoff_utc,ftm.matchday,
                        CASE WHEN ftm.is_home THEN a.team_name ELSE h.team_name END opponent,
                        CASE WHEN ftm.is_home THEN 'Home' ELSE 'Away' END venue,
                        ftm.result,ftm.goals_for,ftm.goals_against,ftm.points
                    FROM fact_team_match ftm JOIN fact_match m USING(match_id)
                    JOIN dim_team h ON h.team_id=m.home_team_id
                    JOIN dim_team a ON a.team_id=m.away_team_id
                    WHERE ftm.team_id=:team AND ftm.league_shortcut=:league
                      AND ftm.season_start_year=:season
                    ORDER BY ftm.kickoff_utc DESC,m.match_id DESC LIMIT 10""",
                    {"team": selected_id, "league": league, "season": season},
                )
                history = query_df(
                    """SELECT season_start_year,position,played,wins,draws,losses,
                        goals_for,goals_against,goal_difference,points
                    FROM mart_team_season WHERE league_shortcut=:league AND team_id=:team
                    ORDER BY season_start_year""",
                    {"league": league, "team": selected_id},
                )
                scorers = query_df(
                    """SELECT COALESCE(NULLIF(BTRIM(g.scorer_name),''),'Unknown scorer') player,
                        COUNT(*)::int recorded_goals,
                        COUNT(*) FILTER(WHERE g.is_penalty)::int penalties,
                        COUNT(DISTINCT g.match_id)::int matches_with_goal
                    FROM fact_goal g JOIN fact_match m USING(match_id)
                    WHERE g.scoring_team_id=:team AND NOT g.is_own_goal
                      AND m.league_shortcut=:league AND m.season_start_year=:season
                    GROUP BY 1 ORDER BY recorded_goals DESC,player LIMIT 20""",
                    {"team": selected_id, "league": league, "season": season},
                )

                left, right = st.columns([1.25, 1])
                with left:
                    section_heading("Season performance")
                    performance = pd.DataFrame({
                        "Measure": ["Goals scored", "Goals conceded"],
                        "Goals": [int(selected.goals_for), int(selected.goals_against)],
                    })
                    fig = px.bar(
                        performance, x="Goals", y="Measure", orientation="h", text="Goals",
                        color="Measure", color_discrete_map={"Goals scored": "#d71920", "Goals conceded": "#2f6f9f"},
                    )
                    fig.update_layout(showlegend=False)
                    render_chart(fig, 300)
                with right:
                    section_heading("Home vs away")
                    if not home_away.empty:
                        venue_view = home_away.copy()
                        venue_view["Venue"] = venue_view.is_home.map({True: "Home", False: "Away"})
                        fig = px.bar(
                            venue_view, x="Venue", y="points_per_match", color="Venue", text="points_per_match",
                            color_discrete_map={"Home": "#d71920", "Away": "#2f6f9f"},
                            labels={"points_per_match": "Points per match"},
                        )
                        fig.update_layout(showlegend=False)
                        render_chart(fig, 300)
                        render_table(venue_view[["Venue", "played", "points", "goals_for", "goals_against"]].rename(
                            columns={"played": "Played", "points": "Points", "goals_for": "GF", "goals_against": "GA"}
                        ), 170)
                    else:
                        st.info("No home/away split is available for this club-season.")

                if not recent.empty:
                    section_heading("Recent matches")
                    recent_view = recent.copy()
                    recent_view["kickoff_utc"] = pd.to_datetime(recent_view.kickoff_utc, utc=True).dt.strftime("%d %b %Y")
                    recent_view["Score"] = recent_view.apply(lambda row: f"{int(row.goals_for)}–{int(row.goals_against)}", axis=1)
                    recent_view = recent_view[["kickoff_utc", "matchday", "venue", "opponent", "Score", "result", "points"]]
                    recent_view.columns = ["Date", "MD", "Venue", "Opponent", "Score", "Result", "Pts"]
                    render_table(recent_view, 320)

                lower_left, lower_right = st.columns([1.2, 1])
                with lower_left:
                    section_heading("Historical league performance")
                    if not history.empty:
                        history_plot = history.copy()
                        history_plot["season"] = history_plot.season_start_year.map(season_label)
                        fig = px.line(
                            history_plot, x="season", y="points", markers=True,
                            labels={"season": "Season", "points": "League points"},
                        )
                        fig.update_traces(line_color="#d71920", line_width=3)
                        render_chart(fig, 360)
                with lower_right:
                    section_heading("Goal contributors")
                    render_table(scorers.rename(columns={
                        "player": "Player", "recorded_goals": "Goals", "penalties": "Penalties",
                        "matches_with_goal": "Matches with goal",
                    }), 360)

                # League-wide context is secondary to the selected club profile.
                section_heading("League context")
                context_left, context_right = st.columns([1.1, 1])
                with context_left:
                    league_table = clubs[[
                        "position", "team_name", "played", "wins", "draws", "losses",
                        "goals_for", "goals_against", "goal_difference", "points", "latest_elo",
                    ]].copy()
                    league_table.columns = ["Pos", "Club", "P", "W", "D", "L", "GF", "GA", "GD", "Pts", "Elo"]
                    render_table(league_table, 540)
                with context_right:
                    section_heading("Points vs Elo")
                    fig = px.scatter(
                        clubs, x="latest_elo", y="points", text="short_name", hover_name="team_name",
                        color="position", color_continuous_scale="RdYlBu_r", size="wins",
                        labels={"latest_elo": "Latest Elo", "points": "Points", "position": "Position"},
                    )
                    fig.update_traces(textposition="top center", textfont_size=10)
                    fig.update_layout(coloraxis_showscale=False)
                    render_chart(fig, 500)
