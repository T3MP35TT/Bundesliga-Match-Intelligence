"""Interactive match forecast, team form and scoreline exploration."""
from __future__ import annotations

import html

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.models.elo import probabilities
from src.models.simulation import expected_goals_from_elo
from app_pages.sidebar_tabs import capture_tab_selection

from app_pages.common import (
    available_leagues,
    latest_team_ratings,
    metric_cards,
    model_config,
    page_header,
    query_df,
    render_chart,
    require_database,
    section_heading,
    teams_for_league,
    render_table,
)
from app_pages.predictive_views import poisson_goal_markets, scoreline_matrix

page_header("Match Predictor", "Select two clubs to inspect the model forecast, recent form and likely scorelines.", "PREDICTIVE ANALYTICS")


if require_database():
    leagues = available_leagues()
    if leagues.empty:
        st.info("No competitions are available yet.")
    else:
        league_names = leagues.set_index("league_shortcut").league_name.to_dict()
        with st.container(border=True):
            c1, c2, c3 = st.columns([0.9, 1.05, 1.05])
            league = c1.selectbox(
                "Competition", leagues.league_shortcut.tolist(),
                format_func=lambda value: league_names[value], key="pred_league_v15",
            )
            teams = teams_for_league(league)
            team_ids = teams.team_id.astype(int).tolist() if not teams.empty else []
            name_map = teams.set_index("team_id").team_name.to_dict() if not teams.empty else {}
            home = c2.selectbox(
                "Home club", team_ids, format_func=lambda value: name_map[int(value)],
                key="pred_home_v15", disabled=not team_ids,
            ) if team_ids else None
            away_options = [team_id for team_id in team_ids if team_id != home]
            away = c3.selectbox(
                "Away club", away_options, format_func=lambda value: name_map[int(value)],
                key="pred_away_v15", disabled=not away_options,
            ) if away_options else None

        if home is not None and away is not None:
            home, away = int(home), int(away)
            ratings = latest_team_ratings(league)
            cfg = model_config()
            home_elo = float(ratings.get(home, 1500.0))
            away_elo = float(ratings.get(away, 1500.0))
            home_bonus = float(cfg.get("home_advantage", 60.0))
            diff = home_elo + home_bonus - away_elo
            probability_params = {
                "scale": float(cfg.get("probability_scale", 400.0)),
                "draw_intercept": float(cfg.get("draw_intercept", -0.25)),
            }
            p_home, p_draw, p_away = probabilities(diff, probability_params)
            home_name, away_name = name_map[home], name_map[away]

            avg_goals_df = query_df(
                """SELECT AVG(home_goals_ft+away_goals_ft) AS goals_per_match,
                          COUNT(*)::int AS scored_matches
                   FROM fact_match
                   WHERE league_shortcut=:league AND is_finished
                     AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL""",
                {"league": league},
            )
            observed_total_goals = avg_goals_df.iloc[0].goals_per_match
            total_goals = float(observed_total_goals) if pd.notna(observed_total_goals) and float(observed_total_goals) > 0 else 2.7
            lambda_home, lambda_away = expected_goals_from_elo(diff, total_goals)
            markets = poisson_goal_markets(lambda_home, lambda_away)
            heat, tail_home, tail_away = scoreline_matrix(lambda_home, lambda_away, 7)

            matchup = st.columns([1, 0.18, 1])
            with matchup[0]:
                st.markdown(
                    f"<div class='bmi-kpi'><div class='bmi-kpi-label'>HOME CLUB</div>"
                    f"<div class='bmi-kpi-value'>{html.escape(home_name)}</div>"
                    f"<div class='bmi-kpi-help'>Elo rating · {home_elo:.0f}</div></div>",
                    unsafe_allow_html=True,
                )
            with matchup[1]:
                st.markdown("<div style='text-align:center;padding:1.25rem 0;color:#d71920;font-size:1rem;font-weight:900'>VS</div>", unsafe_allow_html=True)
            with matchup[2]:
                st.markdown(
                    f"<div class='bmi-kpi'><div class='bmi-kpi-label'>AWAY CLUB</div>"
                    f"<div class='bmi-kpi-value'>{html.escape(away_name)}</div>"
                    f"<div class='bmi-kpi-help'>Elo rating · {away_elo:.0f}</div></div>",
                    unsafe_allow_html=True,
                )

            metric_cards([
                (f"{home_name} win", f"{p_home:.1%}", "Elo 1X2 model"),
                ("Draw", f"{p_draw:.1%}", "Elo 1X2 model"),
                (f"{away_name} win", f"{p_away:.1%}", "Elo 1X2 model"),
                ("Adjusted Elo gap", f"{diff:+.0f}", f"Includes {home_bonus:.0f}-point home venue adjustment"),
            ])

            predictor_tab_labels = ["Match forecast", "Recent form & H2H", "Goals & scorelines", "What-if scenario"]
            predictor_tabs = st.tabs(predictor_tab_labels, key="bmi_match_predictor_tabs", on_change="rerun")
            capture_tab_selection("bmi_match_predictor_tabs", predictor_tab_labels)
            forecast_tab, form_tab, goals_tab, scenario_tab = predictor_tabs

            with forecast_tab:
                section_heading("1X2 result probabilities")
                result_frame = pd.DataFrame({
                    "Outcome": [f"{home_name} win", "Draw", f"{away_name} win"],
                    "Probability": [p_home * 100, p_draw * 100, p_away * 100],
                })
                fig = px.bar(
                    result_frame, x="Outcome", y="Probability", color="Outcome", text="Probability",
                    color_discrete_sequence=["#d71920", "#e3a12f", "#2f6f9f"],
                    labels={"Probability": "Model probability"},
                )
                fig.update_traces(texttemplate="%{y:.1f}%", textposition="outside", cliponaxis=False)
                fig.update_yaxes(range=[0, min(115, max(60, max(result_frame.Probability) * 1.18))], ticksuffix="%")
                fig.update_layout(showlegend=False, height=390)
                render_chart(fig, 390)

                left, right = st.columns(2)
                with left:
                    section_heading("Expected goals")
                    expected_frame = pd.DataFrame({"Club": [home_name, away_name], "Expected goals": [lambda_home, lambda_away]})
                    fig = px.bar(
                        expected_frame, x="Club", y="Expected goals", color="Club", text="Expected goals",
                        color_discrete_sequence=["#d71920", "#2f6f9f"],
                    )
                    fig.update_traces(texttemplate="%{y:.2f}", textposition="outside", cliponaxis=False)
                    fig.update_layout(showlegend=False, height=330)
                    render_chart(fig, 330)
                with right:
                    section_heading("Goal-market estimates")
                    market_frame = pd.DataFrame({"Market": list(markets), "Probability": [value * 100 for value in markets.values()]})
                    fig = px.bar(
                        market_frame, x="Probability", y="Market", orientation="h", color="Probability",
                        color_continuous_scale=["#f0b6b8", "#d71920"], text="Probability",
                    )
                    fig.update_traces(texttemplate="%{x:.1f}%", textposition="outside", cliponaxis=False)
                    fig.update_xaxes(range=[0, 115], ticksuffix="%")
                    fig.update_layout(coloraxis_showscale=False, showlegend=False, height=330)
                    render_chart(fig, 330)

                st.caption(
                    f"Scoring baseline: {total_goals:.2f} goals per completed match across {int(avg_goals_df.iloc[0].scored_matches):,} archive matches. "
                    "The 1X2 forecast comes from the calibrated Elo model; expected goals and goal markets come from a separate Poisson layer."
                )

            # Five most recent league matches for each selected club.
            form = query_df(
                """WITH ranked AS (
                       SELECT f.team_id,f.opponent_team_id,f.match_id,f.kickoff_utc,f.result,f.points,
                              f.goals_for,f.goals_against,
                              ROW_NUMBER() OVER(PARTITION BY f.team_id ORDER BY f.kickoff_utc DESC,f.match_id DESC) AS rn
                       FROM fact_team_match f
                       WHERE f.league_shortcut=:league AND f.team_id IN (:home,:away)
                   )
                   SELECT r.team_id,r.match_id,r.kickoff_utc,r.result,r.points,r.goals_for,r.goals_against,
                          opponent.team_name AS opponent
                   FROM ranked r JOIN dim_team opponent ON opponent.team_id=r.opponent_team_id
                   WHERE r.rn<=5 ORDER BY r.team_id,r.kickoff_utc""",
                {"league": league, "home": home, "away": away},
            )
            h2h = query_df(
                """SELECT m.match_id,m.kickoff_utc,m.home_team_id,m.away_team_id,
                          m.home_goals_ft,m.away_goals_ft,ht.team_name AS home_name,at.team_name AS away_name
                   FROM fact_match m
                   JOIN dim_team ht ON ht.team_id=m.home_team_id
                   JOIN dim_team at ON at.team_id=m.away_team_id
                   WHERE m.league_shortcut=:league AND m.is_finished
                     AND m.home_goals_ft IS NOT NULL AND m.away_goals_ft IS NOT NULL
                     AND ((m.home_team_id=:home AND m.away_team_id=:away)
                       OR (m.home_team_id=:away AND m.away_team_id=:home))
                   ORDER BY m.kickoff_utc DESC,m.match_id DESC LIMIT 10""",
                {"league": league, "home": home, "away": away},
            )

            with form_tab:
                section_heading("Last five league matches")
                form_rows = []
                form_plot_rows = []
                for team_id, label in [(home, home_name), (away, away_name)]:
                    recent = form.loc[form.team_id == team_id].sort_values("kickoff_utc", ascending=False).copy()
                    if recent.empty:
                        continue
                    form_rows.append({
                        "Club": label,
                        "Wins": int((recent.result == "W").sum()),
                        "Draws": int((recent.result == "D").sum()),
                        "Losses": int((recent.result == "L").sum()),
                        "Points": int(recent.points.sum()),
                        "Goals for": int(recent.goals_for.sum()),
                        "Goals against": int(recent.goals_against.sum()),
                        "Points / match": round(float(recent.points.mean()), 2),
                    })
                    for row in recent.itertuples(index=False):
                        form_plot_rows.append({
                            "Club": label, "Date": row.kickoff_utc, "Opponent": row.opponent,
                            "Result": row.result, "Points": int(row.points),
                            "Score": f"{int(row.goals_for)}–{int(row.goals_against)}",
                        })
                if form_rows:
                    metric_cards([
                        (f"{row['Club']} · last 5 points", str(row["Points"]),
                         f"{row['Wins']}W · {row['Draws']}D · {row['Losses']}L · {row['Points / match']:.2f} points/match")
                        for row in form_rows
                    ])
                    form_plot = pd.DataFrame(form_plot_rows).sort_values("Date")
                    fig = px.bar(
                        form_plot, x="Date", y="Points", color="Club", barmode="group",
                        hover_data=["Opponent", "Result", "Score"],
                        color_discrete_map={home_name: "#d71920", away_name: "#2f6f9f"},
                        labels={"Points": "Points earned", "Date": "Match date"},
                    )
                    fig.update_yaxes(tickmode="array", tickvals=[0, 1, 3], range=[0, 3.5])
                    render_chart(fig, 350)
                    render_table(pd.DataFrame(form_rows), 150)
                    form_table = form_plot[["Club", "Date", "Opponent", "Score", "Result", "Points"]].copy()
                    form_table["Date"] = pd.to_datetime(form_table["Date"]).dt.strftime("%d %b %Y")
                    render_table(form_table, 260)
                else:
                    st.info("No recent completed league matches are available for these clubs.")

                section_heading("Recent head-to-head record")
                if not h2h.empty:
                    home_wins = int((
                        ((h2h.home_team_id == home) & (h2h.home_goals_ft > h2h.away_goals_ft))
                        | ((h2h.away_team_id == home) & (h2h.away_goals_ft > h2h.home_goals_ft))
                    ).sum())
                    h2h_draws = int((h2h.home_goals_ft == h2h.away_goals_ft).sum())
                    away_wins = int(len(h2h) - home_wins - h2h_draws)
                    metric_cards([
                        (home_name, str(home_wins), f"Wins in last {len(h2h)} meetings"),
                        ("Draws", str(h2h_draws), "Last 10 archive meetings"),
                        (away_name, str(away_wins), f"Wins in last {len(h2h)} meetings"),
                    ])
                    h2h_view = h2h.copy()
                    h2h_view["Date"] = pd.to_datetime(h2h_view.kickoff_utc).dt.strftime("%d %b %Y")
                    h2h_view["Score"] = h2h_view.home_goals_ft.astype(int).astype(str) + "–" + h2h_view.away_goals_ft.astype(int).astype(str)
                    render_table(h2h_view[["Date", "home_name", "Score", "away_name"]].rename(
                        columns={"home_name": "Home", "away_name": "Away"}), 270)
                else:
                    st.info("No completed head-to-head meetings exist in the selected competition archive.")

            with goals_tab:
                section_heading("Expected scoring profile")
                metric_cards([
                    (f"{home_name} expected goals", f"{lambda_home:.2f}", "Elo-informed Poisson mean"),
                    (f"{away_name} expected goals", f"{lambda_away:.2f}", "Elo-informed Poisson mean"),
                    ("Expected total", f"{lambda_home + lambda_away:.2f}", "Sum of both goal means"),
                    ("Both teams score", f"{markets['Both teams score']:.1%}", "Independent Poisson estimate"),
                ])
                left, right = st.columns([1.2, 0.8])
                with left:
                    section_heading("Scoreline probability matrix", "Rows = home goals; columns = away goals. Hover a cell for its probability.")
                    fig_heat = px.imshow(
                        heat, text_auto=".1%", aspect="auto", color_continuous_scale="Reds",
                        labels={"x": "Away goals", "y": "Home goals", "color": "Probability"},
                    )
                    fig_heat.update_xaxes(side="bottom")
                    fig_heat.update_layout(height=520)
                    render_chart(fig_heat, 520)
                with right:
                    section_heading("Most likely exact scores")
                    score_rows = [
                        {"Score": f"{int(h)}–{int(a)}", "Probability": float(heat.loc[h, a]) * 100}
                        for h in heat.index for a in heat.columns
                    ]
                    score_df = pd.DataFrame(score_rows).sort_values("Probability", ascending=False).head(10)
                    fig_scores = px.bar(
                        score_df.sort_values("Probability"), x="Probability", y="Score", orientation="h",
                        text="Probability", color="Probability", color_continuous_scale=["#f3c6c7", "#d71920"],
                    )
                    fig_scores.update_traces(texttemplate="%{x:.1f}%", textposition="outside", cliponaxis=False)
                    fig_scores.update_xaxes(ticksuffix="%")
                    fig_scores.update_layout(coloraxis_showscale=False, height=520)
                    render_chart(fig_scores, 520)
                market_rows = pd.DataFrame([
                    {"Goal market": label, "Probability": f"{value:.1%}"}
                    for label, value in markets.items()
                ])
                render_table(market_rows, 180)
                st.caption(
                    f"The matrix displays 0–7 goals for each club. Probability above that displayed range is not included in the cells: "
                    f"home tail {tail_home:.2%}; away tail {tail_away:.2%}. The matrix is not renormalised."
                )

            with scenario_tab:
                section_heading("What drives the Elo forecast")
                st.caption("The fitted 1X2 model uses the two clubs’ latest Elo ratings and the training-fitted home-venue adjustment. Recent form and head-to-head are displayed as context; they are not inputs to this probability calculation.")
                waterfall = go.Figure(go.Waterfall(
                    x=[f"{home_name} Elo", "Home venue bonus", f"{away_name} Elo", "Adjusted gap"],
                    measure=["relative", "relative", "relative", "total"],
                    y=[home_elo, home_bonus, -away_elo, 0],
                    text=[f"{home_elo:.0f}", f"+{home_bonus:.0f}", f"−{away_elo:.0f}", f"{diff:+.0f}"],
                    connector={"line": {"color": "#9aa7b8"}},
                    increasing={"marker": {"color": "#d71920"}},
                    decreasing={"marker": {"color": "#2f6f9f"}},
                    totals={"marker": {"color": "#e3a12f"}},
                ))
                waterfall.update_layout(height=370, showlegend=False, yaxis_title="Elo points")
                render_chart(waterfall, 370)

                section_heading("Change the venue assumption")
                slider_max = 120
                initial_bonus = int(np.clip(round(home_bonus), 0, slider_max))
                scenario_bonus = st.slider(
                    "What-if home advantage (Elo points)", min_value=0, max_value=slider_max,
                    value=initial_bonus, step=5, key="pred_whatif_home_bonus",
                    help="Changes this on-screen scenario only. It does not update the trained model or save a new forecast.",
                )
                scenario_diff = home_elo + float(scenario_bonus) - away_elo
                s_home, s_draw, s_away = probabilities(scenario_diff, probability_params)
                metric_cards([
                    (f"{home_name} win", f"{s_home:.1%}", "What-if scenario"),
                    ("Draw", f"{s_draw:.1%}", "What-if scenario"),
                    (f"{away_name} win", f"{s_away:.1%}", "What-if scenario"),
                    ("Changed from base", f"{(s_home - p_home) * 100:+.1f} pp", "Home-win probability difference"),
                ])
                sensitivity = []
                for bonus in range(0, slider_max + 1, 5):
                    ph, pd_, pa = probabilities(home_elo + bonus - away_elo, probability_params)
                    sensitivity.extend([
                        {"Home venue bonus": bonus, "Outcome": f"{home_name} win", "Probability": ph * 100},
                        {"Home venue bonus": bonus, "Outcome": "Draw", "Probability": pd_ * 100},
                        {"Home venue bonus": bonus, "Outcome": f"{away_name} win", "Probability": pa * 100},
                    ])
                fig_sensitivity = px.line(
                    pd.DataFrame(sensitivity), x="Home venue bonus", y="Probability", color="Outcome", markers=True,
                    color_discrete_map={f"{home_name} win": "#d71920", "Draw": "#e3a12f", f"{away_name} win": "#2f6f9f"},
                )
                fig_sensitivity.add_vline(x=home_bonus, line_dash="dash", line_color="#66758a", annotation_text="Fitted setting")
                fig_sensitivity.add_vline(x=scenario_bonus, line_dash="dot", line_color="#14243a", annotation_text="Selected scenario")
                fig_sensitivity.update_yaxes(range=[0, 100], ticksuffix="%")
                fig_sensitivity.update_layout(height=390)
                render_chart(fig_sensitivity, 390)
                st.caption("This sensitivity control changes only the displayed what-if probabilities. The saved model configuration remains unchanged.")

            st.caption("Model scope: Elo-based 1X2 probabilities and an Elo-informed independent-Poisson scoreline estimate. These are analytical estimates, not guaranteed outcomes or betting advice.")
