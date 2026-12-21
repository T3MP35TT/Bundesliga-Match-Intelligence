"""Understand the season race: final results, historical replay or current projection."""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from app_pages.sidebar_tabs import capture_tab_selection

from app_pages.common import (
    available_leagues,
    available_seasons,
    engine,
    metric_cards,
    page_header,
    query_df,
    render_chart,
    render_table,
    require_database,
    section_heading,
    season_label,
)
from app_pages.race_status import classify_race_view
from app_pages.season_mode import (
    fair_decimal_odds,
    manager_scenario_scoreline,
    visible_snapshot_days,
)
from src.models.simulation import simulate_from_database

# Preserve clear field labels for chart/table configuration and automated checks.
OUTCOME_OPTIONS = [
    ("p_title", "Title probability"),
    ("p_top4", "Top-four probability"),
    ("p_relegation", "Relegation probability"),
]

page_header("Season Outlook", "SEASON MODE · Follow the live title race, scout upcoming fixtures and play out manager what-if scenarios.", "SEASON MODE")


def _final_table(league: str, season: int) -> pd.DataFrame:
    """Load the actual completed-season table from the warehouse mart."""
    return query_df(
        """SELECT s.position::int AS position,t.team_name,s.played,s.wins,s.draws,s.losses,
                  s.goals_for,s.goals_against,s.goal_difference,s.points
           FROM mart_team_season s
           JOIN dim_team t USING(team_id)
           WHERE s.league_shortcut=:league AND s.season_start_year=:season
           ORDER BY s.position,s.points DESC,s.goal_difference DESC,s.goals_for DESC,t.team_name""",
        {"league": league, "season": season},
    )


def _probability_table(frame: pd.DataFrame) -> pd.DataFrame:
    view = frame.copy()
    view["expected_points"] = pd.to_numeric(view.expected_points, errors="coerce").round(1)
    raw_probabilities = {}
    for field in ("p_title", "p_top4", "p_relegation"):
        raw_probabilities[field] = pd.to_numeric(view[field], errors="coerce")
        view[field] = (raw_probabilities[field] * 100).round(1)
    view["Title fair odds"] = raw_probabilities["p_title"].map(fair_decimal_odds).map(
        lambda value: f"{value:.2f}" if value is not None else "—"
    )
    view = view.rename(columns={
        "team_name": "Club",
        "expected_points": "Average final points",
        "p_title": "Win title (%)",
        "p_top4": "Finish top four (%)",
        "p_relegation": "Finish bottom three (%)",
        "n_sims": "Runs",
    })
    return view[["Club", "Average final points", "Win title (%)", "Title fair odds", "Finish top four (%)", "Finish bottom three (%)", "Runs"]]


def _probability_chart(frame: pd.DataFrame, field: str, label: str, color: str) -> None:
    chart = frame.sort_values(field, ascending=True).copy()
    chart["chance_pct"] = pd.to_numeric(chart[field], errors="coerce") * 100
    fig = px.bar(
        chart,
        x="chance_pct",
        y="team_name",
        orientation="h",
        text=chart.chance_pct.map(lambda value: f"{value:.0f}%"),
        color="chance_pct",
        color_continuous_scale=["#e9eef4", color],
        labels={"chance_pct": label, "team_name": "Club"},
    )
    fig.update_traces(textposition="outside", cliponaxis=False, hovertemplate="%{y}<br>" + label + ": %{x:.1f}%<extra></extra>")
    fig.update_xaxes(range=[0, max(5, float(chart.chance_pct.max()) * 1.18)], ticksuffix="%")
    fig.update_layout(coloraxis_showscale=False, showlegend=False, height=max(430, 28 * len(chart)), margin=dict(l=24, r=70, t=18, b=36))
    render_chart(fig, max(430, 28 * len(chart)))


if require_database():
    leagues = available_leagues()
    if leagues.empty:
        st.info("No competitions are available yet.")
    else:
        league_names = leagues.set_index("league_shortcut").league_name.to_dict()
        with st.container(border=True):
            c1, c2 = st.columns([1, 1])
            league = c1.selectbox(
                "Competition",
                leagues.league_shortcut.tolist(),
                format_func=lambda value: league_names[value],
                key="race_league",
            )
            seasons = available_seasons(league)
            season = c2.selectbox("Season", seasons, format_func=season_label, key="race_season") if seasons else None

        season_state = query_df(
            """SELECT COUNT(*)::int AS fixtures,
                      COUNT(*) FILTER(WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL)::int AS completed,
                      MAX(matchday) FILTER(WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL)::int AS latest_completed_matchday,
                      MAX(kickoff_utc) FILTER(WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL) AS last_completed_kickoff
               FROM fact_match WHERE league_shortcut=:league AND season_start_year=:season""",
            {"league": league, "season": season},
        ).iloc[0] if season is not None else None

        snapshots = query_df(
            """SELECT DISTINCT as_of_matchday FROM sim_results
               WHERE league_shortcut=:league AND season_start_year=:season
               ORDER BY as_of_matchday""",
            {"league": league, "season": season},
        ) if season is not None else pd.DataFrame()
        all_day_options = snapshots.as_of_matchday.astype(int).tolist() if not snapshots.empty else []
        fixture_count = int(season_state.fixtures or 0) if season_state is not None else 0
        completed_count = int(season_state.completed or 0) if season_state is not None else 0
        season_complete = fixture_count > 0 and completed_count >= fixture_count
        latest_completed_matchday = (
            int(season_state.latest_completed_matchday)
            if season_state is not None and pd.notna(season_state.latest_completed_matchday)
            else None
        )
        day_options = visible_snapshot_days(
            all_day_options,
            season_complete=season_complete,
            latest_completed_matchday=latest_completed_matchday,
        )
        current_day = day_options[-1] if day_options else None
        with st.container(border=True):
            c1, c2, c3 = st.columns([1, 1, 1.3])
            c1.metric("Season progress", f"{completed_count:,} / {fixture_count:,}", f"{completed_count / fixture_count:.0%} completed" if fixture_count else "No fixtures")
            c2.metric("Latest completed matchday", str(latest_completed_matchday if latest_completed_matchday is not None else "Pre-season"), "Based on actual finished results")
            day = c3.select_slider(
                "Explore forecast after matchday",
                options=day_options,
                value=current_day,
                key="race_day",
            ) if day_options else None

        if fixture_count and not season_complete:
            progress = min(1.0, completed_count / fixture_count)
            progress_pct = round(progress * 100, 1)
            st.markdown(
                f"<div class='bmi-insight'><strong>🏟️ LIVE SEASON · {season_label(season)}</strong><br>"
                f"{completed_count:,} of {fixture_count:,} fixtures completed · latest completed matchday: "
                f"{latest_completed_matchday if latest_completed_matchday is not None else 'not started'}"
                f"<div style='height:9px;background:#e8edf3;border-radius:9px;margin-top:10px;overflow:hidden'>"
                f"<div style='height:9px;width:{progress_pct}%;background:#d71920;border-radius:9px'></div></div>"
                f"<small style='color:#667085'>{progress_pct:.1f}% of scheduled fixtures completed. Future saved snapshots are hidden until those match results exist.</small></div>",
                unsafe_allow_html=True,
            )

        if season is None:
            st.info("No seasons are available for this competition.")
        elif day is None:
            st.info("No saved season simulations are available. Run the season-simulation pipeline to create matchday snapshots.")
        else:
            simulation = query_df(
                """SELECT s.team_id,t.team_name,s.expected_points,s.p_title,s.p_top4,s.p_relegation,s.n_sims
                   FROM sim_results s JOIN dim_team t USING(team_id)
                   WHERE s.league_shortcut=:league AND s.season_start_year=:season AND s.as_of_matchday=:day
                   ORDER BY s.p_title DESC,s.expected_points DESC""",
                {"league": league, "season": season, "day": day},
            )
            mode = classify_race_view(
                fixture_count,
                completed_count,
                day,
                max(all_day_options) if all_day_options else None,
            )
            if not season_complete and current_day is not None and int(day) < int(current_day):
                mode = "historical_replay"

            if mode == "final_results":
                final = _final_table(league, season)
                if final.empty:
                    st.error("The season is marked complete, but its final club table is missing from the warehouse. Refresh the analytical tables before using this view.")
                else:
                    champion = final.iloc[0]
                    top_four_rows = final.loc[final.position <= 4]
                    top_four = top_four_rows.team_name.tolist()
                    bottom_three = final.tail(3).team_name.tolist()
                    st.markdown(
                        f"<div class='bmi-insight'><strong>Season finished · {season_label(season)}</strong><br>"
                        f"This is the final result, not a prediction. All {int(season_state.completed):,} listed fixtures have a completed score. "
                        f"Use the matchday selector above to replay what the model expected earlier in the season.</div>",
                        unsafe_allow_html=True,
                    )
                    metric_cards([
                        ("Champion", str(champion.team_name), f"{int(champion.points)} points"),
                        ("Top four", f"{len(top_four)} clubs", ", ".join(top_four[:2]) + (f" and {len(top_four) - 2} more" if len(top_four) > 2 else "")),
                        ("Bottom three", "3 clubs", ", ".join(bottom_three)),
                        ("Completed matches", f"{int(season_state.completed):,} / {int(season_state.fixtures):,}", "Final season coverage"),
                    ])
                    section_heading("Final league table")
                    final_view = final.rename(columns={
                        "position": "Position", "team_name": "Club", "played": "Played",
                        "wins": "Won", "draws": "Drawn", "losses": "Lost",
                        "goals_for": "Goals for", "goals_against": "Goals against",
                        "goal_difference": "Goal difference", "points": "Points",
                    })
                    render_table(final_view, 610)

                    section_heading("Points by club")
                    points = final.sort_values(["points", "goal_difference", "goals_for"], ascending=True).copy()
                    fig = px.bar(
                        points, x="points", y="team_name", orientation="h", text="points",
                        color="position", color_continuous_scale=["#d71920", "#e3a12f", "#2f6f9f"],
                        labels={"points": "Final points", "team_name": "Club", "position": "Final position"},
                    )
                    fig.update_layout(coloraxis_showscale=False, height=520, margin=dict(l=24, r=35, t=20, b=36))
                    render_chart(fig, 520)

                    with st.expander("What did the saved simulation say at the final matchday?"):
                        if not simulation.empty:
                            st.caption(
                                "Because no fixtures remained, the stored simulation has no future results to estimate. "
                                "The 100% and 0% values simply mirror the final table; they should not be read as a live forecast."
                            )
                            render_table(_probability_table(simulation), 520)
                        else:
                            st.caption("No saved simulation result exists for this final matchday.")

            elif not simulation.empty:
                historical = mode == "historical_replay"
                mode_title = "Historical replay" if historical else "Season in progress · model forecast"
                mode_copy = (
                    f"This replays the outlook from matchday {int(day)}. The model uses the results available by that point and estimates the matches still to come. Later results are not used in this saved snapshot."
                    if historical else
                    f"This is the live model outlook using completed results through matchday {int(day)}. It simulates the remaining fixtures {int(simulation.n_sims.max()):,} times; probabilities are estimates, not guarantees."
                )
                st.markdown(
                    f"<div class='bmi-insight'><strong>{mode_title}</strong><br>{mode_copy}</div>",
                    unsafe_allow_html=True,
                )
                title_pick = simulation.sort_values(["p_title", "expected_points"], ascending=False).iloc[0]
                top4_pick = simulation.sort_values(["p_top4", "expected_points"], ascending=False).iloc[0]
                bottom_pick = simulation.sort_values(["p_relegation", "expected_points"], ascending=[False, True]).iloc[0]
                metric_cards([
                    ("Most likely champion", str(title_pick.team_name), f"{float(title_pick.p_title):.0%} chance"),
                    ("Top-four favourite", str(top4_pick.team_name), f"{float(top4_pick.p_top4):.0%} chance"),
                    ("Highest bottom-three risk", str(bottom_pick.team_name), f"{float(bottom_pick.p_relegation):.0%} chance"),
                    ("Simulation runs", f"{int(simulation.n_sims.max()):,}", "For each saved matchday snapshot"),
                ])
                st.caption(
                    "Forecast engine: Elo team ratings + Poisson goal simulation + Monte Carlo season runs. "
                    "Player availability and player-level performance are not direct inputs to this model yet."
                )
                if not season_complete:
                    live_table = _final_table(league, season)
                    if not live_table.empty:
                        section_heading("📊 Live league table · actual results")
                        live_view = live_table[[
                            "position", "team_name", "played", "wins", "draws", "losses",
                            "goals_for", "goals_against", "goal_difference", "points",
                        ]].rename(columns={
                            "position": "Pos", "team_name": "Club", "played": "P",
                            "wins": "W", "draws": "D", "losses": "L",
                            "goals_for": "GF", "goals_against": "GA",
                            "goal_difference": "GD", "points": "Pts",
                        })
                        render_table(live_view, 470)
                title_odds = fair_decimal_odds(title_pick.p_title)
                st.caption(
                    f"Model-implied fair title odds for {title_pick.team_name}: "
                    f"{title_odds:.2f}" if title_odds is not None else "Title probability is zero; fair odds are undefined."
                )

                section_heading("Club-by-club outlook")
                st.caption("Expected points are the average across all simulated finishes. The three percentages show how often each outcome occurred.")
                render_table(_probability_table(simulation), 600)

                section_heading("Compare the race")
                race_tab_labels = ["Win the title", "Finish top four", "Finish bottom three"]
                race_tabs = st.tabs(race_tab_labels, key="bmi_season_outlook_tabs", on_change="rerun")
                capture_tab_selection("bmi_season_outlook_tabs", race_tab_labels)
                title_tab, top4_tab, bottom_tab = race_tabs
                with title_tab:
                    _probability_chart(simulation, "p_title", "Title probability", "#d71920")
                with top4_tab:
                    _probability_chart(simulation, "p_top4", "Top-four probability", "#2f6f9f")
                with bottom_tab:
                    _probability_chart(simulation, "p_relegation", "Relegation probability", "#e3a12f")

                section_heading("🎮 Next matchday · scouting board")
                upcoming = query_df(
                    """SELECT m.match_id,m.matchday,m.kickoff_utc,
                              ht.team_name AS home_team,at.team_name AS away_team,
                              p.p_home,p.p_draw,p.p_away,p.predicted_home_goals,p.predicted_away_goals
                       FROM fact_match m
                       JOIN dim_team ht ON ht.team_id=m.home_team_id
                       JOIN dim_team at ON at.team_id=m.away_team_id
                       LEFT JOIN model_prediction p ON p.match_id=m.match_id
                       WHERE m.league_shortcut=:league AND m.season_start_year=:season
                         AND NOT m.is_finished AND m.kickoff_utc >= NOW() - INTERVAL '12 hours'
                       ORDER BY m.kickoff_utc,m.match_id LIMIT 8""",
                    {"league": league, "season": season},
                )
                if not upcoming.empty:
                    board = upcoming.copy()
                    board["Kickoff"] = pd.to_datetime(board.kickoff_utc, utc=True, errors="coerce").dt.strftime("%a %d %b · %H:%M UTC")
                    board["Fixture"] = board.home_team + "  vs  " + board.away_team
                    for field, label in (("p_home", "Home win"), ("p_draw", "Draw"), ("p_away", "Away win")):
                        board[label] = pd.to_numeric(board[field], errors="coerce").map(lambda value: f"{value:.1%}" if pd.notna(value) else "—")
                    board["Home fair odds"] = pd.to_numeric(board.p_home, errors="coerce").map(lambda value: f"{1/value:.2f}" if pd.notna(value) and value > 0 else "—")
                    board["Draw fair odds"] = pd.to_numeric(board.p_draw, errors="coerce").map(lambda value: f"{1/value:.2f}" if pd.notna(value) and value > 0 else "—")
                    board["Away fair odds"] = pd.to_numeric(board.p_away, errors="coerce").map(lambda value: f"{1/value:.2f}" if pd.notna(value) and value > 0 else "—")
                    render_table(board[["matchday", "Kickoff", "Fixture", "Home win", "Draw", "Away win", "Home fair odds", "Draw fair odds", "Away fair odds"]].rename(columns={"matchday": "Matchday"}), 350)
                    st.caption("Fair odds are the reciprocal of model probabilities, with no bookmaker margin. They are model estimates, not live betting prices.")
                else:
                    st.info("No upcoming fixtures with a model prediction are available for this selection.")

                history = query_df(
                    """SELECT t.team_name,s.as_of_matchday,s.p_title,s.p_top4,s.p_relegation
                       FROM sim_results s JOIN dim_team t USING(team_id)
                       WHERE s.league_shortcut=:league AND s.season_start_year=:season
                         AND s.as_of_matchday <= :latest_visible_day
                       ORDER BY s.as_of_matchday""",
                    {"league": league, "season": season, "latest_visible_day": max(day_options)},
                )
                if not history.empty:
                    preferred = str(title_pick.team_name)
                    team_names = sorted(history.team_name.dropna().unique().tolist())
                    default_index = team_names.index(preferred) if preferred in team_names else 0
                    section_heading("Follow one club through the season")
                    tracked = st.selectbox("Choose a club", team_names, index=default_index, key="race_team")
                    track = history.loc[history.team_name == tracked].sort_values("as_of_matchday").copy()
                    if not track.empty:
                        track["Title chance"] = track.p_title.astype(float) * 100
                        track["Top-four chance"] = track.p_top4.astype(float) * 100
                        track["Bottom-three risk"] = track.p_relegation.astype(float) * 100
                        track_long = track.melt(
                            id_vars=["as_of_matchday"],
                            value_vars=["Title chance", "Top-four chance", "Bottom-three risk"],
                            var_name="Outcome", value_name="Chance (%)",
                        )
                        trajectory = px.line(
                            track_long, x="as_of_matchday", y="Chance (%)", color="Outcome", markers=True,
                            color_discrete_map={"Title chance": "#d71920", "Top-four chance": "#2f6f9f", "Bottom-three risk": "#e3a12f"},
                            labels={"as_of_matchday": "Matchday"},
                        )
                        trajectory.update_yaxes(range=[0, 100], ticksuffix="%")
                        trajectory.update_layout(height=410, margin=dict(l=24, r=24, t=24, b=36))
                        render_chart(trajectory, 410)

                section_heading("🎯 Manager mode · change the next result")
                if season_complete or day != current_day:
                    st.info("Manager mode is available on the latest live forecast snapshot. Select the latest completed matchday to play a what-if scenario.")
                else:
                    manager_names = simulation.team_name.dropna().astype(str).tolist()
                    manager_default = manager_names.index(str(title_pick.team_name)) if str(title_pick.team_name) in manager_names else 0
                    manager_team = st.selectbox("Choose your club", manager_names, index=manager_default, key="season_manager_club")
                    manager_id = int(simulation.loc[simulation.team_name == manager_team, "team_id"].iloc[0])
                    manager_fixtures = query_df(
                        """SELECT m.match_id,m.matchday,m.kickoff_utc,m.home_team_id,m.away_team_id,
                                  ht.team_name AS home_team,at.team_name AS away_team
                           FROM fact_match m
                           JOIN dim_team ht ON ht.team_id=m.home_team_id
                           JOIN dim_team at ON at.team_id=m.away_team_id
                           WHERE m.league_shortcut=:league AND m.season_start_year=:season
                             AND NOT m.is_finished AND m.kickoff_utc >= NOW() - INTERVAL '12 hours'
                             AND (m.home_team_id=:team_id OR m.away_team_id=:team_id)
                           ORDER BY m.kickoff_utc,m.match_id LIMIT 6""",
                        {"league": league, "season": season, "team_id": manager_id},
                    )
                    if manager_fixtures.empty:
                        st.info("No upcoming fixture is available for this club in the current schedule.")
                    else:
                        fixture_labels = {
                            int(row.match_id): f"MD {int(row.matchday)} · {row.home_team} vs {row.away_team}"
                            for row in manager_fixtures.itertuples(index=False)
                        }
                        selected_fixture_id = st.selectbox(
                            "Choose the next fixture",
                            manager_fixtures.match_id.astype(int).tolist(),
                            format_func=lambda value: fixture_labels[int(value)],
                            key="season_manager_fixture",
                        )
                        selected_fixture = manager_fixtures.loc[manager_fixtures.match_id.astype(int) == int(selected_fixture_id)].iloc[0]
                        club_is_home = int(selected_fixture.home_team_id) == manager_id
                        scenario_outcome = st.radio(
                            f"What happens to {manager_team}?",
                            ["Win", "Draw", "Loss"],
                            horizontal=True,
                            key="season_manager_outcome",
                        )
                        if st.button("▶ Simulate this season scenario", key="season_manager_run", type="primary"):
                            forced_score = manager_scenario_scoreline(club_is_home, scenario_outcome)
                            scenario_runs = int(simulation.n_sims.max())
                            with st.spinner(f"Replaying the remaining season {scenario_runs:,} times..."):
                                scenario_frame = simulate_from_database(
                                    engine(), league, int(season), int(day),
                                    n_sims=scenario_runs,
                                    seed=42 + int(day),
                                    forced_results={int(selected_fixture_id): forced_score},
                                )
                            baseline_row = simulation.loc[simulation.team_id.astype(int) == manager_id].iloc[0]
                            scenario_row = scenario_frame.loc[scenario_frame.team_id.astype(int) == manager_id].iloc[0]
                            metric_cards([
                                ("Expected final points", f"{float(scenario_row.expected_points):.1f}", f"{float(scenario_row.expected_points) - float(baseline_row.expected_points):+.1f} vs current forecast"),
                                ("Title chance", f"{float(scenario_row.p_title):.1%}", f"{(float(scenario_row.p_title) - float(baseline_row.p_title))*100:+.1f} percentage points"),
                                ("Top-four chance", f"{float(scenario_row.p_top4):.1%}", f"{(float(scenario_row.p_top4) - float(baseline_row.p_top4))*100:+.1f} percentage points"),
                                ("Bottom-three risk", f"{float(scenario_row.p_relegation):.1%}", f"{(float(scenario_row.p_relegation) - float(baseline_row.p_relegation))*100:+.1f} percentage points"),
                            ])
                            st.caption(
                                f"Scenario locked: {selected_fixture.home_team} {forced_score[0]}–{forced_score[1]} {selected_fixture.away_team}. "
                                "This representative scoreline stands in for the selected Win/Draw/Loss outcome; it is not an exact score prediction. "
                                "This is a temporary what-if calculation only; no match result or database record was changed."
                            )
            else:
                st.info("No club probabilities were saved for this matchday. Select another snapshot or rerun the season-simulation pipeline.")

        with st.expander("What do these numbers mean?"):
            st.markdown(
                "- **Win the title:** how often a club finished 1st in the simulated seasons.\n"
                "- **Finish top four:** how often it finished 1st–4th.\n"
                "- **Finish bottom three:** how often it finished in the last three places; this is the model's risk measure, not a statement about a specific relegation rule.\n"
                "- **Average final points:** the mean final points across the simulations, not a guaranteed total."
            )
