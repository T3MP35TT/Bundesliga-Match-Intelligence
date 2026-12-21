import json
import pandas as pd
import plotly.express as px
import streamlit as st

from app_pages.common import metric_cards, page_header, query_df, render_chart, render_table, require_database, section_heading, analysis_panel, definition_strip
from src.config import PROCESSED_DIR

page_header("Data Health & Pipeline Monitor", "Monitor warehouse freshness, ETL execution, data-quality exceptions and source-event coverage.", "DATA OPERATIONS")

LATEST_QUALITY_RUNS_CTE = """
WITH latest_source_run AS (
    SELECT MAX(run_id) AS run_id
    FROM etl_run_log
    WHERE pipeline_step='source_data_quality_checks'
),
latest_model_run AS (
    SELECT MAX(r.run_id) AS run_id
    FROM etl_run_log r CROSS JOIN latest_source_run s
    WHERE r.pipeline_step='model_simulation_quality_checks'
      AND r.run_id > COALESCE(s.run_id, 0)
),
latest_quality_runs AS (
    SELECT run_id FROM latest_source_run WHERE run_id IS NOT NULL
    UNION
    SELECT run_id FROM latest_model_run WHERE run_id IS NOT NULL
)
"""

if require_database():
    run_summary = query_df("""SELECT COUNT(*) runs,
        COUNT(*) FILTER(WHERE status='SUCCESS') successful,
        COUNT(*) FILTER(WHERE status='FAILED') failed,
        MAX(finished_at) last_finished FROM etl_run_log""").iloc[0]
    dq_summary = query_df(LATEST_QUALITY_RUNS_CTE + """SELECT COUNT(*) checks,
        COUNT(*) FILTER(WHERE severity='ERROR' AND NOT passed) failed_errors,
        COUNT(*) FILTER(WHERE severity='WARN' AND NOT passed) failed_warnings,
        COUNT(*) FILTER(WHERE passed) passed_checks
        FROM dq_results d JOIN latest_quality_runs q USING(run_id)""").iloc[0]
    metric_cards([
        ("ETL runs", f"{int(run_summary.runs):,}", f"{int(run_summary.successful):,} successful"),
        ("Failed ETL runs", f"{int(run_summary.failed):,}", "Across the full ETL history"),
        ("Quality checks", f"{int(dq_summary.checks):,}", f"{int(dq_summary.passed_checks):,} passed"),
        ("Failed warnings", f"{int(dq_summary.failed_warnings):,}", "Source-data limitations"),
        ("Failed errors", f"{int(dq_summary.failed_errors):,}", "Must be zero for acceptance"),
    ])
    if int(dq_summary.failed_errors) == 0:
        st.success("No failing ERROR-severity data-quality rules are currently recorded.")
    else:
        st.error(f"{int(dq_summary.failed_errors)} ERROR-severity checks are failing. Review the exceptions below.")

    left, right = st.columns([1, 1])
    with left:
        section_heading("Recent ETL activity", "Most recent pipeline steps, with completion state and row counts. Failed-run totals above are historical, not necessarily active.")
        runs = query_df("SELECT run_id,pipeline_step,started_at,finished_at,status,rows_extracted,rows_loaded,error_message FROM etl_run_log ORDER BY started_at DESC LIMIT 20")
        render_table(runs, 390)
    with right:
        section_heading("Data-quality outcomes", "Pass/fail distribution by severity.")
        dq = query_df("""SELECT severity,passed,COUNT(*) checks FROM dq_results
            GROUP BY severity,passed ORDER BY severity,passed""")
        if not dq.empty:
            dq["result"] = dq.passed.map({True: "Passed", False: "Needs review"})
            fig = px.bar(dq, x="severity", y="checks", color="result", barmode="group",
                         color_discrete_map={"Passed": "#2c8b62", "Needs review": "#d71920"},
                         labels={"severity": "Severity", "checks": "Recorded checks", "result": "Result"})
            render_chart(fig, 390)

    section_heading("Open data-quality findings", "Warnings are displayed rather than hidden; missing source fields remain NULL.")
    findings = query_df(LATEST_QUALITY_RUNS_CTE + """SELECT d.checked_at,d.rule_name,d.table_name,d.severity,d.failed_rows,d.details
        FROM dq_results d JOIN latest_quality_runs q USING(run_id)
        WHERE NOT d.passed
        ORDER BY CASE d.severity WHEN 'ERROR' THEN 0 ELSE 1 END, d.checked_at DESC LIMIT 80""")
    render_table(findings, 390)
    warning_rules = findings.rule_name.nunique() if not findings.empty else 0
    analysis_panel(
        "How to interpret the current data-health status",
        f"The warehouse has {int(dq_summary.checks):,} recorded quality-check results, including {int(dq_summary.failed_errors):,} failing ERROR checks and {int(dq_summary.failed_warnings):,} warning results. "
        + ("The ERROR gate is currently clear; the remaining warnings describe source-data limitations that should be disclosed in analysis." if int(dq_summary.failed_errors) == 0 else "The ERROR gate is not clear; investigate failing rules before relying on refreshed analytical marts."),
        [f"{warning_rules} distinct warning/error rule names appear in the latest displayed findings.",
         "Missing scorer names and goal minutes limit player-level and event-timing analysis.",
         "Goal-event count mismatches and invalid chronological sequences limit event-based comeback and late-goal analysis.",
         "An unusable official-table snapshot must be treated as unavailable ground truth, not as a valid discrepancy."],
        "A PASS on ERROR-severity checks does not mean every source field is complete. Warnings remain visible so analytical limitations are not hidden."
    )
    definition_strip([
        ("ERROR", "A quality failure that blocks acceptance or downstream mart refresh, depending on the rule."),
        ("WARN", "A documented source limitation or anomaly that should be retained and explained."),
        ("Source coverage", "Completeness of goal minutes, scorer identities and event sequences; it can vary by season."),
    ])

    with st.expander("Official table exceptions and unusable snapshots", expanded=False):
        exceptions = query_df("""SELECT league_shortcut,season_start_year,team_id,official_points,computed_points,
            points_diff,official_rank,computed_rank,exception_reason,official_data_status
            FROM table_validation
            WHERE (official_data_status='VALID' AND points_diff<>0) OR official_data_status<>'VALID'
            ORDER BY league_shortcut,season_start_year,team_id""")
        render_table(exceptions, 420)

    with st.expander("Goal-event source coverage by season", expanded=False):
        coverage = query_df("""WITH event_counts AS (
            SELECT m.league_shortcut,m.season_start_year,m.match_id,m.home_goals_ft+m.away_goals_ft expected_goals,
                   COUNT(g.goal_id) event_goals
            FROM fact_match m LEFT JOIN fact_goal g USING(match_id)
            WHERE m.is_finished AND m.home_goals_ft IS NOT NULL AND m.away_goals_ft IS NOT NULL
            GROUP BY m.league_shortcut,m.season_start_year,m.match_id,m.home_goals_ft,m.away_goals_ft
        ), goal_fields AS (
            SELECT m.league_shortcut,m.season_start_year,COUNT(*) goal_rows,
                   COUNT(*) FILTER(WHERE g.minute IS NULL) missing_minutes,
                   COUNT(*) FILTER(WHERE g.score_home_after IS NULL OR g.score_away_after IS NULL) missing_running_scores,
                   COUNT(*) FILTER(WHERE g.scorer_id IS NULL OR g.scorer_id=0 OR NULLIF(BTRIM(g.scorer_name),'') IS NULL) missing_scorers
            FROM fact_goal g JOIN fact_match m USING(match_id)
            GROUP BY m.league_shortcut,m.season_start_year
        )
        SELECT e.league_shortcut,e.season_start_year,COUNT(*) finished_matches,
               COUNT(*) FILTER(WHERE e.expected_goals<>e.event_goals) event_count_mismatches,
               ROUND(100.0*COUNT(*) FILTER(WHERE e.expected_goals<>e.event_goals)/NULLIF(COUNT(*),0),2) mismatch_pct,
               COALESCE(g.goal_rows,0) goal_rows,COALESCE(g.missing_minutes,0) missing_minutes,
               COALESCE(g.missing_running_scores,0) missing_running_scores,COALESCE(g.missing_scorers,0) missing_scorers
        FROM event_counts e LEFT JOIN goal_fields g USING(league_shortcut,season_start_year)
        GROUP BY e.league_shortcut,e.season_start_year,g.goal_rows,g.missing_minutes,g.missing_running_scores,g.missing_scorers
        ORDER BY e.league_shortcut,e.season_start_year""")
        render_table(coverage, 500)

    with st.expander("Local API request log", expanded=False):
        log_path = PROCESSED_DIR / "api_requests.jsonl"
        if log_path.exists():
            rows = []
            for line in log_path.read_text(encoding="utf-8").splitlines():
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
            if rows:
                frame = pd.DataFrame(rows)
                metric_cards([("Logged API/cache events", f"{len(frame):,}", "Local request log")])
                render_table(frame.tail(100), 380)
            else:
                st.info("The local request log is empty.")
        else:
            st.info("No API request log exists yet.")
