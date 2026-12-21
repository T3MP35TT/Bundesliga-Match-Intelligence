"""Visual, data-led match centre shared by Match Explorer and Matchday pages.

The source warehouse contains match scores, half-time scores, goal events,
team icon URLs, venue metadata and result-stage records. It does not contain
shots, possession, corners or line-ups, so this view never fabricates them.
"""
from __future__ import annotations

import html
from urllib.parse import urlparse

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from app_pages.common import metric_cards, query_df, render_chart, render_table, section_heading
from app_pages.sidebar_tabs import capture_tab_selection
from app_pages.sidebar_live import publish_sidebar_metrics
from app_pages.match_centre_logic import enrich_goal_events, goal_minute_label


MATCH_CENTRE_CSS = """
<style>
.bmi-mc-shell{background:linear-gradient(120deg,#10243b 0%,#173a5b 58%,#10243b 100%);border:1px solid #213d5a;border-radius:18px;padding:22px 26px 16px;color:#fff;box-shadow:0 12px 30px rgba(15,35,58,.16);margin:8px 0 14px}
.bmi-mc-top{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;color:#c7d4e3;font-size:11px;font-weight:750;letter-spacing:.12em;text-transform:uppercase}
.bmi-mc-pill{border:1px solid rgba(255,255,255,.22);border-radius:999px;padding:6px 11px;background:rgba(255,255,255,.08);letter-spacing:.06em}
.bmi-mc-pulse{display:inline-block;width:7px;height:7px;border-radius:50%;background:#55d6a4;margin-right:7px}
.bmi-mc-board{display:grid;grid-template-columns:minmax(0,1fr) minmax(160px,.68fr) minmax(0,1fr);align-items:center;gap:14px;padding:24px 0 18px}
.bmi-mc-team{display:flex;align-items:center;gap:14px;min-width:0}
.bmi-mc-team.right{justify-content:flex-end;text-align:right}
.bmi-mc-crest{width:70px;height:70px;flex:0 0 70px;border-radius:18px;background:#fff;display:flex;align-items:center;justify-content:center;overflow:hidden;box-shadow:0 5px 16px rgba(0,0,0,.16);color:#17324f;font-size:20px;font-weight:850}
.bmi-mc-crest img{width:58px;height:58px;object-fit:contain}
.bmi-mc-teamname{font-size:clamp(15px,1.5vw,21px);font-weight:800;line-height:1.18;color:#fff;overflow-wrap:anywhere}
.bmi-mc-side{font-size:10px;letter-spacing:.16em;font-weight:800;color:#9fb2c8;margin-top:7px}
.bmi-mc-score{text-align:center;white-space:nowrap}
.bmi-mc-scoreline{font-weight:900;font-size:clamp(34px,4vw,52px);line-height:1;color:#fff;letter-spacing:.02em}
.bmi-mc-scoreline span{color:#f34c59;padding:0 7px}
.bmi-mc-half{font-size:11px;color:#c4d2e1;margin-top:10px;letter-spacing:.08em}
.bmi-mc-half strong{color:#fff;margin-left:5px}
.bmi-mc-footer{border-top:1px solid rgba(255,255,255,.14);padding-top:12px;display:flex;justify-content:center;gap:10px 24px;flex-wrap:wrap;color:#c5d2df;font-size:11px}
.bmi-mc-footer b{color:#fff}
.bmi-mc-section{display:flex;align-items:center;gap:9px;margin:15px 0 8px;font-weight:800;color:#142a43;font-size:15px}
.bmi-mc-section:before{content:'';width:4px;height:17px;background:#d71920;border-radius:3px;display:inline-block}
.bmi-mc-event{border:1px solid #e4eaf1;border-radius:12px;padding:11px 13px;background:#fff;box-shadow:0 3px 10px rgba(16,36,59,.04);margin:5px 0}
.bmi-mc-event.home{border-left:4px solid #d71920}
.bmi-mc-event.away{border-left:4px solid #2875a8}
.bmi-mc-event-time{font-size:11px;font-weight:850;color:#d71920;letter-spacing:.06em}
.bmi-mc-event.away .bmi-mc-event-time{color:#2875a8}
.bmi-mc-event-scorer{font-weight:800;color:#172c44;font-size:13px;margin-top:3px}
.bmi-mc-event-meta{font-size:10px;color:#718096;margin-top:4px}
.bmi-mc-empty{border:1px dashed #cbd5e1;background:#f8fafc;border-radius:12px;padding:18px;color:#64748b;font-size:13px}
@media(max-width:700px){.bmi-mc-shell{padding:16px}.bmi-mc-board{grid-template-columns:1fr;gap:14px}.bmi-mc-team,.bmi-mc-team.right{justify-content:center;text-align:center;flex-direction:column}.bmi-mc-score{order:2}.bmi-mc-team.right{order:3}}
</style>
"""



def _safe_image_url(value) -> str | None:
    if value is None or pd.isna(value):
        return None
    url = str(value).strip()
    parsed = urlparse(url)
    return url if parsed.scheme == "https" and parsed.netloc else None


def _crest_html(team_name: str, image_url: str | None) -> str:
    initials = "".join(part[0] for part in str(team_name).replace("&", " ").split()[:2]).upper() or "FC"
    if image_url:
        content = f'<img src="{html.escape(image_url, quote=True)}" alt="{html.escape(team_name, quote=True)}">'
    else:
        content = html.escape(initials)
    return f'<div class="bmi-mc-crest">{content}</div>'


def _scoreline_chart(events: pd.DataFrame, home_name: str, away_name: str, home_final, away_final):
    scored = events.dropna(subset=["minute", "score_home_after", "score_away_after"]).copy()
    if scored.empty:
        return None
    scored = scored.sort_values(["minute", "goal_id"])
    end_minute = max(90, int(scored.minute.max()))
    x_values = [0] + scored.minute.astype(int).tolist() + [end_minute]
    home_values = [0] + scored.score_home_after.astype(int).tolist() + [int(home_final) if pd.notna(home_final) else int(scored.score_home_after.iloc[-1])]
    away_values = [0] + scored.score_away_after.astype(int).tolist() + [int(away_final) if pd.notna(away_final) else int(scored.score_away_after.iloc[-1])]
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=x_values, y=home_values, name=home_name, mode="lines+markers",
        line=dict(color="#d71920", width=3, shape="hv"), marker=dict(size=6),
        hovertemplate=f"{html.escape(home_name)}<br>Minute %{{x}}<br>Goals: %{{y}}<extra></extra>",
    ))
    fig.add_trace(go.Scatter(
        x=x_values, y=away_values, name=away_name, mode="lines+markers",
        line=dict(color="#2875a8", width=3, shape="hv"), marker=dict(size=6),
        hovertemplate=f"{html.escape(away_name)}<br>Minute %{{x}}<br>Goals: %{{y}}<extra></extra>",
    ))
    fig.add_vline(x=45, line_dash="dot", line_color="#9aa8b7", annotation_text="Half-time", annotation_position="top")
    fig.update_layout(title="How the score changed", xaxis_title="Match minute", yaxis_title="Goals scored", yaxis=dict(rangemode="tozero", dtick=1))
    fig.update_xaxes(range=[0, end_minute + 2])
    return fig


def _goal_period_chart(events: pd.DataFrame):
    if events.empty or events.minute.notna().sum() == 0:
        return None
    periods = [(0, 15, "1–15′"), (15, 30, "16–30′"), (30, 45, "31–45′"),
               (45, 60, "46–60′"), (60, 75, "61–75′"), (75, 90, "76–90′"), (90, 200, "90+′")]
    rows = []
    for _, event in events.dropna(subset=["minute"]).iterrows():
        minute = int(event.minute)
        label = next((name for lower, upper, name in periods if lower < minute <= upper or (lower == 0 and minute == 0)), "90+′")
        rows.append({"Period": label, "Side": event.scoring_side})
    data = pd.DataFrame(rows)
    if data.empty:
        return None
    order = [name for _, _, name in periods]
    counts = data[data.Side.isin(["Home", "Away"])].groupby(["Period", "Side"]).size().reset_index(name="Goals")
    if counts.empty:
        return None
    fig = px.bar(counts, x="Period", y="Goals", color="Side", barmode="group", category_orders={"Period": order},
                 color_discrete_map={"Home": "#d71920", "Away": "#2875a8"}, text_auto=True,
                 labels={"Period": "Match period", "Goals": "Recorded goals"})
    fig.update_layout(title="When the goals were scored")
    return fig


def _scorer_chart(events: pd.DataFrame):
    if events.empty or "scorer_name" not in events:
        return None
    data = events.copy()
    data["scorer_name"] = data.scorer_name.fillna("Unknown scorer").astype(str).str.strip().replace("", "Unknown scorer")
    data = data[data.scoring_side.isin(["Home", "Away"])]
    if data.empty:
        return None
    counts = data.groupby(["scorer_name", "scoring_side"]).size().reset_index(name="Goals")
    top = counts.groupby("scorer_name").Goals.sum().nlargest(10).index
    counts = counts[counts.scorer_name.isin(top)]
    fig = px.bar(counts, x="Goals", y="scorer_name", color="scoring_side", orientation="h", barmode="stack",
                 color_discrete_map={"Home": "#d71920", "Away": "#2875a8"},
                 labels={"scorer_name": "Scorer", "scoring_side": "Scoring club"}, text_auto=True)
    fig.update_layout(title="Recorded goal contributions", yaxis={"categoryorder": "total ascending"})
    return fig


def _goal_event_timeline(events: pd.DataFrame, home_name: str, away_name: str):
    valid = events.dropna(subset=["minute"]).copy()
    valid = valid[valid.scoring_side.isin(["Home", "Away"])]
    if valid.empty:
        return None
    side_y = {"Home": 1, "Away": -1}
    symbols = []
    for _, row in valid.iterrows():
        symbols.append("x" if bool(row.is_own_goal) else ("star" if bool(row.is_penalty) else "circle"))
    fig = go.Figure()
    for side, name, color in [("Home", home_name, "#d71920"), ("Away", away_name, "#2875a8")]:
        subset = valid[valid.scoring_side == side]
        if subset.empty:
            continue
        custom = [[
            str(r.scorer_name) if pd.notna(r.scorer_name) and str(r.scorer_name).strip() else "Unknown scorer",
            str(r.score_after), str(r.event_type),
            str(r.event_comment) if pd.notna(r.event_comment) else "",
        ] for r in subset.itertuples()]
        fig.add_trace(go.Scatter(
            x=subset.minute.astype(int), y=[side_y[side]] * len(subset), mode="markers+text",
            name=name, text=subset.scorer_name.fillna("Goal"), textposition="top center" if side == "Home" else "bottom center",
            marker=dict(size=14, color=color, symbol=["x" if bool(r.is_own_goal) else ("star" if bool(r.is_penalty) else "circle") for r in subset.itertuples()], line=dict(width=1, color="#ffffff")),
            customdata=custom, hovertemplate="%{x}′<br>%{customdata[0]}<br>%{customdata[2]}<br>Score: %{customdata[1]}<extra>%{fullData.name}</extra>",
        ))
    fig.update_layout(title="Goal events across the match", xaxis_title="Match minute", yaxis=dict(
        tickmode="array", tickvals=[1, -1], ticktext=[home_name, away_name], range=[-1.8, 1.8], showgrid=False,
    ), showlegend=True)
    return fig


def render_match_centre(match_id: int, *, key_prefix: str) -> None:
    """Render a football-style visual match centre for a selected match ID."""
    meta = query_df(
        """SELECT m.match_id,m.league_shortcut,m.season_start_year,m.matchday,m.kickoff_utc,
            m.home_team_id,m.away_team_id,m.home_goals_ht,m.away_goals_ht,m.home_goals_ft,m.away_goals_ft,
            m.is_finished,m.last_update_utc,h.team_name home_team,
            COALESCE(NULLIF(rh.team_icon_url,''),NULLIF(h.icon_url,'')) home_icon_url,
            a.team_name away_team,COALESCE(NULLIF(ra.team_icon_url,''),NULLIF(a.icon_url,'')) away_icon_url,
            v.stadium,v.city,l.league_name,
            COALESCE(NULLIF(m.group_name,''),g.group_name) group_name
        FROM fact_match m JOIN dim_team h ON h.team_id=m.home_team_id
        JOIN dim_team a ON a.team_id=m.away_team_id JOIN dim_league l ON l.league_shortcut=m.league_shortcut
        LEFT JOIN ref_available_team rh ON rh.league_shortcut=m.league_shortcut AND rh.season_start_year=m.season_start_year AND rh.team_id=m.home_team_id
        LEFT JOIN ref_available_team ra ON ra.league_shortcut=m.league_shortcut AND ra.season_start_year=m.season_start_year AND ra.team_id=m.away_team_id
        LEFT JOIN dim_venue v ON v.venue_id=m.venue_id
        LEFT JOIN ref_available_group g ON g.league_shortcut=m.league_shortcut AND g.season_start_year=m.season_start_year AND g.group_order_id=m.matchday
        WHERE m.match_id=:match""",
        {"match": int(match_id)},
    )
    if meta.empty:
        st.warning("The selected match could not be found in the match archive.")
        return
    match = meta.iloc[0]
    home, away = str(match.home_team), str(match.away_team)
    finished = bool(match.is_finished)
    has_ft = pd.notna(match.home_goals_ft) and pd.notna(match.away_goals_ft)
    score = f"{int(match.home_goals_ft)}–{int(match.away_goals_ft)}" if has_ft else "vs"
    half_score = f"{int(match.home_goals_ht)}–{int(match.away_goals_ht)}" if pd.notna(match.home_goals_ht) and pd.notna(match.away_goals_ht) else "Not recorded"
    status = "FULL TIME" if finished and has_ft else ("SCORE RECORDED" if has_ft else "NOT FINALISED")
    kickoff = pd.to_datetime(match.kickoff_utc, utc=True)
    date_label = kickoff.strftime("%d %B %Y · %H:%M UTC")
    matchday_label = str(match.group_name) if pd.notna(match.group_name) and str(match.group_name).strip() else (f"Matchday {int(match.matchday)}" if pd.notna(match.matchday) else "Fixture")
    venue_bits = [str(v) for v in [match.stadium, match.city] if pd.notna(v) and str(v).strip()]
    venue = " · ".join(venue_bits)
    home_icon, away_icon = _safe_image_url(match.home_icon_url), _safe_image_url(match.away_icon_url)
    competition = str(match.league_name or match.league_shortcut)
    home_score = int(match.home_goals_ft) if has_ft else 0
    away_score = int(match.away_goals_ft) if has_ft else 0

    st.markdown(MATCH_CENTRE_CSS, unsafe_allow_html=True)
    st.markdown(
        f"""<div class="bmi-mc-shell">
        <div class="bmi-mc-top"><span>{html.escape(competition)} · {html.escape(matchday_label)}</span>
        <span class="bmi-mc-pill">{'<span class="bmi-mc-pulse"></span>' if not finished else ''}{html.escape(status)}</span></div>
        <div class="bmi-mc-board">
          <div class="bmi-mc-team">{_crest_html(home, home_icon)}<div><div class="bmi-mc-teamname">{html.escape(home)}</div><div class="bmi-mc-side">HOME</div></div></div>
          <div class="bmi-mc-score"><div class="bmi-mc-scoreline">{home_score if has_ft else '—'} <span>:</span> {away_score if has_ft else '—'}</div>
            <div class="bmi-mc-half">HALF-TIME <strong>{html.escape(half_score)}</strong></div></div>
          <div class="bmi-mc-team right"><div><div class="bmi-mc-teamname">{html.escape(away)}</div><div class="bmi-mc-side">AWAY</div></div>{_crest_html(away, away_icon)}</div>
        </div>
        <div class="bmi-mc-footer"><span>{html.escape(date_label)}</span><span>Match ID <b>{int(match.match_id)}</b></span>{f'<span>{html.escape(venue)}</span>' if venue else ''}</div>
        </div>""",
        unsafe_allow_html=True,
    )

    events = query_df(
        """SELECT goal_id,minute,scorer_name,scoring_team_id,score_home_after,score_away_after,
            is_penalty,is_own_goal,is_overtime,event_comment,score_is_reconstructed
        FROM fact_goal WHERE match_id=:match ORDER BY minute NULLS LAST,goal_id""",
        {"match": int(match_id)},
    )
    events = enrich_goal_events(events, int(match.home_team_id), int(match.away_team_id))
    results = query_df(
        """SELECT result_order_id,result_name,result_type_kind,home_points,away_points,result_description
        FROM fact_match_result WHERE match_id=:match ORDER BY result_order_id""",
        {"match": int(match_id)},
    )
    total_events = len(events)
    known_minutes = int(events.minute.notna().sum()) if total_events else 0
    known_scorers = int(events.scorer_name.notna().sum()) if total_events else 0
    if has_ft:
        total_goals = home_score + away_score
        margin = abs(home_score - away_score)
        winner = home if home_score > away_score else (away if away_score > home_score else "Draw")
        first_event = events.dropna(subset=["minute"]).sort_values(["minute", "goal_id"]).head(1) if total_events else pd.DataFrame()
        first_goal = goal_minute_label(first_event.iloc[0]) if not first_event.empty else "Not recorded"
        metric_cards([
            ("Full-time goals", str(total_goals), "Confirmed match score"),
            ("Half-time score", half_score, "Source half-time score"),
            ("First recorded goal", first_goal, "From goal-event feed"),
            ("Winning margin", str(margin) if winner != "Draw" else "Draw", winner),
        ])
        st.markdown(f"<div style='padding:9px 12px;border-radius:10px;background:#f0f5fa;color:#33465d;margin:8px 0 12px;font-size:13px'><b>Match result:</b> {html.escape(winner)} · {total_events} goal-event rows recorded · {known_minutes}/{total_events} event minutes available.</div>", unsafe_allow_html=True)
    else:
        metric_cards([
            ("Match status", status, "Source completion flag and score"),
            ("Recorded goal events", str(total_events), "Events currently supplied"),
            ("Known event minutes", f"{known_minutes}/{total_events}", "Minute coverage"),
            ("Scorer names", f"{known_scorers}/{total_events}", "Named event records"),
        ])

    match_tab_labels = ["Match overview", "Goal timeline", "Match records"]
    match_tabs = st.tabs(match_tab_labels, key=f"{key_prefix}_detail_tabs", on_change="rerun")
    match_active_tab = capture_tab_selection(f"{key_prefix}_detail_tabs", match_tab_labels)
    overview_tab, timeline_tab, records_tab = match_tabs
    match_sidebar_rows = [
        {"label": "Selected match", "value": f"{home} {score} {away}", "detail": f"{competition} · {matchday_label}"},
        {"label": "Match status", "value": status, "detail": date_label},
    ]
    if match_active_tab == "Goal timeline":
        match_sidebar_rows.extend([
            {"label": "Goal events", "value": total_events, "detail": f"{known_minutes} timed · {known_scorers} named"},
            {"label": "Minute coverage", "value": f"{100 * known_minutes / max(1, total_events):.1f}%", "detail": "Recorded event minutes; missing values are not imputed"},
            {"label": "Timeline availability", "value": "Available" if known_minutes else "Awaiting event minutes", "detail": "Goal-event feed"},
        ])
    elif match_active_tab == "Match records":
        match_sidebar_rows.extend([
            {"label": "Result-stage records", "value": len(results), "detail": "Provider result records"},
            {"label": "Match identifier", "value": int(match.match_id), "detail": "Source match record"},
            {"label": "Venue", "value": venue or "Not supplied", "detail": "Source fixture metadata"},
        ])
    else:
        match_sidebar_rows.extend([
            {"label": "Full-time goals", "value": home_score + away_score if has_ft else "Not finalised", "detail": "Confirmed match score" if has_ft else "Awaiting full-time score"},
            {"label": "Goal events", "value": total_events, "detail": f"{known_minutes} timed · {known_scorers} named"},
        ])
    publish_sidebar_metrics(match_sidebar_rows)
    with overview_tab:
        st.markdown('<div class="bmi-mc-section">Team score comparison</div>', unsafe_allow_html=True)
        comparison_rows = []
        if pd.notna(match.home_goals_ht) and pd.notna(match.away_goals_ht):
            comparison_rows.extend([
                {"Stage": "Half-time", "Club": home, "Goals": int(match.home_goals_ht)},
                {"Stage": "Half-time", "Club": away, "Goals": int(match.away_goals_ht)},
            ])
        if has_ft:
            comparison_rows.extend([
                {"Stage": "Full-time", "Club": home, "Goals": home_score},
                {"Stage": "Full-time", "Club": away, "Goals": away_score},
            ])
        if comparison_rows:
            compare = pd.DataFrame(comparison_rows)
            fig_compare = px.bar(compare, x="Stage", y="Goals", color="Club", barmode="group", text_auto=True,
                color_discrete_map={home: "#d71920", away: "#2875a8"}, labels={"Goals": "Goals"})
            fig_compare.update_layout(title="Goals at half-time and full-time")
            render_chart(fig_compare, 290, key=f"{key_prefix}_score_comparison")
        else:
            st.markdown('<div class="bmi-mc-empty">No half-time or full-time score is available yet for this fixture.</div>', unsafe_allow_html=True)

        left, right = st.columns(2)
        with left:
            period_fig = _goal_period_chart(events)
            if period_fig is not None:
                render_chart(period_fig, 300, key=f"{key_prefix}_periods")
            else:
                st.info("Goal timing breakdown will appear when event minutes are available.")
        with right:
            scorer_fig = _scorer_chart(events)
            if scorer_fig is not None:
                render_chart(scorer_fig, 300, key=f"{key_prefix}_scorers")
            else:
                st.info("No named scorer contributions are available for this match.")

        if total_events:
            st.markdown('<div class="bmi-mc-section">Goal-by-goal story</div>', unsafe_allow_html=True)
            for _, event in events.iterrows():
                side = event.scoring_side
                side_class = "home" if side == "Home" else ("away" if side == "Away" else "home")
                side_name = home if side == "Home" else (away if side == "Away" else "Scoring side not identified")
                tags = []
                if bool(event.is_penalty): tags.append("PENALTY")
                if bool(event.is_own_goal): tags.append("OWN GOAL")
                if bool(event.is_overtime): tags.append("ADDED TIME")
                if bool(event.score_is_reconstructed): tags.append("SCORE RECONSTRUCTED")
                tag_text = " · ".join(tags)
                scorer = str(event.scorer_name) if pd.notna(event.scorer_name) and str(event.scorer_name).strip() else "Scorer not supplied"
                st.markdown(
                    f'<div class="bmi-mc-event {side_class}"><div class="bmi-mc-event-time">{html.escape(str(event.minute_label))} · {html.escape(str(event.score_after))}</div>'
                    f'<div class="bmi-mc-event-scorer">{html.escape(scorer)}</div><div class="bmi-mc-event-meta">{html.escape(side_name)}{(" · " + html.escape(tag_text)) if tag_text else ""}{(" · " + html.escape(str(event.event_comment))) if pd.notna(event.event_comment) and str(event.event_comment).strip() else ""}</div></div>',
                    unsafe_allow_html=True,
                )
        else:
            st.markdown('<div class="bmi-mc-empty">No goal events were supplied for this match. The scorecard above still reflects the recorded match score.</div>', unsafe_allow_html=True)

    with timeline_tab:
        event_fig = _goal_event_timeline(events, home, away)
        if event_fig is not None:
            render_chart(event_fig, 320, key=f"{key_prefix}_event_timeline")
        else:
            st.markdown('<div class="bmi-mc-empty">A goal timeline will appear when the source provides event minutes and credited scoring clubs.</div>', unsafe_allow_html=True)
        score_fig = _scoreline_chart(events, home, away, match.home_goals_ft, match.away_goals_ft) if has_ft else None
        if score_fig is not None:
            render_chart(score_fig, 350, key=f"{key_prefix}_score_progression")
        else:
            st.markdown('<div class="bmi-mc-empty">Score progression cannot be plotted because complete running scores are not available for the recorded goal events.</div>', unsafe_allow_html=True)
        if total_events:
            timeline_view = events[["minute_label", "scorer_name", "scoring_side", "event_type", "score_after", "event_comment"]].copy()
            timeline_view.columns = ["Minute", "Scorer", "Scoring club", "Event", "Score after event", "Comment"]
            render_table(timeline_view, 300)

    with records_tab:
        record_left, record_right = st.columns(2)
        with record_left:
            section_heading("Official result stages")
            if not results.empty:
                stages = results.copy()
                stages["Score"] = stages.apply(
                    lambda row: f"{int(row.home_points)}–{int(row.away_points)}"
                    if pd.notna(row.home_points) and pd.notna(row.away_points) else "—", axis=1,
                )
                render_table(stages[["result_order_id", "result_name", "result_type_kind", "Score", "result_description"]].rename(columns={
                    "result_order_id": "Stage", "result_name": "Source label", "result_type_kind": "Type", "result_description": "Description",
                }), 280)
            else:
                st.info("No separate result-stage rows were supplied for this match.")
        with record_right:
            section_heading("Match information")
            info = pd.DataFrame([
                ("Competition", competition),
                ("Season", f"{int(match.season_start_year)}/{str(int(match.season_start_year)+1)[-2:]}"),
                ("Matchday", matchday_label),
                ("Match ID", str(int(match.match_id))),
                ("Kickoff", date_label),
                ("Venue", venue or "Not supplied"),
                ("Last source update", pd.to_datetime(match.last_update_utc, utc=True).strftime("%d %b %Y · %H:%M UTC") if pd.notna(match.last_update_utc) else "Not supplied"),
            ], columns=["Field", "Value"])
            render_table(info, 280)
        with st.expander("About the match data shown", expanded=False):
            st.write("This match centre uses the recorded full-time and half-time scores, venue metadata, goal-event feed and result-stage records. The current warehouse does not contain match-level shots, possession, corners, line-ups or player ratings, so those statistics are not displayed.")
