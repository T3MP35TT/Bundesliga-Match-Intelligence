"""Interactive league and club-level home/away performance analysis."""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from app_pages.sidebar_tabs import capture_tab_selection

from app_pages.common import (
    available_leagues,
    metric_cards,
    page_header,
    query_df,
    render_chart,
    render_table,
    require_database,
    section_heading,
    season_label,
)


def _number(value):
    return float(value) if pd.notna(value) else None


def _show_number(value, digits: int = 2) -> str:
    number = _number(value)
    return f"{number:.{digits}f}" if number is not None else "N/A"


page_header("Home Advantage Lab", "Compare home and away results across seasons and inspect each club’s venue split.", "FOOTBALL RESEARCH")


if require_database():
    leagues = available_leagues()
    if leagues.empty:
        st.info("No competitions are available yet.")
    else:
        league_names = leagues.set_index("league_shortcut").league_name.to_dict()
        with st.container(border=True):
            league = st.selectbox(
                "Competition", leagues.league_shortcut.tolist(),
                format_func=lambda value: league_names[value], key="ha_league_v15",
            )

        df = query_df(
            """SELECT season_start_year,
                      COUNT(*)::int AS matches,
                      COUNT(*) FILTER(WHERE home_goals_ft>away_goals_ft)::int AS home_wins,
                      COUNT(*) FILTER(WHERE home_goals_ft=away_goals_ft)::int AS draws,
                      COUNT(*) FILTER(WHERE home_goals_ft<away_goals_ft)::int AS away_wins,
                      ROUND(100.0*COUNT(*) FILTER(WHERE home_goals_ft>away_goals_ft)/NULLIF(COUNT(*),0),2) AS home_win_pct,
                      ROUND(100.0*COUNT(*) FILTER(WHERE home_goals_ft=away_goals_ft)/NULLIF(COUNT(*),0),2) AS draw_pct,
                      ROUND(100.0*COUNT(*) FILTER(WHERE home_goals_ft<away_goals_ft)/NULLIF(COUNT(*),0),2) AS away_win_pct,
                      ROUND(AVG(home_goals_ft)::numeric,2) AS home_goals_avg,
                      ROUND(AVG(away_goals_ft)::numeric,2) AS away_goals_avg,
                      ROUND(AVG(home_goals_ft-away_goals_ft)::numeric,2) AS home_goal_edge
               FROM fact_match
               WHERE league_shortcut=:league AND is_finished
                 AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL
               GROUP BY season_start_year ORDER BY season_start_year""",
            {"league": league},
        )

        if df.empty:
            st.info("No completed, scored matches are available for this competition.")
        else:
            season_options = df.season_start_year.astype(int).tolist()
            with st.container(border=True):
                season = st.selectbox(
                    "Season focus", season_options, index=len(season_options) - 1,
                    format_func=season_label, key="ha_season_v15",
                )
            selected_rows = df.loc[df.season_start_year.astype(int) == int(season)]
            selected = selected_rows.iloc[0]
            overall_home = float((df.home_win_pct * df.matches).sum() / max(1, df.matches.sum()))
            lowest = df.loc[df.home_win_pct.idxmin()]
            strongest = df.loc[df.home_win_pct.idxmax()]
            highlighted = df.loc[df.season_start_year == 2020]
            highlighted_home = float(highlighted.home_win_pct.iloc[0]) if not highlighted.empty else None
            selected_goal_edge = float(selected.home_goal_edge)

            metric_cards([
                ("Archive home-win rate", f"{overall_home:.1f}%", f"{int(df.matches.sum()):,} completed matches"),
                (f"{season_label(int(season))} home-win rate", f"{float(selected.home_win_pct):.1f}%", f"{int(selected.home_wins):,} home wins"),
                ("Home scoring edge", f"{selected_goal_edge:+.2f}", "Home goals minus away goals per match"),
                ("Season matches", f"{int(selected.matches):,}", "Completed and scored fixtures"),
            ])

            club_stats = query_df(
                """SELECT f.team_id,t.team_name,
                          COUNT(*) FILTER(WHERE f.is_home)::int AS home_matches,
                          COUNT(*) FILTER(WHERE NOT f.is_home)::int AS away_matches,
                          ROUND((AVG(f.points) FILTER(WHERE f.is_home))::numeric,2) AS home_ppg,
                          ROUND((AVG(f.points) FILTER(WHERE NOT f.is_home))::numeric,2) AS away_ppg,
                          ROUND((AVG(f.goals_for) FILTER(WHERE f.is_home))::numeric,2) AS home_gf_pg,
                          ROUND((AVG(f.goals_against) FILTER(WHERE f.is_home))::numeric,2) AS home_ga_pg,
                          ROUND((AVG(f.goals_for) FILTER(WHERE NOT f.is_home))::numeric,2) AS away_gf_pg,
                          ROUND((AVG(f.goals_against) FILTER(WHERE NOT f.is_home))::numeric,2) AS away_ga_pg,
                          ROUND(100.0*COUNT(*) FILTER(WHERE f.is_home AND f.result='W')/NULLIF(COUNT(*) FILTER(WHERE f.is_home),0),1) AS home_win_pct,
                          ROUND(100.0*COUNT(*) FILTER(WHERE NOT f.is_home AND f.result='W')/NULLIF(COUNT(*) FILTER(WHERE NOT f.is_home),0),1) AS away_win_pct,
                          COUNT(*) FILTER(WHERE f.is_home AND f.result='D')::int AS home_draws,
                          COUNT(*) FILTER(WHERE NOT f.is_home AND f.result='D')::int AS away_draws,
                          COUNT(*) FILTER(WHERE f.is_home AND f.result='L')::int AS home_losses,
                          COUNT(*) FILTER(WHERE NOT f.is_home AND f.result='L')::int AS away_losses
                   FROM fact_team_match f JOIN dim_team t USING(team_id)
                   WHERE f.league_shortcut=:league AND f.season_start_year=:season
                   GROUP BY f.team_id,t.team_name
                   ORDER BY (AVG(f.points) FILTER(WHERE f.is_home)-AVG(f.points) FILTER(WHERE NOT f.is_home)) DESC,t.team_name""",
                {"league": league, "season": int(season)},
            )

            home_advantage_tab_labels = ["League trends", "Club home/away split", "Season detail"]
            home_advantage_tabs = st.tabs(home_advantage_tab_labels, key="bmi_home_advantage_tabs", on_change="rerun")
            capture_tab_selection("bmi_home_advantage_tabs", home_advantage_tab_labels)
            league_tab, club_tab, season_tab = home_advantage_tabs

            with league_tab:
                section_heading("How results change by venue")
                outcome_long = df.melt(
                    id_vars=["season_start_year", "matches"],
                    value_vars=["home_win_pct", "draw_pct", "away_win_pct"],
                    var_name="outcome", value_name="rate",
                )
                outcome_long["outcome"] = outcome_long.outcome.map({
                    "home_win_pct": "Home win", "draw_pct": "Draw", "away_win_pct": "Away win",
                })
                fig = px.line(
                    outcome_long, x="season_start_year", y="rate", color="outcome", markers=True,
                    color_discrete_map={"Home win": "#d71920", "Draw": "#e3a12f", "Away win": "#2f6f9f"},
                    hover_data={"matches": True, "season_start_year": True, "rate": ":.1f"},
                    labels={"season_start_year": "Season start year", "rate": "Share of matches (%)", "outcome": "Result"},
                )
                fig.add_vline(x=int(season), line_dash="dash", line_color="#52647b", annotation_text="Selected season")
                fig.update_yaxes(ticksuffix="%")
                fig.update_layout(height=430)
                render_chart(fig, 430)

                section_heading("Home and away goals per match")
                goals = df.melt(
                    id_vars=["season_start_year", "matches"],
                    value_vars=["home_goals_avg", "away_goals_avg"],
                    var_name="venue", value_name="goals_per_match",
                )
                goals["venue"] = goals.venue.map({"home_goals_avg": "Home goals", "away_goals_avg": "Away goals"})
                fig = px.bar(
                    goals, x="season_start_year", y="goals_per_match", color="venue", barmode="group",
                    color_discrete_map={"Home goals": "#d71920", "Away goals": "#2f6f9f"},
                    hover_data=["matches"],
                    labels={"season_start_year": "Season", "goals_per_match": "Goals per match", "venue": "Venue"},
                )
                fig.add_vline(x=int(season), line_dash="dash", line_color="#52647b")
                fig.update_layout(height=390)
                render_chart(fig, 390)

            with club_tab:
                if club_stats.empty:
                    st.info("No club-level home/away results are available for this season.")
                else:
                    team_ids = club_stats.team_id.astype(int).tolist()
                    team_names = club_stats.set_index("team_id").team_name.to_dict()
                    team_pick = st.selectbox(
                        "Inspect club", team_ids,
                        format_func=lambda value: team_names[int(value)], key="ha_club_v15",
                    )
                    team_row = club_stats.loc[club_stats.team_id.astype(int) == int(team_pick)].iloc[0]
                    home_ppg = _number(team_row.home_ppg)
                    away_ppg = _number(team_row.away_ppg)
                    ppg_gap = home_ppg - away_ppg if home_ppg is not None and away_ppg is not None else None
                    home_win = _number(team_row.home_win_pct)
                    away_win = _number(team_row.away_win_pct)
                    metric_cards([
                        ("Home points / match", _show_number(team_row.home_ppg), f"{int(team_row.home_matches)} home matches"),
                        ("Away points / match", _show_number(team_row.away_ppg), f"{int(team_row.away_matches)} away matches"),
                        ("Home points edge", f"{ppg_gap:+.2f}" if ppg_gap is not None else "N/A", "Home PPG minus away PPG"),
                        ("Home win rate", f"{home_win:.1f}%" if home_win is not None else "N/A",
                         f"Away win rate {away_win:.1f}%" if away_win is not None else "Away win rate N/A"),
                    ])

                    venue_frame = pd.DataFrame([
                        {"Venue": "Home", "Goals scored / match": _number(team_row.home_gf_pg), "Goals conceded / match": _number(team_row.home_ga_pg)},
                        {"Venue": "Away", "Goals scored / match": _number(team_row.away_gf_pg), "Goals conceded / match": _number(team_row.away_ga_pg)},
                    ])
                    left, right = st.columns([1, 1])
                    with left:
                        section_heading("Goals scored and conceded")
                        chart_frame = venue_frame.melt(id_vars="Venue", var_name="Measure", value_name="Goals")
                        fig = px.bar(
                            chart_frame, x="Venue", y="Goals", color="Measure", barmode="group",
                            color_discrete_map={"Goals scored / match": "#d71920", "Goals conceded / match": "#2f6f9f"},
                        )
                        fig.update_layout(height=350)
                        render_chart(fig, 350)
                    with right:
                        section_heading("Results by venue")
                        home_matches = int(team_row.home_matches)
                        away_matches = int(team_row.away_matches)
                        result_rows = pd.DataFrame([
                            {"Venue": "Home", "Wins": home_win,
                             "Draws": 100.0 * int(team_row.home_draws) / home_matches if home_matches else None,
                             "Losses": 100.0 * int(team_row.home_losses) / home_matches if home_matches else None},
                            {"Venue": "Away", "Wins": away_win,
                             "Draws": 100.0 * int(team_row.away_draws) / away_matches if away_matches else None,
                             "Losses": 100.0 * int(team_row.away_losses) / away_matches if away_matches else None},
                        ]).melt(id_vars="Venue", var_name="Result", value_name="Share")
                        fig = px.bar(
                            result_rows, x="Venue", y="Share", color="Result", barmode="stack",
                            color_discrete_map={"Wins": "#2f8b63", "Draws": "#e3a12f", "Losses": "#d71920"},
                        )
                        fig.update_yaxes(range=[0, 100], ticksuffix="%")
                        fig.update_layout(height=350)
                        render_chart(fig, 350)

                    section_heading("Compare every club")
                    scatter = club_stats.copy()
                    scatter["home_away_ppg_gap"] = scatter.home_ppg.astype(float) - scatter.away_ppg.astype(float)
                    fig = px.scatter(
                        scatter, x="home_ppg", y="away_ppg", size="home_matches", color="home_away_ppg_gap",
                        hover_name="team_name", hover_data={"home_matches": True, "away_matches": True, "home_away_ppg_gap": ":+.2f"},
                        color_continuous_scale="RdYlBu_r",
                        labels={"home_ppg": "Home points / match", "away_ppg": "Away points / match", "home_away_ppg_gap": "Home PPG edge"},
                    )
                    min_axis = min(float(scatter.home_ppg.min()), float(scatter.away_ppg.min()))
                    max_axis = max(float(scatter.home_ppg.max()), float(scatter.away_ppg.max()))
                    fig.add_shape(type="line", x0=min_axis, y0=min_axis, x1=max_axis, y1=max_axis,
                                  line={"color": "#8a98a9", "dash": "dash"})
                    fig.add_trace(px.scatter(
                        scatter.loc[scatter.team_id.astype(int) == int(team_pick)],
                        x="home_ppg", y="away_ppg", hover_name="team_name",
                    ).data[0])
                    fig.update_layout(height=470)
                    render_chart(fig, 470)

                    standings = scatter[["team_name", "home_matches", "home_ppg", "home_win_pct", "away_matches", "away_ppg", "away_win_pct", "home_away_ppg_gap"]].copy()
                    standings.columns = ["Club", "Home matches", "Home PPG", "Home win %", "Away matches", "Away PPG", "Away win %", "Home PPG edge"]
                    render_table(standings.sort_values("Home PPG edge", ascending=False), 380)

            with season_tab:
                section_heading(f"{season_label(int(season))} result profile")
                result_counts = pd.DataFrame({
                    "Result": ["Home wins", "Draws", "Away wins"],
                    "Matches": [int(selected.home_wins), int(selected.draws), int(selected.away_wins)],
                })
                left, right = st.columns([1, 1])
                with left:
                    fig = px.pie(
                        result_counts, names="Result", values="Matches", hole=0.58,
                        color="Result", color_discrete_map={"Home wins": "#d71920", "Draws": "#e3a12f", "Away wins": "#2f6f9f"},
                    )
                    fig.update_layout(height=360)
                    render_chart(fig, 360)
                with right:
                    venue_goals = pd.DataFrame({
                        "Venue": ["Home", "Away"],
                        "Goals per match": [float(selected.home_goals_avg), float(selected.away_goals_avg)],
                    })
                    fig = px.bar(
                        venue_goals, x="Venue", y="Goals per match", color="Venue", text="Goals per match",
                        color_discrete_map={"Home": "#d71920", "Away": "#2f6f9f"},
                    )
                    fig.update_traces(texttemplate="%{y:.2f}", textposition="outside")
                    fig.update_layout(showlegend=False, height=360)
                    render_chart(fig, 360)

                if highlighted_home is not None:
                    row = highlighted.iloc[0]
                    prev = df[df.season_start_year < 2020]
                    after = df[df.season_start_year > 2020]
                    prev_rate = float((prev.home_win_pct * prev.matches).sum() / prev.matches.sum()) if not prev.empty else None
                    after_rate = float((after.home_win_pct * after.matches).sum() / after.matches.sum()) if not after.empty else None
                    compare = pd.DataFrame([
                        {"Period": "Before 2020/21", "Home-win rate": prev_rate, "Matches": int(prev.matches.sum()) if not prev.empty else 0},
                        {"Period": "2020/21", "Home-win rate": highlighted_home, "Matches": int(row.matches)},
                        {"Period": "After 2020/21", "Home-win rate": after_rate, "Matches": int(after.matches.sum()) if not after.empty else 0},
                    ])
                    section_heading("2020/21 comparison")
                    valid = compare.dropna(subset=["Home-win rate"])
                    fig = px.bar(
                        valid, x="Period", y="Home-win rate", text="Home-win rate",
                        color="Period", color_discrete_sequence=["#d71920", "#e3a12f", "#2f6f9f"],
                        hover_data=["Matches"],
                    )
                    fig.update_traces(texttemplate="%{y:.1f}%", textposition="outside")
                    fig.update_yaxes(ticksuffix="%")
                    fig.update_layout(showlegend=False, height=330)
                    render_chart(fig, 330)

                season_table = df.copy()
                season_table.insert(0, "Season", season_table.season_start_year.map(season_label))
                season_table = season_table[[
                    "Season", "matches", "home_wins", "draws", "away_wins", "home_win_pct", "draw_pct", "away_win_pct",
                    "home_goals_avg", "away_goals_avg", "home_goal_edge",
                ]]
                season_table.columns = [
                    "Season", "Matches", "Home wins", "Draws", "Away wins", "Home win %", "Draw %", "Away win %",
                    "Home goals / match", "Away goals / match", "Home goal edge",
                ]
                render_table(season_table.sort_values("Season", ascending=False), 380)
