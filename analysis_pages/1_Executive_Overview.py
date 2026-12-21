"""League-wide executive briefing for Bundesliga Match Intelligence.

The page is designed for competition/league executives. It prioritises the
health of the competition, competitive balance, sporting output, player
productivity, fixture operations, historical context and data confidence.
It deliberately does not invent commercial or financial metrics that are not
present in the warehouse.
"""
from __future__ import annotations

import html

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from app_pages.sidebar_tabs import capture_tab_selection

from app_pages.common import (
    available_leagues,
    available_seasons,
    analysis_panel,
    metric_cards,
    page_header,
    query_df,
    render_chart,
    render_table,
    require_database,
    season_label,
    section_heading,
)

RED = "#d71920"
NAVY = "#183451"
BLUE = "#2f6f9f"
GREEN = "#18865b"
GOLD = "#e3a12f"
MUTED = "#8794a5"

EXECUTIVE_CSS = """
<style>
.bmi-exec-hero{position:relative;overflow:hidden;border-radius:16px;padding:1.2rem 1.45rem;margin:.2rem 0 1rem;background:linear-gradient(112deg,#0e2037 0%,#173a59 62%,#185347 100%);color:#fff}
.bmi-exec-hero:after{content:"";position:absolute;right:-70px;top:-150px;width:320px;height:320px;border:30px solid rgba(255,255,255,.055);border-radius:50%;pointer-events:none}
.bmi-exec-kicker{color:#b8c9d9;font-size:.64rem;font-weight:900;letter-spacing:.19em;text-transform:uppercase}
.bmi-exec-title{color:#fff;font-size:1.55rem;line-height:1.1;font-weight:900;letter-spacing:-.035em;margin:.28rem 0 .42rem}
.bmi-exec-summary{color:#d3dfeb;font-size:.85rem;line-height:1.58;max-width:1150px}
.bmi-exec-meta{display:flex;gap:.45rem;flex-wrap:wrap;margin-top:.72rem}
.bmi-exec-tag{border:1px solid rgba(255,255,255,.22);background:rgba(255,255,255,.08);border-radius:7px;padding:.28rem .55rem;color:#fff;font-size:.67rem;font-weight:800;letter-spacing:.035em}
.bmi-exec-note{border-left:4px solid #d71920;background:#f6f8fb;border-top:1px solid #e1e7ef;border-right:1px solid #e1e7ef;border-bottom:1px solid #e1e7ef;border-radius:9px;padding:.72rem .9rem;color:#48586d;font-size:.76rem;line-height:1.5;margin:.65rem 0 .9rem}
.bmi-exec-tab-note{color:#78869a;font-size:.75rem;margin:-.2rem 0 .55rem}
.bmi-exec-foot{font-size:.72rem;color:#748297;line-height:1.5;margin:.45rem 0 .8rem}
@media(max-width:720px){.bmi-exec-title{font-size:1.25rem}.bmi-exec-hero{padding:1rem}}
</style>
"""


def _number(value: object, default: float = 0.0) -> float:
    if value is None or pd.isna(value):
        return default
    return float(value)


def _integer(value: object, default: int = 0) -> int:
    try:
        return int(value) if pd.notna(value) else default
    except (TypeError, ValueError):
        return default


def _date_label(value: object) -> str:
    if value is None or pd.isna(value):
        return "—"
    parsed = pd.to_datetime(value, utc=True, errors="coerce")
    return parsed.strftime("%d %b %Y") if pd.notna(parsed) else "—"


def _show_score_table(frame: pd.DataFrame, height: int = 360) -> None:
    if frame.empty:
        st.info("No completed full-time results are available for this selection.")
        return
    view = frame.copy()
    view["Date"] = view["match_date"].map(_date_label)
    view["Score"] = view["home_goals_ft"].astype(int).astype(str) + "–" + view["away_goals_ft"].astype(int).astype(str)
    keep = ["Date", "matchday", "home_team", "Score", "away_team"]
    if "total_goals" in view.columns:
        keep.append("total_goals")
    if "goal_margin" in view.columns:
        keep.append("goal_margin")
    view = view[keep]
    labels = ["Date", "MD", "Home", "Score", "Away"]
    if "total_goals" in keep:
        labels.append("Goals")
    if "goal_margin" in keep:
        labels.append("Margin")
    view.columns = labels
    render_table(view, height)


page_header(
    "Executive Overview",
    "A league-wide briefing on competition health, competitive balance, sporting performance, player output, fixture operations and data confidence.",
    "BUNDESLIGA · LEAGUE EXECUTIVE INTELLIGENCE",
)
st.markdown(EXECUTIVE_CSS, unsafe_allow_html=True)

if require_database():
    leagues = available_leagues()
    if leagues.empty:
        st.warning("No competition data is available in the warehouse yet.")
    else:
        league_names = leagues.set_index("league_shortcut").league_name.to_dict()
        with st.container(border=True):
            filter_left, filter_right = st.columns([1, 1])
            league = filter_left.selectbox(
                "Competition", leagues.league_shortcut.tolist(),
                format_func=lambda value: league_names[value], key="overview_league",
            )
            seasons_available = available_seasons(league)
            season = (
                filter_right.selectbox(
                    "Season focus", seasons_available,
                    format_func=season_label, key="overview_season",
                )
                if seasons_available else None
            )

        if season is None:
            st.info("No seasons are available for the selected competition.")
        else:
            params = {"league": league, "season": int(season)}
            season_title = season_label(int(season))
            league_title = str(league_names.get(league, league))

            season_stats = query_df(
                """SELECT COUNT(*)::int AS fixtures,
                          COUNT(*) FILTER (WHERE is_finished)::int AS completed_fixtures,
                          COUNT(*) FILTER (WHERE is_finished AND home_goals_ft IS NOT NULL
                                           AND away_goals_ft IS NOT NULL)::int AS scored_fixtures,
                          COALESCE(SUM(home_goals_ft + away_goals_ft) FILTER (
                              WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL),0)::int AS goals,
                          AVG(home_goals_ft + away_goals_ft) FILTER (
                              WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL) AS goals_per_match,
                          AVG(home_goals_ft) FILTER (
                              WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL) AS home_goals_per_match,
                          AVG(away_goals_ft) FILTER (
                              WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL) AS away_goals_per_match,
                          COUNT(*) FILTER (WHERE is_finished AND home_goals_ft > away_goals_ft)::int AS home_wins,
                          COUNT(*) FILTER (WHERE is_finished AND home_goals_ft = away_goals_ft)::int AS draws,
                          COUNT(*) FILTER (WHERE is_finished AND home_goals_ft < away_goals_ft)::int AS away_wins,
                          COUNT(*) FILTER (WHERE is_finished AND home_goals_ft > 0 AND away_goals_ft > 0)::int AS btts_matches,
                          COUNT(*) FILTER (WHERE is_finished AND (home_goals_ft = 0 OR away_goals_ft = 0))::int AS clean_sheet_matches
                   FROM fact_match
                   WHERE league_shortcut=:league AND season_start_year=:season""",
                params,
            ).iloc[0]

            team_table = query_df(
                """SELECT s.position, s.team_id, t.team_name, s.played, s.wins, s.draws, s.losses,
                          s.goals_for, s.goals_against, s.goal_difference, s.points,
                          s.home_points, s.away_points,
                          ROUND(s.points::numeric / NULLIF(s.played,0),2) AS points_per_match,
                          ROUND(s.goals_for::numeric / NULLIF(s.played,0),2) AS goals_for_per_match,
                          ROUND(s.goals_against::numeric / NULLIF(s.played,0),2) AS goals_against_per_match
                   FROM mart_team_season s
                   JOIN dim_team t USING(team_id)
                   WHERE s.league_shortcut=:league AND s.season_start_year=:season
                   ORDER BY s.position, t.team_name""",
                params,
            )

            fixtures = _integer(season_stats.fixtures)
            completed = _integer(season_stats.scored_fixtures)
            finished_flagged = _integer(season_stats.completed_fixtures)
            goals = _integer(season_stats.goals)
            completion = 100.0 * completed / max(1, fixtures)
            progress = min(1.0, max(0.0, completed / max(1, fixtures)))
            gpm = _number(season_stats.goals_per_match)
            home_wins = _integer(season_stats.home_wins)
            draws = _integer(season_stats.draws)
            away_wins = _integer(season_stats.away_wins)
            result_total = max(1, home_wins + draws + away_wins)
            home_pct = 100.0 * home_wins / result_total
            draw_pct = 100.0 * draws / result_total
            away_pct = 100.0 * away_wins / result_total
            btts_pct = 100.0 * _integer(season_stats.btts_matches) / result_total
            clean_sheet_pct = 100.0 * _integer(season_stats.clean_sheet_matches) / result_total

            trends = query_df(
                """SELECT season_start_year, total_matches, finished_matches, scored_matches,
                          total_goals, goals_per_match, home_win_pct, draw_pct, away_win_pct
                   FROM mart_season_summary
                   WHERE league_shortcut=:league
                   ORDER BY season_start_year""",
                {"league": league},
            )

            leader = team_table.iloc[0] if not team_table.empty else None
            runner_up = team_table.iloc[1] if len(team_table) > 1 else None
            leader_gap = (
                _integer(leader.points) - _integer(runner_up.points)
                if leader is not None and runner_up is not None else 0
            )
            top4_gap = (
                _integer(team_table.iloc[3].points) - _integer(team_table.iloc[4].points)
                if len(team_table) >= 5 else None
            )
            points_std = float(pd.to_numeric(team_table.points, errors="coerce").std(ddof=0)) if not team_table.empty else 0.0

            if not trends.empty:
                historic = trends.loc[trends.season_start_year != int(season)].copy()
                if historic.empty:
                    historic = trends.copy()
                historic_matches = max(1, int(pd.to_numeric(historic.finished_matches, errors="coerce").fillna(0).sum()))
                archive_goals = float(
                    (pd.to_numeric(historic.goals_per_match, errors="coerce").fillna(0)
                     * pd.to_numeric(historic.finished_matches, errors="coerce").fillna(0)).sum()
                    / historic_matches
                )
                archive_home = float(
                    (pd.to_numeric(historic.home_win_pct, errors="coerce").fillna(0)
                     * pd.to_numeric(historic.finished_matches, errors="coerce").fillna(0)).sum()
                    / historic_matches
                )
                rank_pool = trends.loc[trends.scored_matches.fillna(0).gt(0)].copy()
                scoring_rank = (
                    int(rank_pool.goals_per_match.rank(method="min", ascending=False)
                        .loc[rank_pool.season_start_year == int(season)].iloc[0])
                    if (rank_pool.season_start_year == int(season)).any() else None
                )
                scoring_delta = gpm - archive_goals
            else:
                archive_goals = 0.0
                archive_home = 0.0
                scoring_rank = None
                scoring_delta = 0.0

            # One concise executive readout, with every statement calculated from the selected data.
            if leader is not None:
                competition_line = (
                    f"{leader.team_name} leads the table on {_integer(leader.points)} points"
                    + (f", {leader_gap} point(s) clear of second place." if runner_up is not None else ".")
                )
            else:
                competition_line = "The standings mart has no rows for this selection yet."
            archive_line = (
                f"Scoring is {abs(scoring_delta):.2f} goals per match {('above' if scoring_delta >= 0 else 'below')} "
                f"the match-weighted archive average of {archive_goals:.2f}."
                if not trends.empty else "No historical season baseline is available yet."
            )
            executive_summary = (
                f"{league_title} · {season_title}: {completed:,} of {fixtures:,} fixtures have full-time scores "
                f"({completion:.1f}% of the schedule). The competition has recorded {goals:,} goals at "
                f"{gpm:.2f} per scored match. {competition_line} {archive_line}"
            )
            st.markdown(
                f'<div class="bmi-exec-hero"><div class="bmi-exec-kicker">LEAGUE EXECUTIVE BRIEFING</div>'
                f'<div class="bmi-exec-title">Competition health & sporting performance</div>'
                f'<div class="bmi-exec-summary">{html.escape(executive_summary)}</div>'
                f'<div class="bmi-exec-meta"><span class="bmi-exec-tag">{html.escape(league_title)}</span>'
                f'<span class="bmi-exec-tag">{html.escape(season_title)}</span>'
                f'<span class="bmi-exec-tag">{len(team_table):,} clubs in standings</span>'
                f'<span class="bmi-exec-tag">{finished_flagged:,} fixtures marked finished</span></div></div>',
                unsafe_allow_html=True,
            )

            metric_cards([
                ("Scored fixtures", f"{completed:,} / {fixtures:,}", f"{completion:.1f}% schedule coverage"),
                ("Goals recorded", f"{goals:,}", "From completed full-time scores"),
                ("Goals per match", f"{gpm:.2f}", "Both teams combined"),
                ("Both teams scored", f"{btts_pct:.1f}%", "Share of scored fixtures"),
                ("Home / draw / away", f"{home_pct:.0f} / {draw_pct:.0f} / {away_pct:.0f}%", "Result distribution"),
            ])
            st.progress(progress, text=f"Season completion · {completion:.1f}% of scheduled fixtures have full-time scores")
            st.markdown(
                '<div class="bmi-exec-note"><strong>Executive scope:</strong> this briefing reports sporting and competition operations available in the current warehouse. Commercial revenue, broadcast rights, sponsorship, ticket sales, transfer fees and wage data are not currently available and are not estimated.</div>',
                unsafe_allow_html=True,
            )

            exec_tab_labels = ["Competition pulse", "Competitive balance", "Club & player performance",
                               "Matchday operations", "Historical context & governance"]
            exec_tabs = st.tabs(exec_tab_labels, key="bmi_executive_overview_tabs", on_change="rerun")
            capture_tab_selection("bmi_executive_overview_tabs", exec_tab_labels)
            pulse_tab, balance_tab, performance_tab, operations_tab, history_tab = exec_tabs

            # ------------------------------------------------------------------
            # 1. Competition pulse: season output and the shape of match results.
            # ------------------------------------------------------------------
            with pulse_tab:
                section_heading("Competition performance", "A live read on scoring, outcomes and the way the season is developing.")
                matchday = query_df(
                    """SELECT matchday, COUNT(*) AS matches,
                              SUM(home_goals_ft + away_goals_ft) AS goals,
                              AVG(home_goals_ft + away_goals_ft) AS goals_per_match,
                              COUNT(*) FILTER (WHERE home_goals_ft > away_goals_ft) AS home_wins,
                              COUNT(*) FILTER (WHERE home_goals_ft = away_goals_ft) AS draws,
                              COUNT(*) FILTER (WHERE home_goals_ft < away_goals_ft) AS away_wins
                       FROM fact_match
                       WHERE league_shortcut=:league AND season_start_year=:season
                         AND is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL
                         AND matchday IS NOT NULL
                       GROUP BY matchday ORDER BY matchday""",
                    params,
                )
                result_counts = pd.DataFrame({
                    "Outcome": ["Home wins", "Draws", "Away wins"],
                    "Matches": [home_wins, draws, away_wins],
                })
                pulse_left, pulse_right = st.columns([1.35, 1])
                with pulse_left:
                    section_heading("Scoring by matchday", "Total goals and average goals per completed matchday fixture.")
                    if not matchday.empty:
                        fig = go.Figure()
                        fig.add_bar(x=matchday.matchday, y=matchday.goals, name="Total goals", marker_color="rgba(47,111,159,.35)", yaxis="y")
                        fig.add_scatter(x=matchday.matchday, y=matchday.goals_per_match, name="Goals / match", mode="lines+markers",
                                        line=dict(color=RED, width=3), marker=dict(size=7), yaxis="y2",
                                        customdata=matchday[["matches"]],
                                        hovertemplate="Matchday %{x}<br>Goals / match: %{y:.2f}<br>Completed fixtures: %{customdata[0]}<extra></extra>")
                        fig.update_layout(yaxis=dict(title="Total goals", rangemode="tozero"),
                                          yaxis2=dict(title="Goals / match", overlaying="y", side="right", rangemode="tozero"),
                                          legend=dict(orientation="h", y=1.12), bargap=.22)
                        render_chart(fig, 390)
                    else:
                        st.info("No completed matchday-level score data is available.")
                with pulse_right:
                    section_heading("Result distribution", "How often home wins, draws and away wins occur.")
                    fig = px.pie(result_counts, names="Outcome", values="Matches", hole=.62, color="Outcome",
                                 color_discrete_map={"Home wins": RED, "Draws": GOLD, "Away wins": BLUE})
                    fig.update_traces(textposition="inside", textinfo="percent+value", sort=False)
                    render_chart(fig, 390)

                section_heading("Scoring fingerprint", "Match goal totals, scoreline patterns and the timing of recorded goal events.")
                goal_totals = query_df(
                    """SELECT home_goals_ft + away_goals_ft AS total_goals, COUNT(*) AS matches
                       FROM fact_match
                       WHERE league_shortcut=:league AND season_start_year=:season
                         AND is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL
                       GROUP BY home_goals_ft + away_goals_ft ORDER BY total_goals""",
                    params,
                )
                scorelines = query_df(
                    """SELECT LEAST(home_goals_ft,5) AS home_goals, LEAST(away_goals_ft,5) AS away_goals, COUNT(*) AS matches
                       FROM fact_match
                       WHERE league_shortcut=:league AND season_start_year=:season
                         AND is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL
                       GROUP BY LEAST(home_goals_ft,5), LEAST(away_goals_ft,5)""",
                    params,
                )
                goal_timing = query_df(
                    """SELECT CASE WHEN g.minute IS NULL THEN 'Unknown'
                                    WHEN g.minute <= 15 THEN '01–15' WHEN g.minute <= 30 THEN '16–30'
                                    WHEN g.minute <= 45 THEN '31–45' WHEN g.minute <= 60 THEN '46–60'
                                    WHEN g.minute <= 75 THEN '61–75' WHEN g.minute <= 90 THEN '76–90' ELSE '91+' END AS minute_period,
                              COUNT(*) AS goals, COUNT(*) FILTER (WHERE g.is_penalty) AS penalties,
                              COUNT(*) FILTER (WHERE g.is_own_goal) AS own_goals,
                              MIN(COALESCE(g.minute,999)) AS sort_order
                       FROM fact_goal g JOIN fact_match m USING(match_id)
                       WHERE m.league_shortcut=:league AND m.season_start_year=:season AND m.is_finished
                       GROUP BY minute_period ORDER BY sort_order""",
                    params,
                )
                fp_left, fp_right = st.columns(2)
                with fp_left:
                    section_heading("Goals per match distribution", "Completed matches grouped by total full-time goals.")
                    if not goal_totals.empty:
                        dist = goal_totals.copy()
                        dist["goal_band"] = dist.total_goals.apply(lambda value: "6+" if int(value) >= 6 else str(int(value)))
                        bands = dist.groupby("goal_band", as_index=False).matches.sum()
                        order = [str(i) for i in range(6)] + ["6+"]
                        bands["goal_band"] = pd.Categorical(bands.goal_band, categories=order, ordered=True)
                        bands = bands.sort_values("goal_band")
                        fig = px.bar(bands, x="goal_band", y="matches", text="matches", color="goal_band",
                                     color_discrete_sequence=["#dce6f0", "#c5d7e8", "#93b4d1", "#5d8db5", BLUE, RED, "#8f1720"],
                                     labels={"goal_band": "Total goals in match", "matches": "Completed matches"})
                        fig.update_layout(showlegend=False)
                        fig.update_traces(textposition="outside")
                        render_chart(fig, 340)
                    else:
                        st.info("No completed full-time scores are available.")
                with fp_right:
                    section_heading("Home vs away scoreline matrix", "Exact score combinations; five or more goals are grouped.")
                    if not scorelines.empty:
                        scorelines["home_label"] = scorelines.home_goals.map(lambda value: "5+" if int(value) == 5 else str(int(value)))
                        scorelines["away_label"] = scorelines.away_goals.map(lambda value: "5+" if int(value) == 5 else str(int(value)))
                        matrix = scorelines.pivot(index="home_label", columns="away_label", values="matches").fillna(0)
                        labels = ["0", "1", "2", "3", "4", "5+"]
                        matrix = matrix.reindex(index=labels, columns=labels, fill_value=0)
                        fig = px.imshow(matrix, text_auto=True, aspect="auto",
                                        color_continuous_scale=[[0, "#f5f7fa"], [.45, "#f2a4a7"], [1, RED]],
                                        labels={"x": "Away goals", "y": "Home goals", "color": "Matches"})
                        render_chart(fig, 340)
                    else:
                        st.info("No scoreline data is available.")

                timing_left, timing_right = st.columns([1.2, 1])
                with timing_left:
                    section_heading("Goal timing", "Recorded goal events grouped into 15-minute intervals.")
                    timed = goal_timing.loc[goal_timing.minute_period != "Unknown"].copy() if not goal_timing.empty else pd.DataFrame()
                    if not timed.empty:
                        fig = px.bar(timed, x="minute_period", y="goals", text="goals", color="goals",
                                     color_continuous_scale=[[0, "#dce6f0"], [1, RED]],
                                     labels={"minute_period": "Match minute", "goals": "Recorded goal events"})
                        fig.update_layout(showlegend=False, coloraxis_showscale=False)
                        fig.update_traces(textposition="outside")
                        render_chart(fig, 320)
                    else:
                        st.info("No timed goal events are available.")
                with timing_right:
                    known_minutes = int(timed.goals.sum()) if not timed.empty else 0
                    unknown_minutes = int(goal_timing.loc[goal_timing.minute_period == "Unknown", "goals"].sum()) if not goal_timing.empty else 0
                    total_events = known_minutes + unknown_minutes
                    penalties = int(goal_timing.penalties.sum()) if not goal_timing.empty else 0
                    own_goals = int(goal_timing.own_goals.sum()) if not goal_timing.empty else 0
                    metric_cards([
                        ("Timed goal events", f"{known_minutes:,}", f"{100 * known_minutes / max(1,total_events):.1f}% of {total_events:,} event rows"),
                        ("Penalty events", f"{penalties:,}", "Recorded penalty goals"),
                        ("Own-goal events", f"{own_goals:,}", "Recorded own goals"),
                    ])
                    st.markdown('<div class="bmi-exec-foot">Goal timing relies on event-level minute fields. Unknown minutes remain excluded from the timing chart and are included in the coverage figure.</div>', unsafe_allow_html=True)

            # ------------------------------------------------------------------
            # 2. Competitive balance, actual standings and simulated season odds.
            # ------------------------------------------------------------------
            with balance_tab:
                section_heading("Competitive balance", "How tightly the league is contested across the title, upper-table and lower-table groups.")
                if team_table.empty:
                    st.info("The team-season standings mart has no rows for this competition and season.")
                else:
                    balance_metrics = [
                        ("Leader's advantage", f"{leader_gap} pts", "Gap to second place"),
                        ("Top-four cut-line gap", f"{top4_gap} pts" if top4_gap is not None else "—", "Fourth vs fifth, where available"),
                        ("Points spread", f"{_integer(team_table.points.max()) - _integer(team_table.points.min())} pts", "First to last in current table"),
                        ("League points deviation", f"{points_std:.1f}", "Standard deviation across clubs"),
                    ]
                    metric_cards(balance_metrics)
                    balance_left, balance_right = st.columns([1.1, 1])
                    with balance_left:
                        section_heading("Complete league table", "Actual points and goal records from completed match results.")
                        table_view = team_table[["position", "team_name", "played", "wins", "draws", "losses", "goals_for", "goals_against", "goal_difference", "points", "points_per_match"]].copy()
                        table_view.columns = ["Pos", "Club", "P", "W", "D", "L", "GF", "GA", "GD", "Pts", "Pts / match"]
                        render_table(table_view, 620)
                    with balance_right:
                        section_heading("Points race and distribution", "Point totals show the spread between the top, middle and bottom of the table.")
                        points_plot = team_table.sort_values(["points", "position"], ascending=[True, False]).copy()
                        fig = px.bar(points_plot, x="points", y="team_name", orientation="h", text="points",
                                     color="position", color_continuous_scale=[[0, RED], [.5, GOLD], [1, BLUE]],
                                     labels={"points": "League points", "team_name": "Club", "position": "Table position"})
                        fig.update_layout(yaxis_title="", coloraxis_showscale=False)
                        fig.update_traces(textposition="outside")
                        render_chart(fig, 620)

                    if not trends.empty:
                        historic = trends.loc[trends.scored_matches.fillna(0).gt(0)].copy()
                        if not historic.empty:
                            scoring_rank = int(historic.goals_per_match.rank(method="min", ascending=False).loc[historic.season_start_year == int(season)].iloc[0]) if (historic.season_start_year == int(season)).any() else None
                            base_text = (
                                f"The selected season averages {gpm:.2f} goals per scored match, "
                                f"{abs(scoring_delta):.2f} {('above' if scoring_delta >= 0 else 'below')} the match-weighted archive average of {archive_goals:.2f}."
                            )
                            analysis_panel(
                                f"{season_title} compared with the archive",
                                base_text + (f" Scoring rank: {scoring_rank} of {len(historic)} loaded seasons (1 = highest scoring)." if scoring_rank is not None else "")
                                + f" Home-win share is {home_pct:.1f}% versus a match-weighted archive average of {archive_home:.1f}%.",
                            )

                section_heading("Season outlook · Monte Carlo model", "Probabilistic view of title, top-four and bottom-three outcomes, kept separate from actual standings.")
                latest_snapshot = query_df(
                    """SELECT MAX(as_of_matchday) AS latest_matchday FROM sim_results
                       WHERE league_shortcut=:league AND season_start_year=:season""",
                    params,
                )
                latest_day = latest_snapshot.iloc[0].latest_matchday if not latest_snapshot.empty else None
                is_complete = fixtures > 0 and completed >= fixtures
                if is_complete:
                    st.info("The selected season is complete. Actual final standings take precedence over simulated probabilities.")
                elif latest_day is None or pd.isna(latest_day):
                    st.info("No saved season simulation is available for this selection yet. The actual standings above remain the source of truth.")
                else:
                    forecast = query_df(
                        """SELECT s.team_id,t.team_name,s.expected_points,s.p_title,s.p_top4,s.p_relegation,s.n_sims
                           FROM sim_results s JOIN dim_team t USING(team_id)
                           WHERE s.league_shortcut=:league AND s.season_start_year=:season AND s.as_of_matchday=:day
                           ORDER BY s.p_title DESC,s.expected_points DESC""",
                        {**params, "day": int(latest_day)},
                    )
                    if forecast.empty:
                        st.info("The latest saved simulation snapshot has no team rows.")
                    else:
                        title_pick = forecast.sort_values(["p_title", "expected_points"], ascending=False).iloc[0]
                        top4_pick = forecast.sort_values(["p_top4", "expected_points"], ascending=False).iloc[0]
                        risk_pick = forecast.sort_values(["p_relegation", "expected_points"], ascending=[False, True]).iloc[0]
                        metric_cards([
                            ("Title probability leader", str(title_pick.team_name), f"{_number(title_pick.p_title):.1%} · matchday {int(latest_day)}"),
                            ("Top-four favourite", str(top4_pick.team_name), f"{_number(top4_pick.p_top4):.1%} probability"),
                            ("Highest bottom-three risk", str(risk_pick.team_name), f"{_number(risk_pick.p_relegation):.1%} probability"),
                            ("Simulation runs", f"{_integer(forecast.n_sims.max()):,}", "Per saved team snapshot"),
                        ])
                        forecast_top = forecast.sort_values("p_title", ascending=True).copy()
                        forecast_left, forecast_right = st.columns(2)
                        with forecast_left:
                            section_heading("Title probability", "Share of simulated season outcomes in which each club finishes first.")
                            fig = px.bar(forecast_top, x="p_title", y="team_name", orientation="h", text="p_title",
                                         labels={"p_title": "Title probability", "team_name": "Club"}, color="p_title",
                                         color_continuous_scale=[[0, "#dce6f0"], [1, RED]])
                            fig.update_xaxes(tickformat=".0%", range=[0, 1])
                            fig.update_layout(yaxis_title="", coloraxis_showscale=False)
                            render_chart(fig, 490)
                        with forecast_right:
                            section_heading("Bottom-three probability", "Share of simulated outcomes in which each club finishes in the bottom three.")
                            bottom = forecast.sort_values("p_relegation", ascending=True).copy()
                            fig = px.bar(bottom, x="p_relegation", y="team_name", orientation="h", text="p_relegation",
                                         labels={"p_relegation": "Bottom-three probability", "team_name": "Club"}, color="p_relegation",
                                         color_continuous_scale=[[0, "#dce6f0"], [1, GOLD]])
                            fig.update_xaxes(tickformat=".0%", range=[0, 1])
                            fig.update_layout(yaxis_title="", coloraxis_showscale=False)
                            render_chart(fig, 490)
                        forecast_view = forecast[["team_name", "expected_points", "p_title", "p_top4", "p_relegation", "n_sims"]].copy()
                        forecast_view.columns = ["Club", "Expected points", "Title %", "Top four %", "Bottom three %", "Runs"]
                        for col in ["Title %", "Top four %", "Bottom three %"]:
                            forecast_view[col] = pd.to_numeric(forecast_view[col], errors="coerce").map(lambda x: f"{x:.1%}" if pd.notna(x) else "—")
                        render_table(forecast_view, 440)
                        st.caption("Forecast engine: Elo ratings, Poisson goal simulation and Monte Carlo season runs. Probabilities are estimates, not guarantees; player availability and player-level performance are not direct inputs to this model.")

            # ------------------------------------------------------------------
            # 3. Club benchmarking and player contribution, not club-card tiles.
            # ------------------------------------------------------------------
            with performance_tab:
                section_heading("Club performance map · benchmarking", "Compare clubs by output and efficiency rather than presenting a wall of club cards.")
                if not team_table.empty:
                    plot_df = team_table.copy()
                    plot_df["Points per match"] = pd.to_numeric(plot_df.points_per_match, errors="coerce")
                    plot_df["Goals scored / match"] = pd.to_numeric(plot_df.goals_for_per_match, errors="coerce")
                    plot_df["Goals conceded / match"] = pd.to_numeric(plot_df.goals_against_per_match, errors="coerce")
                    plot_df["Club"] = plot_df.team_name
                    bm_left, bm_right = st.columns([1.15, 1])
                    with bm_left:
                        section_heading("Attack vs defence", "Strong attacks plot to the right; stronger defensive records plot higher.")
                        fig = px.scatter(
                            plot_df, x="Goals scored / match", y="Goals conceded / match",
                            size="points", color="Points per match", text="Club", hover_name="Club",
                            hover_data={"Position": plot_df.position, "Played": plot_df.played,
                                        "Points": plot_df.points, "Goal difference": plot_df.goal_difference},
                            color_continuous_scale=[[0, "#dce6f0"], [.55, BLUE], [1, RED]],
                            labels={"Points per match": "Points / match"},
                        )
                        fig.add_vline(x=float(plot_df["Goals scored / match"].mean()), line_dash="dot", line_color=MUTED)
                        fig.add_hline(y=float(plot_df["Goals conceded / match"].mean()), line_dash="dot", line_color=MUTED)
                        fig.update_yaxes(autorange="reversed")
                        fig.update_traces(textposition="top center", textfont=dict(size=9))
                        render_chart(fig, 480)
                    with bm_right:
                        section_heading("Home vs away points", "A club's points split can reveal where its season performance is being built.")
                        venue = team_table[["team_name", "home_points", "away_points"]].copy()
                        venue = venue.sort_values("home_points", ascending=True)
                        fig = go.Figure()
                        fig.add_bar(x=venue.home_points, y=venue.team_name, name="Home points", orientation="h", marker_color=RED)
                        fig.add_bar(x=venue.away_points, y=venue.team_name, name="Away points", orientation="h", marker_color=BLUE)
                        fig.update_layout(barmode="stack", yaxis_title="", xaxis_title="Points accumulated")
                        render_chart(fig, 480)

                section_heading("Player productivity · recorded goal events", "Scorer output is based on named non-own-goal events; it is not a complete measure of player contribution.")
                scorers = query_df(
                    """SELECT COALESCE(NULLIF(BTRIM(g.scorer_name),''),'Unknown scorer') AS player_name,
                              COUNT(*)::int AS goals,
                              COUNT(*) FILTER (WHERE g.is_penalty)::int AS penalties,
                              COUNT(DISTINCT g.match_id)::int AS scoring_matches,
                              ROUND(100.0 * COUNT(*) FILTER (WHERE g.is_penalty) / NULLIF(COUNT(*),0),1) AS penalty_share
                       FROM fact_goal g JOIN fact_match m USING(match_id)
                       WHERE m.league_shortcut=:league AND m.season_start_year=:season
                         AND NOT g.is_own_goal AND NULLIF(BTRIM(g.scorer_name),'') IS NOT NULL
                       GROUP BY COALESCE(NULLIF(BTRIM(g.scorer_name),''),'Unknown scorer')
                       ORDER BY goals DESC, player_name""",
                    params,
                )
                if not scorers.empty:
                    total_known_goals = int(scorers.goals.sum())
                    top5_goals = int(scorers.head(5).goals.sum())
                    top5_share = 100.0 * top5_goals / max(1, total_known_goals)
                    metric_cards([
                        ("Identified scorers", f"{len(scorers):,}", "Distinct names in event records"),
                        ("Named goal events", f"{total_known_goals:,}", "Non-own-goal records"),
                        ("Top-five scorer share", f"{top5_share:.1f}%", "Share among the 20 displayed scorer leaders"),
                        ("Current top scorer", str(scorers.iloc[0].player_name), f"{_integer(scorers.iloc[0].goals)} goals"),
                    ])
                    scorer_left, scorer_right = st.columns([1.2, 1])
                    with scorer_left:
                        top = scorers.head(15).sort_values("goals", ascending=True)
                        fig = px.bar(top, x="goals", y="player_name", orientation="h", text="goals",
                                     color="penalty_share", color_continuous_scale=[[0, "#b8d7c7"], [1, GREEN]],
                                     labels={"goals": "Recorded goals", "player_name": "Player", "penalty_share": "Penalty share %"})
                        fig.update_traces(textposition="outside")
                        fig.update_layout(yaxis_title="", coloraxis_colorbar_title="Penalty %")
                        render_chart(fig, 470)
                    with scorer_right:
                        view = scorers[["player_name", "goals", "penalties", "scoring_matches", "penalty_share"]].copy()
                        view.columns = ["Player", "Goals", "Pens", "Scoring matches", "Penalty %"]
                        render_table(view, 470)
                    st.caption("Scorer totals are event counts, not per-90 rates. Assists, full player appearances and complete squad availability are not available in the current OpenLigaDB-based warehouse.")
                else:
                    st.info("No named scorer event rows are available for this season.")

            # ------------------------------------------------------------------
            # 4. Fixture operations and matchday delivery.
            # ------------------------------------------------------------------
            with operations_tab:
                section_heading("Matchday operations", "Track schedule delivery, unresolved fixtures, recent results and the next published programme.")
                matchday_status = query_df(
                    """SELECT matchday, COUNT(*)::int AS fixtures,
                              COUNT(*) FILTER (WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL)::int AS completed,
                              COUNT(*) FILTER (WHERE NOT is_finished)::int AS unfinished,
                              MIN(kickoff_utc) FILTER (WHERE NOT is_finished) AS next_kickoff
                       FROM fact_match
                       WHERE league_shortcut=:league AND season_start_year=:season AND matchday IS NOT NULL
                       GROUP BY matchday ORDER BY matchday""",
                    params,
                )
                if not matchday_status.empty:
                    chart_data = matchday_status.melt(id_vars="matchday", value_vars=["completed", "unfinished"],
                                                      var_name="status", value_name="fixture_count")
                    chart_data["status"] = chart_data.status.map({"completed": "Completed", "unfinished": "Not completed"})
                    fig = px.bar(chart_data, x="matchday", y="fixture_count", color="status", barmode="stack",
                                 color_discrete_map={"Completed": GREEN, "Not completed": GOLD},
                                 labels={"matchday": "Matchday", "fixture_count": "Fixtures", "status": "Status"})
                    render_chart(fig, 360)
                    pending = int(matchday_status.unfinished.sum())
                    past_dated = query_df(
                        """SELECT COUNT(*)::int AS n FROM fact_match
                           WHERE league_shortcut=:league AND season_start_year=:season
                             AND NOT is_finished AND kickoff_utc < NOW() - INTERVAL '12 hours'""",
                        params,
                    ).iloc[0].n
                    metric_cards([
                        ("Fixtures not completed", f"{pending:,}", "Not marked finished in source"),
                        ("Past-dated unfinished", f"{_integer(past_dated):,}", "Operational review candidate"),
                        ("Latest scheduled round", str(_integer(matchday_status.matchday.max())), "Highest matchday in the data"),
                    ])
                    st.caption("Past-dated unfinished fixtures are flagged for review only; the source does not identify whether each item is postponed, abandoned or awaiting a result update.")

                upcoming = query_df(
                    """SELECT m.matchday, m.kickoff_utc, ht.team_name AS home_team, at.team_name AS away_team,
                              p.p_home, p.p_draw, p.p_away, p.predicted_home_goals, p.predicted_away_goals
                       FROM fact_match m
                       JOIN dim_team ht ON ht.team_id=m.home_team_id
                       JOIN dim_team at ON at.team_id=m.away_team_id
                       LEFT JOIN model_prediction p ON p.match_id=m.match_id
                       WHERE m.league_shortcut=:league AND m.season_start_year=:season
                         AND NOT m.is_finished AND m.kickoff_utc >= NOW() - INTERVAL '12 hours'
                       ORDER BY m.kickoff_utc,m.match_id LIMIT 12""",
                    params,
                )
                latest_results = query_df(
                    """SELECT m.kickoff_utc AS match_date, m.matchday, ht.team_name AS home_team,
                              m.home_goals_ft, m.away_goals_ft, at.team_name AS away_team,
                              (m.home_goals_ft + m.away_goals_ft) AS total_goals
                       FROM fact_match m
                       JOIN dim_team ht ON ht.team_id=m.home_team_id
                       JOIN dim_team at ON at.team_id=m.away_team_id
                       WHERE m.league_shortcut=:league AND m.season_start_year=:season
                         AND m.is_finished AND m.home_goals_ft IS NOT NULL AND m.away_goals_ft IS NOT NULL
                       ORDER BY m.kickoff_utc DESC,m.match_id DESC LIMIT 8""",
                    params,
                )
                ops_left, ops_right = st.columns(2)
                with ops_left:
                    section_heading("Upcoming fixtures", "Next scheduled fixtures; model probabilities appear only where a prediction row exists.")
                    if not upcoming.empty:
                        display = upcoming.copy()
                        dates = pd.to_datetime(display.kickoff_utc, utc=True, errors="coerce")
                        display["Kick-off (IST)"] = dates.dt.tz_convert("Asia/Kolkata").dt.strftime("%d %b · %H:%M")
                        display["Model 1X2"] = display.apply(
                            lambda r: f"{_number(r.p_home):.0%} / {_number(r.p_draw):.0%} / {_number(r.p_away):.0%}"
                            if pd.notna(r.p_home) and pd.notna(r.p_draw) and pd.notna(r.p_away) else "—",
                            axis=1,
                        )
                        display = display[["matchday", "Kick-off (IST)", "home_team", "away_team", "Model 1X2"]]
                        display.columns = ["MD", "Kick-off (IST)", "Home", "Away", "Model H/D/A"]
                        render_table(display, 410)
                    else:
                        st.info("No upcoming fixtures are currently available in the selected season data.")
                with ops_right:
                    section_heading("Latest completed results", "Most recently completed matches in the selected competition.")
                    _show_score_table(latest_results, 410)

                section_heading("Fixture spotlight", "The highest-scoring fixtures and the widest winning margins recorded this season.")
                top_matches = query_df(
                    """SELECT m.kickoff_utc AS match_date, m.matchday, ht.team_name AS home_team,
                              m.home_goals_ft, m.away_goals_ft, at.team_name AS away_team,
                              (m.home_goals_ft + m.away_goals_ft) AS total_goals
                       FROM fact_match m JOIN dim_team ht ON ht.team_id=m.home_team_id
                       JOIN dim_team at ON at.team_id=m.away_team_id
                       WHERE m.league_shortcut=:league AND m.season_start_year=:season
                         AND m.is_finished AND m.home_goals_ft IS NOT NULL AND m.away_goals_ft IS NOT NULL
                       ORDER BY total_goals DESC, ABS(m.home_goals_ft-m.away_goals_ft) DESC, match_date LIMIT 8""",
                    params,
                )
                margins = query_df(
                    """SELECT m.kickoff_utc AS match_date, m.matchday, ht.team_name AS home_team,
                              m.home_goals_ft, m.away_goals_ft, at.team_name AS away_team,
                              (m.home_goals_ft + m.away_goals_ft) AS total_goals
                       FROM fact_match m JOIN dim_team ht ON ht.team_id=m.home_team_id
                       JOIN dim_team at ON at.team_id=m.away_team_id
                       WHERE m.league_shortcut=:league AND m.season_start_year=:season
                         AND m.is_finished AND m.home_goals_ft IS NOT NULL AND m.away_goals_ft IS NOT NULL
                       ORDER BY ABS(m.home_goals_ft-m.away_goals_ft) DESC, total_goals DESC, match_date LIMIT 8""",
                    params,
                )
                spot_left, spot_right = st.columns(2)
                with spot_left:
                    section_heading("Highest-scoring matches")
                    _show_score_table(top_matches, 330)
                with spot_right:
                    section_heading("Largest winning margins")
                    _show_score_table(margins, 330)

            # ------------------------------------------------------------------
            # 5. Long-run league performance and data governance readiness.
            # ------------------------------------------------------------------
            with history_tab:
                section_heading("Historical league context", "Place this season's sporting profile against all loaded seasons in the selected competition.")
                if not trends.empty:
                    trend_view = trends.copy()
                    trend_view["season"] = trend_view.season_start_year.map(season_label)
                    archive_total_matches = _integer(pd.to_numeric(trend_view.total_matches, errors="coerce").fillna(0).sum())
                    archive_finished_matches = _integer(pd.to_numeric(trend_view.finished_matches, errors="coerce").fillna(0).sum())
                    archive_total_goals = _integer(pd.to_numeric(trend_view.total_goals, errors="coerce").fillna(0).sum())
                    section_heading("League performance trends", "Long-run scoring intensity and result balance across the loaded archive.")
                    metric_cards([
                        ("Matches in archive", f"{archive_total_matches:,}", "All loaded seasons"),
                        ("Completed matches", f"{archive_finished_matches:,}", f"{100 * archive_finished_matches / max(1, archive_total_matches):.1f}% of listed fixtures"),
                        ("Recorded goals", f"{archive_total_goals:,}", "From full-time match scores"),
                        ("Archive goals / match", f"{_number(trend_view.goals_per_match.mean()):.2f}", "Season-average reference"),
                    ])
                    hist_left, hist_right = st.columns([1.2, 1])
                    with hist_left:
                        section_heading("Scoring across seasons", "Average goals per completed match, season by season.")
                        fig = px.area(trend_view, x="season_start_year", y="goals_per_match", markers=True,
                                      labels={"season_start_year": "Season", "goals_per_match": "Goals / match"})
                        fig.update_traces(line_color=RED, fillcolor="rgba(215,25,32,.10)", marker=dict(size=6, color=RED))
                        fig.add_vline(x=int(season), line_dash="dot", line_color=NAVY, annotation_text="Selected season")
                        render_chart(fig, 370)
                    with hist_right:
                        section_heading("Result mix over time", "Home-win, draw and away-win share in each season.")
                        outcome_history = trend_view.melt(id_vars=["season_start_year"],
                                                          value_vars=["home_win_pct", "draw_pct", "away_win_pct"],
                                                          var_name="outcome", value_name="rate")
                        outcome_history["outcome"] = outcome_history.outcome.map({
                            "home_win_pct": "Home win", "draw_pct": "Draw", "away_win_pct": "Away win"})
                        fig = px.line(outcome_history, x="season_start_year", y="rate", color="outcome", markers=True,
                                      color_discrete_map={"Home win": RED, "Draw": GOLD, "Away win": BLUE},
                                      labels={"season_start_year": "Season", "rate": "Share of results", "outcome": "Outcome"})
                        fig.update_yaxes(ticksuffix="%")
                        fig.add_vline(x=int(season), line_dash="dot", line_color=NAVY)
                        render_chart(fig, 370)

                    display = trend_view[["season", "total_matches", "finished_matches", "scored_matches", "total_goals",
                                          "goals_per_match", "home_win_pct", "draw_pct", "away_win_pct"]].copy()
                    display.columns = ["Season", "Fixtures", "Finished", "Scored", "Goals", "Goals / match", "Home win %", "Draw %", "Away win %"]
                    with st.expander("Full archive season comparison", expanded=False):
                        render_table(display, 420)
                else:
                    st.info("No historical season aggregates are available yet.")

                section_heading("Data confidence & pipeline status", "Executives should be able to see the freshness and limitations behind the sporting readouts.")
                etl = query_df(
                    """SELECT COUNT(*)::int AS runs,
                              COUNT(*) FILTER (WHERE status='SUCCESS')::int AS successful,
                              COUNT(*) FILTER (WHERE status='FAILED')::int AS failed,
                              MAX(finished_at) AS last_finished
                       FROM etl_run_log""",
                ).iloc[0]
                dq = query_df(
                    """SELECT COUNT(*)::int AS checks,
                              COUNT(*) FILTER (WHERE severity='ERROR' AND NOT passed)::int AS failed_errors,
                              COUNT(*) FILTER (WHERE severity='WARN' AND NOT passed)::int AS failed_warnings,
                              COUNT(*) FILTER (WHERE passed)::int AS passed_checks
                       FROM dq_results""",
                ).iloc[0]
                event_quality = query_df(
                    """SELECT COUNT(*)::int AS goal_events,
                              COUNT(*) FILTER (WHERE minute IS NULL)::int AS missing_minutes,
                              COUNT(*) FILTER (WHERE scorer_id IS NULL OR scorer_id=0 OR NULLIF(BTRIM(scorer_name),'') IS NULL)::int AS missing_scorers
                       FROM fact_goal g JOIN fact_match m USING(match_id)
                       WHERE m.league_shortcut=:league AND m.season_start_year=:season""",
                    params,
                ).iloc[0]
                last_run = _date_label(etl.last_finished)
                metric_cards([
                    ("Pipeline runs on record", f"{_integer(etl.runs):,}", f"{_integer(etl.successful):,} successful · {_integer(etl.failed):,} failed"),
                    ("Last completed pipeline", last_run, "Most recent ETL finish time"),
                    ("Quality checks on record", f"{_integer(dq.checks):,}", f"{_integer(dq.passed_checks):,} passed"),
                    ("Failed ERROR checks", f"{_integer(dq.failed_errors):,}", "Should be investigated before publication"),
                    ("Failed WARN checks", f"{_integer(dq.failed_warnings):,}", "Documented source limitations"),
                ])
                event_count = _integer(event_quality.goal_events)
                missing_minute_pct = 100.0 * _integer(event_quality.missing_minutes) / max(1, event_count)
                missing_scorer_pct = 100.0 * _integer(event_quality.missing_scorers) / max(1, event_count)
                coverage = pd.DataFrame({
                    "Field": ["Goal minute present", "Scorer identity present"],
                    "Coverage %": [100.0 - missing_minute_pct, 100.0 - missing_scorer_pct],
                })
                cov_left, cov_right = st.columns([1, 1])
                with cov_left:
                    section_heading("Goal-event field coverage", f"{event_count:,} goal-event rows in the selected season.")
                    fig = px.bar(coverage, x="Coverage %", y="Field", orientation="h", text="Coverage %",
                                 range_x=[0, 100], color="Field",
                                 color_discrete_map={"Goal minute present": BLUE, "Scorer identity present": GREEN})
                    fig.update_layout(showlegend=False, yaxis_title="")
                    fig.update_traces(texttemplate="%{text:.1f}%", textposition="inside")
                    render_chart(fig, 260)
                with cov_right:
                    section_heading("Executive data caveats")
                    caveats = [
                        f"{_integer(event_quality.missing_minutes):,} goal events have no recorded minute ({missing_minute_pct:.1f}%).",
                        f"{_integer(event_quality.missing_scorers):,} goal events have no usable scorer identity ({missing_scorer_pct:.1f}%).",
                        "Goal-event analysis should be interpreted separately from match-score totals where source-event coverage is incomplete.",
                        "The current warehouse does not contain dependable commercial, financial or workforce metrics.",
                    ]
                    for item in caveats:
                        st.markdown(f"- {item}")
                if _integer(dq.failed_errors) > 0:
                    st.error(f"There are {_integer(dq.failed_errors)} failing ERROR-severity checks on record. Review Data Health before publishing executive conclusions.")
                else:
                    st.success("No failing ERROR-severity checks are recorded in the available quality-check history. WARN findings still require disclosure.")

            # Keep the original analysis concepts discoverable in the page's language.
            st.caption("Source: PostgreSQL warehouse populated from OpenLigaDB and project-derived analytical marts. Forecasts are probabilistic; Actual completed results remain authoritative.")
