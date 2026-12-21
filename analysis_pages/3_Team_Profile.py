from __future__ import annotations

import html

import pandas as pd
import plotly.express as px
import streamlit as st

from app_pages.common import (
    available_leagues,
    available_seasons,
    analysis_panel,
    definition_strip,
    metric_cards,
    page_header,
    query_df,
    render_chart,
    render_table,
    require_database,
    season_label,
    section_heading,
)


page_header(
    "Team Profile",
    "A deeper club view: current-season performance, form, venue splits, scoring patterns, fixtures and historical strength.",
    "CLUB PERFORMANCE",
)


def _safe_int(value, default: int = 0) -> int:
    try:
        return int(value) if pd.notna(value) else default
    except (TypeError, ValueError):
        return default


def _season_team_options(league: str, season: int) -> pd.DataFrame:
    return query_df(
        """SELECT DISTINCT t.team_id,
               COALESCE(NULLIF(BTRIM(r.team_name),''),t.team_name) AS team_name,
               COALESCE(NULLIF(BTRIM(t.icon_url),''),NULLIF(BTRIM(r.team_icon_url),'')) AS icon_url,
               COALESCE(NULLIF(BTRIM(r.tla),''),NULLIF(BTRIM(t.tla),'')) AS tla,
               COALESCE(NULLIF(BTRIM(r.team_group_name),''),NULLIF(BTRIM(t.team_group_name),'')) AS team_group_name
        FROM fact_match m
        JOIN dim_team t ON t.team_id IN (m.home_team_id,m.away_team_id)
        LEFT JOIN ref_available_team r
          ON r.team_id=t.team_id AND r.league_shortcut=m.league_shortcut
         AND r.season_start_year=m.season_start_year
        WHERE m.league_shortcut=:league AND m.season_start_year=:season
        ORDER BY team_name""",
        {"league": league, "season": season},
    )


def _season_table(league: str, season: int) -> pd.DataFrame:
    return query_df(
        """WITH totals AS (
            SELECT league_shortcut,season_start_year,team_id,
                   COUNT(*)::int AS played,
                   COUNT(*) FILTER (WHERE result='W')::int AS wins,
                   COUNT(*) FILTER (WHERE result='D')::int AS draws,
                   COUNT(*) FILTER (WHERE result='L')::int AS losses,
                   SUM(goals_for)::int AS goals_for,
                   SUM(goals_against)::int AS goals_against,
                   SUM(goals_for-goals_against)::int AS goal_difference,
                   SUM(points)::int AS points,
                   COUNT(*) FILTER (WHERE goals_against=0)::int AS clean_sheets,
                   COUNT(*) FILTER (WHERE goals_for=0)::int AS failed_to_score,
                   SUM(points)::numeric / NULLIF(COUNT(*),0) AS points_per_match
            FROM fact_team_match
            WHERE league_shortcut=:league AND season_start_year=:season
            GROUP BY league_shortcut,season_start_year,team_id
        ), ranked AS (
            SELECT *,RANK() OVER (
                PARTITION BY league_shortcut,season_start_year
                ORDER BY points DESC,goal_difference DESC,goals_for DESC
            ) AS position
            FROM totals
        )
        SELECT * FROM ranked ORDER BY position,team_id""",
        {"league": league, "season": season},
    )


def _season_data_audit(league: str, season: int, team_id: int) -> pd.DataFrame:
    return query_df(
        """SELECT COUNT(*)::int AS fixtures,
              COUNT(*) FILTER (WHERE is_finished)::int AS finished,
              COUNT(*) FILTER (WHERE is_finished AND home_goals_ft IS NOT NULL
                                                AND away_goals_ft IS NOT NULL)::int AS scored_finished
        FROM fact_match
        WHERE league_shortcut=:league AND season_start_year=:season
          AND (home_team_id=:team OR away_team_id=:team)""",
        {"league": league, "season": season, "team": team_id},
    )


def _recent_results(league: str, season: int, team_id: int) -> pd.DataFrame:
    return query_df(
        """SELECT t.match_id,t.kickoff_utc,t.matchday,
               o.team_name AS opponent,
               CASE WHEN t.is_home THEN 'Home' ELSE 'Away' END AS venue,
               t.goals_for,t.goals_against,t.result,t.points
        FROM fact_team_match t
        JOIN dim_team o ON o.team_id=t.opponent_team_id
        WHERE t.league_shortcut=:league AND t.season_start_year=:season AND t.team_id=:team
        ORDER BY t.kickoff_utc DESC,t.match_id DESC LIMIT 10""",
        {"league": league, "season": season, "team": team_id},
    )


def _upcoming_fixtures(league: str, season: int, team_id: int) -> pd.DataFrame:
    return query_df(
        """SELECT m.kickoff_utc,m.matchday,
               CASE WHEN m.home_team_id=:team THEN 'Home' ELSE 'Away' END AS venue,
               o.team_name AS opponent,
               v.stadium,v.city
        FROM fact_match m
        JOIN dim_team o ON o.team_id=CASE WHEN m.home_team_id=:team
                                          THEN m.away_team_id ELSE m.home_team_id END
        LEFT JOIN dim_venue v ON v.venue_id=m.venue_id
        WHERE m.league_shortcut=:league AND m.season_start_year=:season
          AND (m.home_team_id=:team OR m.away_team_id=:team)
          AND NOT m.is_finished
        ORDER BY m.kickoff_utc,m.match_id LIMIT 5""",
        {"league": league, "season": season, "team": team_id},
    )


def _venue_splits(league: str, season: int, team_id: int) -> pd.DataFrame:
    return query_df(
        """SELECT CASE WHEN is_home THEN 'Home' ELSE 'Away' END AS venue,
               COUNT(*)::int AS played,
               COUNT(*) FILTER (WHERE result='W')::int AS wins,
               COUNT(*) FILTER (WHERE result='D')::int AS draws,
               COUNT(*) FILTER (WHERE result='L')::int AS losses,
               SUM(points)::int AS points,
               ROUND(AVG(points)::numeric,2) AS points_per_match,
               SUM(goals_for)::int AS goals_for,
               SUM(goals_against)::int AS goals_against,
               COUNT(*) FILTER (WHERE goals_against=0)::int AS clean_sheets
        FROM fact_team_match
        WHERE league_shortcut=:league AND season_start_year=:season AND team_id=:team
        GROUP BY is_home ORDER BY is_home DESC""",
        {"league": league, "season": season, "team": team_id},
    )


def _scorers(league: str, season: int, team_id: int) -> pd.DataFrame:
    return query_df(
        """SELECT COALESCE(NULLIF(BTRIM(g.scorer_name),''),'Unknown scorer') AS player,
               COUNT(*)::int AS recorded_goals,
               COUNT(*) FILTER (WHERE g.is_penalty)::int AS penalties,
               COUNT(*) FILTER (WHERE g.is_overtime)::int AS extra_time_goals
        FROM fact_goal g
        JOIN fact_match m USING(match_id)
        WHERE m.league_shortcut=:league AND m.season_start_year=:season
          AND g.scoring_team_id=:team AND NOT g.is_own_goal
        GROUP BY 1 ORDER BY recorded_goals DESC,player LIMIT 12""",
        {"league": league, "season": season, "team": team_id},
    )


def _goal_timing(league: str, season: int, team_id: int) -> pd.DataFrame:
    return query_df(
        """SELECT CASE
                 WHEN g.is_overtime THEN 'Extra time'
                 WHEN g.minute BETWEEN 0 AND 15 THEN '00–15'
                 WHEN g.minute BETWEEN 16 AND 30 THEN '16–30'
                 WHEN g.minute BETWEEN 31 AND 45 THEN '31–45'
                 WHEN g.minute BETWEEN 46 AND 60 THEN '46–60'
                 WHEN g.minute BETWEEN 61 AND 75 THEN '61–75'
                 WHEN g.minute >= 76 THEN '76+'
                 ELSE 'Minute unavailable' END AS period,
               COUNT(*)::int AS goals
        FROM fact_goal g
        JOIN fact_match m USING(match_id)
        WHERE m.league_shortcut=:league AND m.season_start_year=:season
          AND g.scoring_team_id=:team AND NOT g.is_own_goal
        GROUP BY 1
        ORDER BY MIN(CASE
          WHEN g.is_overtime THEN 7
          WHEN g.minute BETWEEN 0 AND 15 THEN 1
          WHEN g.minute BETWEEN 16 AND 30 THEN 2
          WHEN g.minute BETWEEN 31 AND 45 THEN 3
          WHEN g.minute BETWEEN 46 AND 60 THEN 4
          WHEN g.minute BETWEEN 61 AND 75 THEN 5
          WHEN g.minute >= 76 THEN 6
          ELSE 8 END)""",
        {"league": league, "season": season, "team": team_id},
    )


def _season_history(league: str, team_id: int) -> pd.DataFrame:
    return query_df(
        """WITH totals AS (
            SELECT league_shortcut,season_start_year,team_id,
                   COUNT(*)::int AS played,
                   COUNT(*) FILTER (WHERE result='W')::int AS wins,
                   COUNT(*) FILTER (WHERE result='D')::int AS draws,
                   COUNT(*) FILTER (WHERE result='L')::int AS losses,
                   SUM(goals_for)::int AS goals_for,
                   SUM(goals_against)::int AS goals_against,
                   SUM(goals_for-goals_against)::int AS goal_difference,
                   SUM(points)::int AS points
            FROM fact_team_match WHERE league_shortcut=:league
            GROUP BY league_shortcut,season_start_year,team_id
        ), ranked AS (
            SELECT *,RANK() OVER (
                PARTITION BY league_shortcut,season_start_year
                ORDER BY points DESC,goal_difference DESC,goals_for DESC
            ) AS position
            FROM totals
        )
        SELECT season_start_year,position,played,wins,draws,losses,
               goals_for,goals_against,goal_difference,points
        FROM ranked WHERE team_id=:team ORDER BY season_start_year""",
        {"league": league, "team": team_id},
    )


def _elo_history(league: str, team_id: int) -> pd.DataFrame:
    return query_df(
        """SELECT m.kickoff_utc,m.season_start_year,e.rating_after
        FROM elo_rating e JOIN fact_match m USING(match_id)
        WHERE e.team_id=:team AND m.league_shortcut=:league
        ORDER BY m.kickoff_utc,m.match_id""",
        {"league": league, "team": team_id},
    )


if require_database():
    leagues = available_leagues()
    if leagues.empty:
        st.info("No competitions are available in the database.")
    else:
        league_names = leagues.set_index("league_shortcut").league_name.to_dict()
        with st.container(border=True):
            c1, c2, c3 = st.columns([1, 1.1, 1.2])
            league = c1.selectbox(
                "Competition", leagues.league_shortcut.tolist(),
                format_func=lambda value: league_names.get(value, value), key="tp_league_v19",
            )
            seasons = available_seasons(league)
            if not seasons:
                st.info("No seasons are available for this competition.")
                st.stop()
            season = c2.selectbox(
                "Season focus", seasons, format_func=season_label,
                key="tp_season_v19",
            )
            teams = _season_team_options(league, int(season))
            if teams.empty:
                st.info("No clubs are attached to fixtures in this season.")
                st.stop()
            team_ids = teams.team_id.astype(int).tolist()
            team_id = c3.selectbox(
                "Club", team_ids,
                format_func=lambda value: teams.set_index("team_id").loc[value, "team_name"],
                key="tp_team_v19",
            )

        selected = teams.loc[teams.team_id.astype(int) == int(team_id)].iloc[0]
        team_name = str(selected.team_name)
        icon_url = selected.icon_url if pd.notna(selected.icon_url) else None
        team_group = selected.team_group_name if pd.notna(selected.team_group_name) else None
        tla = selected.tla if pd.notna(selected.tla) else None

        with st.container(border=True):
            logo_col, name_col = st.columns([0.11, 0.89])
            with logo_col:
                if icon_url and str(icon_url).strip():
                    st.image(str(icon_url), width=76)
                else:
                    st.markdown("<div class='bmi-kpi' style='text-align:center;font-size:2.1rem'>⚽</div>", unsafe_allow_html=True)
            with name_col:
                identity = [league_names.get(league, league), season_label(season)]
                if team_group:
                    identity.append(str(team_group))
                if tla:
                    identity.append(str(tla).upper())
                st.markdown(
                    f"<div class='bmi-profile-hero'><div style='font-size:1.25rem;font-weight:850;color:#14243a'>{html.escape(team_name)}</div>"
                    f"<div style='font-size:.78rem;color:#718096;margin-top:.2rem'>{html.escape(' · '.join(identity))}</div>"
                    "<div style='font-size:.7rem;color:#b51219;font-weight:800;letter-spacing:.08em;margin-top:.35rem'>SEASON PROFILE</div></div>",
                    unsafe_allow_html=True,
                )
                st.caption("Completed league matches only · official squad/fitness data is not inferred")

        table = _season_table(league, int(season))
        selected_rows = table.loc[table.team_id.astype(int) == int(team_id)] if not table.empty else table
        season_row = selected_rows.iloc[0] if not selected_rows.empty else None
        audit = _season_data_audit(league, int(season), int(team_id))
        audit_row = audit.iloc[0] if not audit.empty else None
        recent = _recent_results(league, int(season), int(team_id))
        split = _venue_splits(league, int(season), int(team_id))
        upcoming = _upcoming_fixtures(league, int(season), int(team_id))
        scorers = _scorers(league, int(season), int(team_id))
        goal_timing = _goal_timing(league, int(season), int(team_id))
        history = _season_history(league, int(team_id))
        elo = _elo_history(league, int(team_id))

        if season_row is None:
            played = wins = draws = losses = goals_for = goals_against = points = 0
            goal_difference = 0
            clean_sheets = failed_to_score = 0
            ppg = None
            position = "—"
        else:
            played = _safe_int(season_row.played)
            wins = _safe_int(season_row.wins)
            draws = _safe_int(season_row.draws)
            losses = _safe_int(season_row.losses)
            goals_for = _safe_int(season_row.goals_for)
            goals_against = _safe_int(season_row.goals_against)
            goal_difference = _safe_int(season_row.goal_difference)
            points = _safe_int(season_row.points)
            clean_sheets = _safe_int(season_row.clean_sheets)
            failed_to_score = _safe_int(season_row.failed_to_score)
            ppg = float(season_row.points_per_match) if pd.notna(season_row.points_per_match) else None
            position = str(_safe_int(season_row.position))
        has_season_data = season_row is not None and played > 0

        season_elo = elo.loc[elo.season_start_year.astype(int) == int(season)] if not elo.empty else elo
        latest_elo = float(season_elo.rating_after.iloc[-1]) if not season_elo.empty else None
        all_time_elo = float(elo.rating_after.iloc[-1]) if not elo.empty else None
        recent_points = _safe_int(recent.points.sum()) if not recent.empty else 0
        recent_record = "—"
        if not recent.empty:
            recent_record = (
                f"{int((recent.result == 'W').sum())}/"
                f"{int((recent.result == 'D').sum())}/"
                f"{int((recent.result == 'L').sum())}"
            )

        metric_cards([
            ("League position", position if has_season_data else "—", f"{season_label(season)} · current recorded table"),
            ("Points", str(points) if has_season_data else "—", f"{ppg:.2f} per match" if has_season_data and ppg is not None else "No completed scored matches recorded"),
            ("Season record · W/D/L", f"{wins}/{draws}/{losses}" if has_season_data else "—", f"{played} matches played" if has_season_data else "No season record available"),
            ("Goals · GF/GA", f"{goals_for}/{goals_against}" if has_season_data else "—", f"Goal difference {goal_difference:+d}" if has_season_data else "No season goal totals available"),
            ("Latest Elo", f"{latest_elo:.0f}" if latest_elo is not None else "Not rated", "Selected season only"),
            ("Last 10 · points", str(recent_points) if not recent.empty else "—", f"W/D/L {recent_record}"),
            ("Clean sheets", str(clean_sheets) if has_season_data else "—", f"Failed to score: {failed_to_score}" if has_season_data else "No season record available"),
            ("All-time latest Elo", f"{all_time_elo:.0f}" if all_time_elo is not None else "N/A", "Most recent available model rating"),
        ])

        if season_row is None or played == 0:
            finished = _safe_int(audit_row.finished) if audit_row is not None else 0
            scored_finished = _safe_int(audit_row.scored_finished) if audit_row is not None else 0
            fixture_count = _safe_int(audit_row.fixtures) if audit_row is not None else 0
            if scored_finished:
                st.warning(
                    f"Data check: {scored_finished} completed, scored fixtures are linked to {team_name} in "
                    f"{season_label(season)}, but no team-season rows were returned. The season KPIs are being "
                    "withheld rather than shown as real zeroes. Check the fact_team_match view and the team-to-fixture mapping."
                )
            elif fixture_count:
                st.info(
                    f"{team_name} has {fixture_count} fixtures in {season_label(season)}; "
                    f"{finished} are marked finished, but no completed scored results are currently available for this club."
                )
            else:
                st.info("No club fixtures are available for this season selection.")

        recent_wins = int((recent.result == "W").sum()) if not recent.empty else 0
        recent_draws = int((recent.result == "D").sum()) if not recent.empty else 0
        recent_losses = int((recent.result == "L").sum()) if not recent.empty else 0
        home_rows = split.loc[split.venue == "Home"] if not split.empty else split
        away_rows = split.loc[split.venue == "Away"] if not split.empty else split
        home_ppm = float(home_rows.points_per_match.iloc[0]) if not home_rows.empty and pd.notna(home_rows.points_per_match.iloc[0]) else None
        away_ppm = float(away_rows.points_per_match.iloc[0]) if not away_rows.empty and pd.notna(away_rows.points_per_match.iloc[0]) else None
        venue_gap = home_ppm - away_ppm if home_ppm is not None and away_ppm is not None else None
        recent_goal_difference = int((recent.goals_for - recent.goals_against).sum()) if not recent.empty else 0
        season_summary = (
            f"The selected season records {played} matches, {points} points and a goal difference of {goal_difference:+d}."
            if has_season_data else
            f"No completed, scored team-match records are available for {team_name} in {season_label(season)} yet. "
            "Season totals are withheld rather than displayed as zeroes."
        )
        recent_summary = (
            f"Across the last {len(recent)} recorded matches, {team_name} earned {recent_points} points "
            f"with a goal difference of {recent_goal_difference:+d}. "
            if not recent.empty else "No recent completed results are available. "
        )
        analysis_panel(
            f"Recent performance: {team_name}",
            recent_summary + season_summary,
            [
                f"Last-ten record: {recent_wins} wins, {recent_draws} draws and {recent_losses} losses.",
                f"Home points per match: {home_ppm:.2f}." if home_ppm is not None else "No home split is available yet.",
                f"Away points per match: {away_ppm:.2f}." if away_ppm is not None else "No away split is available yet.",
                f"Home/away points-per-match gap: {venue_gap:+.2f}." if venue_gap is not None else "A home/away comparison is not yet available.",
            ],
            "Season totals use completed scored fixtures. Elo is modelled separately; scorer and goal-minute data depend on source event coverage.",
        )
        definition_strip([
            ("W/D/L", "Wins, draws and losses from the club's perspective."),
            ("PPM", "Total points divided by completed matches."),
            ("Elo", "A modelled strength rating; unavailable is not treated as zero."),
            ("Goal events", "Scorer and minute details are shown only where source attribution exists."),
        ])

        if not recent.empty:
            recent_ascending = recent.sort_values(["kickoff_utc", "match_id"]).copy()
            form_html = "".join(
                f'<span class="bmi-form-chip bmi-form-{html.escape(str(result).lower())}" title="{html.escape(str(result))}">{html.escape(str(result))}</span>'
                for result in recent_ascending.result.tolist()
            )
            st.markdown(
                f'<div class="bmi-section"><div class="bmi-section-title">Recent form</div>'
                f'<div class="bmi-section-subtitle">Last {len(recent)} completed matches · oldest to newest</div>'
                f'<div class="bmi-form-strip">{form_html}</div></div>',
                unsafe_allow_html=True,
            )
            last5 = recent.head(5)
            previous5 = recent.iloc[5:10]
            last5_ppm = float(last5.points.mean()) if not last5.empty else 0.0
            prev5_ppm = float(previous5.points.mean()) if not previous5.empty else None
            if prev5_ppm is not None:
                trend = "improved" if last5_ppm > prev5_ppm else "declined" if last5_ppm < prev5_ppm else "held steady"
                st.caption(
                    f"Last five: {last5_ppm:.2f} points per match; "
                    f"previous five: {prev5_ppm:.2f}. Recent points pace has {trend}."
                )

        section_heading("Season performance", "The live season record, built from completed and scored club fixtures.")
        if not table.empty:
            league_table = table.copy()
            league_table["club"] = league_table.team_id.map(
                teams.set_index("team_id").team_name.to_dict()
            ).fillna(league_table.team_id.astype(str))
            league_table = league_table[[
                "position", "club", "played", "wins", "draws", "losses",
                "goals_for", "goals_against", "goal_difference", "points", "points_per_match",
            ]].copy()
            league_table.columns = ["Pos", "Club", "P", "W", "D", "L", "GF", "GA", "GD", "Pts", "PPM"]
            render_table(league_table, 420)
        else:
            st.info("No completed, scored club results are available to build the selected-season table.")

        col1, col2 = st.columns([1.15, 1])
        with col1:
            section_heading("Home vs away", "Compare results, scoring and clean sheets at each venue.")
            if not split.empty:
                split_view = split[[
                    "venue", "played", "wins", "draws", "losses", "points",
                    "points_per_match", "goals_for", "goals_against", "clean_sheets",
                ]].copy()
                split_view.columns = ["Venue", "P", "W", "D", "L", "Pts", "Pts / match", "GF", "GA", "Clean sheets"]
                render_table(split_view, 230)
                fig = px.bar(
                    split, x="venue", y="points_per_match", color="venue",
                    color_discrete_map={"Home": "#d71920", "Away": "#2f6f9f"},
                    labels={"venue": "Venue", "points_per_match": "Points per match"},
                )
                fig.update_layout(showlegend=False)
                render_chart(fig, 260)
            else:
                st.info("Home and away splits will appear after the club has completed a scored match.")
        with col2:
            section_heading("Goal profile", "Recorded goal events credited to this club; missing event attribution is not inferred.")
            if not goal_timing.empty:
                fig = px.bar(
                    goal_timing, x="period", y="goals",
                    labels={"period": "Match period", "goals": "Recorded goals"},
                    color="goals", color_continuous_scale=["#f7c4c6", "#d71920"],
                )
                fig.update_layout(coloraxis_showscale=False)
                render_chart(fig, 260)
            else:
                st.info("No attributable goal-minute events are available for this club and season.")

        col1, col2 = st.columns([1.15, 1])
        with col1:
            section_heading("Last 10 results", "Opponent, venue, scoreline and points from the club's perspective.")
            if not recent.empty:
                display = recent.copy()
                display["Date"] = pd.to_datetime(display.kickoff_utc).dt.strftime("%d %b %Y")
                display["Score"] = display.goals_for.astype(int).astype(str) + "–" + display.goals_against.astype(int).astype(str)
                display["Matchday"] = display.matchday.map(lambda value: f"MD {int(value)}" if pd.notna(value) else "—")
                display = display[["Date", "Matchday", "opponent", "venue", "Score", "result", "points"]]
                display.columns = ["Date", "Matchday", "Opponent", "Venue", "Score", "Result", "Pts"]
                render_table(display, 365)
            else:
                st.info("No completed results are available for this club in the selected season.")
        with col2:
            section_heading("Upcoming fixtures", "The next five uncompleted fixtures currently in the database.")
            if not upcoming.empty:
                display = upcoming.copy()
                display["Kickoff"] = pd.to_datetime(display.kickoff_utc).dt.strftime("%d %b · %H:%M UTC")
                display["Matchday"] = display.matchday.map(lambda value: f"MD {int(value)}" if pd.notna(value) else "—")
                display["Venue details"] = display[["stadium", "city"]].fillna("").agg(", ".join, axis=1).str.strip(", ")
                display = display[["Kickoff", "Matchday", "venue", "opponent", "Venue details"]]
                display.columns = ["Kickoff", "Matchday", "Home/Away", "Opponent", "Stadium / city"]
                render_table(display, 365)
            else:
                st.info("There are no uncompleted future fixtures for this club in the selected season.")

        col1, col2 = st.columns([1.1, 1])
        with col1:
            section_heading("Scoring contributors", "Goal-event scorers only; this is not a complete registered squad list.")
            if not scorers.empty:
                render_table(scorers.rename(columns={
                    "player": "Player", "recorded_goals": "Goals",
                    "penalties": "Penalties", "extra_time_goals": "Extra-time goals",
                }), 320)
            else:
                st.info("No scorer-attributed goal events are available for this selection.")
        with col2:
            section_heading("Season-by-season record", "League performance across every season stored for this club.")
            if not history.empty:
                display = history.copy()
                display["Season"] = display.season_start_year.map(season_label)
                display = display[[
                    "Season", "position", "played", "wins", "draws", "losses",
                    "goals_for", "goals_against", "goal_difference", "points",
                ]]
                display.columns = ["Season", "Pos", "P", "W", "D", "L", "GF", "GA", "GD", "Pts"]
                render_table(display.sort_values("Season", ascending=False), 320)
            else:
                st.info("No historical season records are available for this club.")

        section_heading("Elo trajectory", "Historical rating after each match. Ratings are model outputs, not official league statistics.")
        if not elo.empty:
            fig = px.line(
                elo, x="kickoff_utc", y="rating_after", color="season_start_year",
                labels={"kickoff_utc": "Match date", "rating_after": "Elo rating", "season_start_year": "Season"},
            )
            fig.update_traces(line=dict(width=2))
            render_chart(fig, 410)
        else:
            st.info("No Elo history is available for this club.")

        with st.expander("How to read this profile"):
            st.markdown(
                "- **League position and points** are calculated from completed, scored fixtures in the selected season.\n"
                "- **Home/away splits** compare the club's own results at each venue; they do not adjust for opponent strength.\n"
                "- **Scoring contributors and goal timing** use recorded goal events. They may be incomplete when the source does not identify a scorer, team or minute.\n"
                "- **Elo** is calculated by the project's rating model. A missing rating for the selected season means the model has not produced a rating observation for that season; it is not treated as zero.\n"
                "- **Upcoming fixtures** are uncompleted fixtures currently stored by the data pipeline."
            )
