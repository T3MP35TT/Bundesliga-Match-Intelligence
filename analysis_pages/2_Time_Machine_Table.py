"""Official-style Bundesliga standings with date-aware snapshots and source reconciliation."""
from __future__ import annotations

import html

import pandas as pd
import plotly.express as px
import streamlit as st

from app_pages.common import (
    available_leagues, available_seasons, metric_cards, page_header,
    query_df, render_chart, require_database, season_label, section_heading,
)
from app_pages.page_analytics_v18 import (
    calculate_table_view, latest_complete_matchday, reconcile_table, source_standings_table,
)
from src.analytics.standings import matches_as_of_matchday


TABLE_CSS = """
<style>
.bmi-v18-context{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;background:#111d2b;color:#dce5ee;border:1px solid #26384b;border-radius:13px;padding:13px 16px;margin:10px 0 14px}
.bmi-v18-context strong{color:#fff;font-size:15px}.bmi-v18-context small{color:#9eb0c1;font-size:11px;letter-spacing:.06em;text-transform:uppercase}
.bmi-v18-table-wrap{background:#0d1723;border:1px solid #26384b;border-radius:14px;overflow:hidden;margin:8px 0 16px}
.bmi-v18-table{width:100%;border-collapse:collapse;color:#e8eef5;font-size:13px}
.bmi-v18-table th{background:#172638;color:#aebed0;text-align:left;font-size:10px;letter-spacing:.1em;text-transform:uppercase;padding:12px 10px;border-bottom:1px solid #33485e}
.bmi-v18-table td{padding:10px;border-bottom:1px solid #243548;white-space:nowrap}
.bmi-v18-table tr:last-child td{border-bottom:0}.bmi-v18-table tr:hover td{background:#1b2a3b}
.bmi-v18-rank{width:34px;text-align:center;font-weight:850;color:#f3f6f9}
.bmi-v18-club{display:flex;align-items:center;gap:9px;font-weight:750;min-width:190px}
.bmi-v18-club img{width:24px;height:24px;object-fit:contain}.bmi-v18-crest-fallback{width:24px;height:24px;border-radius:50%;background:#24364a;color:#fff;display:inline-flex;align-items:center;justify-content:center;font-size:9px;font-weight:850}
.bmi-v18-points{font-size:15px;font-weight:900;color:#fff}.bmi-v18-team-cell{display:flex;align-items:center;gap:8px;min-width:210px}.bmi-v18-zone{flex:0 0 4px;width:4px;height:26px;display:inline-block;border-radius:2px;margin:0}
.bmi-v18-zone-cl{background:#4aa6cf}.bmi-v18-zone-el{background:#e1a52f}.bmi-v18-zone-conf{background:#25a85a}.bmi-v18-zone-playoff{background:#9aa6b2}.bmi-v18-zone-rel{background:#d9535b}.bmi-v18-form{display:flex;gap:3px}.bmi-v18-form span{display:inline-flex;width:19px;height:19px;align-items:center;justify-content:center;border-radius:4px;font-size:10px;font-weight:900;color:#122033}.bmi-v18-form .w{background:#4ec18b}.bmi-v18-form .d{background:#e8bc57}.bmi-v18-form .l{background:#eb7278}
.bmi-v18-legend{display:flex;gap:12px 18px;flex-wrap:wrap;color:#708197;font-size:11px;margin:.25rem 0 1rem}.bmi-v18-legend span{display:flex;align-items:center;gap:6px}.bmi-v18-legend i{width:8px;height:8px;border-radius:2px;display:inline-block}
.bmi-v18-source-ok{background:#eaf7ef;border:1px solid #c7e8d2;color:#17633d;padding:10px 13px;border-radius:10px;font-size:12px;margin:10px 0}
.bmi-v18-source-warn{background:#fff7e8;border:1px solid #f0dfb9;color:#8b5b0c;padding:10px 13px;border-radius:10px;font-size:12px;margin:10px 0}
</style>
"""


def _safe_logo(url: object) -> str | None:
    value = str(url or "").strip()
    return value if value.startswith("https://") else None


def _zone(position: int) -> tuple[str, str]:
    if position <= 4:
        return "cl", "Champions League"
    if position == 5:
        return "el", "Europa League"
    if position == 6:
        return "conf", "Conference League"
    if position == 16:
        return "playoff", "Relegation play-off"
    if position >= 17:
        return "rel", "Relegation"
    return "", ""


def _render_table(table: pd.DataFrame, view: str) -> None:
    full = view == "Full"
    rows = []
    for record in table.to_dict("records"):
        pos = int(record.get("rank") or 0)
        zone, _ = _zone(pos)
        zone_html = f'<span class="bmi-v18-zone bmi-v18-zone-{zone}"></span>' if zone else ""
        logo = _safe_logo(record.get("icon_url"))
        short = str(record.get("tla") or record.get("short_name") or record.get("team_name") or "FC")
        if logo:
            crest = f'<img src="{html.escape(logo, quote=True)}" alt="">'
        else:
            crest = f'<span class="bmi-v18-crest-fallback">{html.escape(short[:3].upper())}</span>'
        club = f'<div class="bmi-v18-club">{crest}<span>{html.escape(str(record.get("team_name") or "Unknown club"))}</span></div>'
        wdl = f'{int(record.get("wins", 0))}-{int(record.get("draws", 0))}-{int(record.get("losses", 0))}'
        goals = f'{int(record.get("gf", 0))}:{int(record.get("ga", 0))}'
        gd = int(record.get("gd", 0))
        form = str(record.get("form") or "")[-5:]
        form_html = '<div class="bmi-v18-form">' + "".join(
            f'<span class="{letter.lower()}">{letter}</span>' for letter in form
        ) + "</div>"
        if full:
            extra = f'<td>{int(record.get("played", 0))}</td><td>{wdl}</td><td>{goals}</td><td>{gd:+d}</td>'
        elif view == "Form":
            extra = f'<td>{int(record.get("played", 0))}</td><td>{form_html}</td><td>{goals}</td><td>{gd:+d}</td>'
        else:
            extra = f'<td>{int(record.get("played", 0))}</td><td>{wdl}</td><td>{goals}</td><td>{gd:+d}</td>'
        rows.append(
            f'<tr><td class="bmi-v18-rank">{pos}</td><td><div class="bmi-v18-team-cell">{zone_html}{club}</div></td>{extra}'
            f'<td class="bmi-v18-points">{int(record.get("points", 0))}</td></tr>'
        )
    if full:
        headings = "<th>Pos</th><th>Club</th><th>P</th><th>W-D-L</th><th>G</th><th>+/-</th><th>Pts</th>"
    elif view == "Form":
        headings = "<th>Pos</th><th>Club</th><th>P</th><th>Last 5</th><th>G</th><th>+/-</th><th>Pts</th>"
    else:
        headings = "<th>Pos</th><th>Club</th><th>P</th><th>W-D-L</th><th>G</th><th>+/-</th><th>Pts</th>"
    st.markdown(
        f'<div class="bmi-v18-table-wrap"><table class="bmi-v18-table"><thead><tr>{headings}</tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></div>',
        unsafe_allow_html=True,
    )


page_header("Bundesliga Standings", "Track the official league table by matchday, form, home results and away results.", "LEAGUE TABLE")
st.markdown(TABLE_CSS, unsafe_allow_html=True)

if require_database():
    leagues = available_leagues()
    if not leagues.empty:
        league_names = leagues.set_index("league_shortcut").league_name.to_dict()
        league = st.selectbox("Competition", leagues.league_shortcut.tolist(), format_func=lambda value: league_names[value], key="v18_table_league")
        seasons = available_seasons(league)
        if not seasons:
            st.info("No season data is currently loaded for this competition.")
        else:
            season = st.selectbox("Season", seasons, index=0, format_func=season_label, key=f"v18_table_season_{league}")
            fixtures = query_df(
                """SELECT m.match_id,m.matchday,m.kickoff_utc,m.home_team_id,m.away_team_id,
                    m.home_goals_ft,m.away_goals_ft,m.is_finished
                FROM fact_match m WHERE m.league_shortcut=:league AND m.season_start_year=:season
                ORDER BY m.kickoff_utc,m.match_id""",
                {"league": league, "season": season},
            )
            teams = query_df(
                """SELECT DISTINCT t.team_id,t.team_name,t.short_name,t.tla,t.icon_url
                FROM dim_team t JOIN fact_match m ON t.team_id IN (m.home_team_id,m.away_team_id)
                WHERE m.league_shortcut=:league AND m.season_start_year=:season
                ORDER BY t.team_name""",
                {"league": league, "season": season},
            )
            max_day = int(pd.to_numeric(fixtures.matchday, errors="coerce").max() or 0) if not fixtures.empty else 0
            latest_complete = latest_complete_matchday(fixtures)
            options = ["Full", "Form", "Home", "Away"]
            table_view = st.radio("Table view", options, horizontal=True, index=0, key=f"v18_table_view_{league}_{season}", label_visibility="collapsed")
            snapshot = st.slider(
                "Table after matchday", 0, max(1, max_day), min(latest_complete, max_day),
                key=f"v18_table_snapshot_{league}_{season}",
            ) if max_day else 0

            as_of = matches_as_of_matchday(fixtures, int(snapshot))
            computed = calculate_table_view(as_of, table_view)
            computed_table = teams.merge(computed, on="team_id", how="left") if not teams.empty else computed.copy()
            for column in ("played", "wins", "draws", "losses", "gf", "ga", "gd", "points", "rank"):
                if column in computed_table:
                    computed_table[column] = pd.to_numeric(computed_table[column], errors="coerce").fillna(0).astype(int)
            if "form" not in computed_table:
                computed_table["form"] = ""
            computed_table = computed_table.sort_values(["rank", "team_name"], na_position="last").reset_index(drop=True)

            official = pd.DataFrame()
            if table_view == "Full" and int(snapshot) == latest_complete and latest_complete > 0:
                official = query_df(
                    """SELECT team_id,official_data_status,official_points,official_matches,
                        official_goals_for,official_goals_against,official_wins,official_draws,official_losses,
                        official_rank,validated_at
                    FROM table_validation WHERE league_shortcut=:league AND season_start_year=:season""",
                    {"league": league, "season": season},
                )
            source_table = source_standings_table(official, teams) if not official.empty else pd.DataFrame()
            source_is_displayed = not source_table.empty and table_view == "Full" and int(snapshot) == latest_complete
            table = source_table if source_is_displayed else computed_table

            if not table.empty:
                table["PPG"] = (
                    pd.to_numeric(table["points"], errors="coerce")
                    / pd.to_numeric(table["played"], errors="coerce").replace(0, float("nan"))
                ).fillna(0).round(2)
                leader = table.iloc[0]
                runner = int(table.iloc[1].points) if len(table) > 1 else int(leader.points)
                completed_matches = len(as_of)
                metric_cards([
                    ("Played matches", f"{int(table.played.sum() // 2):,}" if table_view == "Full" else f"{completed_matches:,}", f"Snapshot after matchday {snapshot}"),
                    ("Clubs", f"{len(table):,}", season_label(season)),
                    ("Table leader", str(leader.team_name), f"{int(leader.points)} points"),
                    ("Lead", f"{int(leader.points) - runner}", "Points ahead of second"),
                    ("Leader PPG", f"{float(leader.PPG):.2f}", "Points per match"),
                ])
                basis = "OpenLigaDB table snapshot" if source_is_displayed else "Completed full-time match results"
                st.markdown(
                    f'<div class="bmi-v18-context"><div><small>{html.escape(season_label(season))} · MATCHDAY {int(snapshot)} SNAPSHOT</small><br>'
                    f'<strong>{html.escape(table_view)} standings</strong></div>'
                    f'<div><small>DATA BASIS</small><br><strong>{html.escape(basis)}</strong></div></div>',
                    unsafe_allow_html=True,
                )
                if table_view == "Full" and int(snapshot) == latest_complete and latest_complete > 0:
                    matched, comparable, differences = reconcile_table(computed_table, official)
                    if comparable and matched == comparable:
                        st.markdown(f'<div class="bmi-v18-source-ok">✓ All {matched}/{comparable} clubs match between the OpenLigaDB table snapshot and standings reconstructed from full-time results.</div>', unsafe_allow_html=True)
                    elif comparable:
                        st.markdown(f'<div class="bmi-v18-source-warn">The current source snapshot differs from the table reconstructed from match results ({matched}/{comparable} clubs match). The dashboard displays the stored provider snapshot for this latest round; review the differences before treating both feeds as identical.</div>', unsafe_allow_html=True)
                        with st.expander("Inspect source vs match-result differences"):
                            render = differences.merge(teams[["team_id", "team_name"]], on="team_id", how="left") if not differences.empty else differences
                            st.dataframe(render, width="stretch", hide_index=True)
                    elif source_is_displayed:
                        st.caption("A valid provider standings snapshot is displayed. A complete match-result comparison is not available for this round.")
                    else:
                        st.caption("No usable provider standings snapshot is available; this table is reconstructed from completed match results.")
                elif table_view == "Full":
                    st.caption("Historical snapshots are reconstructed from completed match results through the selected matchday.")
                else:
                    st.caption("Form, home and away views are reconstructed from the selected season's completed results.")

                section_heading("League standings")
                _render_table(table, table_view)
                attack_leader = table.sort_values(["gf", "gd"], ascending=[False, False]).iloc[0]
                defence_leader = table.sort_values(["ga", "team_name"], ascending=[True, True]).iloc[0]
                top_four = table.sort_values("rank").reset_index(drop=True)
                cut_line = int(top_four.iloc[3].points) if len(top_four) >= 4 else int(top_four.iloc[-1].points)
                fifth_points = int(top_four.iloc[4].points) if len(top_four) >= 5 else cut_line
                st.caption(
                    f"Strongest attack: {attack_leader.team_name} ({int(attack_leader.gf)} goals). "
                    f"Best defence: {defence_leader.team_name} ({int(defence_leader.ga)} conceded). "
                    f"The top-four cut line is {cut_line} points; the gap to fifth is {cut_line - fifth_points} points. "
                    f"The leader averages {float(leader.PPG):.2f} points per match."
                )
                st.markdown(
                    '<div class="bmi-v18-legend">'
                    '<span><i style="background:#4aa6cf"></i>Champions League places</span>'
                    '<span><i style="background:#e1a52f"></i>Europa League</span>'
                    '<span><i style="background:#25a85a"></i>Conference League</span>'
                    '<span><i style="background:#9aa6b2"></i>Play-off</span>'
                    '<span><i style="background:#d9535b"></i>Relegation</span></div>',
                    unsafe_allow_html=True,
                )
                if table_view in {"Full", "Home", "Away"}:
                    chart = table.sort_values("points", ascending=True)
                    fig = px.bar(chart, x="points", y="team_name", orientation="h", color="rank",
                                 color_continuous_scale=["#d71920", "#e1a52f", "#30769c"], text="points",
                                 labels={"points": "Points", "team_name": "Club", "rank": "Position"})
                    fig.update_layout(coloraxis_showscale=False, yaxis_title="", height=540)
                    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
            else:
                st.info("No match results are available at this snapshot yet.")
            st.markdown("[Open the official Bundesliga standings ↗](https://www.bundesliga.com/en/bundesliga/table)")
