"""Interactive, read-only SQL Lab for Bundesliga warehouse analysis."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import streamlit as st
from sqlalchemy import inspect as sqlalchemy_inspect

from app_pages.common import (
    analysis_panel,
    engine,
    page_header,
    query_df,
    render_table,
    require_database,
    section_heading,
)
from scripts.sql_lab_runtime import (
    DEFAULT_MAX_ROWS,
    DEFAULT_TIMEOUT_SECONDS,
    build_column_profile,
    execute_read_only_query,
    explain_read_only_query,
)
from scripts.sql_lab_visuals import (
    build_chart,
    build_team_lookup,
    classify_result,
    enrich_team_labels,
    render_football_view,
    result_header_markup,
    result_theme_css,
)
from scripts.validate_sql import load_query_blocks
from src.config import ROOT


page_header(
    "SQL Lab",
    "Explore the warehouse and turn SQL queries into football analysis.",
    "ANALYTICS WORKBENCH",
)
st.markdown(
    """<style>
    [data-testid="stTextArea"] textarea {
      font-family: "Cascadia Code", Consolas, "SFMono-Regular", monospace !important;
      font-size: .86rem !important; line-height: 1.55 !important;
      background: #101d30 !important; color: #e7eef7 !important;
      border: 1px solid #29425f !important; border-radius: 11px !important;
    }
    [data-testid="stTextArea"] textarea::placeholder { color: #91a4ba !important; }
    </style>""",
    unsafe_allow_html=True,
)

CATEGORY_BY_SECTION = {
    "01": "League tables & outcomes", "02": "League tables & outcomes",
    "03": "Venue & attendance", "04a": "Goals & match events",
    "04b": "Goals & match events", "05": "Goals & match events",
    "06": "Goals & match events", "07": "Goals & match events",
    "08": "Players & scorers", "09a": "Venue & attendance",
    "09b": "Venue & attendance", "10": "League tables & outcomes",
    "11": "Data quality & integrity", "11b": "Data quality & integrity",
    "12": "Data quality & integrity", "13": "Team form & Elo",
    "14": "Team form & Elo", "15": "Team form & Elo",
    "16": "Team form & Elo", "17": "Team form & Elo",
}
CATEGORY_DESCRIPTIONS = {
    "League tables & outcomes": "Rebuild standings and understand how match results shape the competition.",
    "Goals & match events": "Explore scoring patterns, match states, comebacks and late decisive goals.",
    "Players & scorers": "Investigate goal contributions and penalty share while respecting source coverage limits.",
    "Venue & attendance": "Compare stadium attendance and home advantage without treating missing values as zero.",
    "Team form & Elo": "Use chronological windows, streaks and Elo ratings to describe team strength.",
    "Data quality & integrity": "Measure where source records reconcile and where analytical reference data needs review.",
}
EXERCISE_META = {
    "01": ("Foundation", "GROUP BY · FILTER · WINDOW FUNCTIONS", "Build one row per team and season, then rank the table."),
    "02": ("Foundation", "FILTER · AGGREGATION · RATES", "Compare home, draw and away outcome shares by season."),
    "03": ("Intermediate", "CASE · NULL HANDLING · GROUP BY", "Compare attendance groups while keeping unknown values visible."),
    "04a": ("Foundation", "AGGREGATION · NUMERIC CASTS", "Measure goals per completed match across seasons."),
    "04b": ("Foundation", "CASE · BUCKETING · AGGREGATION", "Place recorded goals into 15-minute match intervals."),
    "05": ("Intermediate", "CTE · FILTERED AGGREGATES", "Measure how often half-time leaders hold on to win."),
    "06": ("Advanced", "CTE · LAG · ROW_NUMBER · GAPS", "Find a verified two-goal comeback using ordered goal events."),
    "07": ("Advanced", "CTE · LAG · STATE TRANSITIONS", "Identify late goals that change the score state."),
    "08": ("Intermediate", "CTE · WINDOW RANKING · RATIOS", "Rank scorers and calculate penalty contribution."),
    "09a": ("Foundation", "JOIN · AVG · GROUP BY", "Summarise recorded attendance by stadium."),
    "09b": ("Intermediate", "CORR · CASE · NULL FILTERING", "Estimate the association between attendance and home points."),
    "10": ("Foundation", "SUM · GROUP BY · ORDER BY", "Find the highest-scoring matchday in the archive."),
    "11": ("Intermediate", "DATA VALIDATION · FILTERING", "Inspect differences between computed and valid official tables."),
    "11b": ("Foundation", "DATA QUALITY · GROUPING", "Identify official snapshots that should not be treated as ground truth."),
    "12": ("Intermediate", "CTE · LEFT JOIN · RECONCILIATION", "Compare goal-event counts with authoritative full-time scores."),
    "13": ("Advanced", "GAPS & ISLANDS · ROW_NUMBER", "Find each club's longest unbeaten run."),
    "14": ("Advanced", "WINDOW FRAME · PARTITION BY", "Calculate rolling five-match points in chronological order."),
    "15": ("Advanced", "CTE · EXISTS · ROW_NUMBER", "Compare promoted clubs' first top-flight season with pre-promotion Elo."),
    "16": ("Foundation", "JOIN · ORDER BY · LIMIT", "Find the highest Elo ratings recorded in the archive."),
    "17": ("Intermediate", "CASE · MODEL EVALUATION · FILTER", "Measure how often the Elo favourite won in the holdout sample."),
}
TABLE_NOTES = {
    "fact_match": "One row per fixture. Includes kickoff, status, teams, full-time and half-time scores, matchday, venue and attendance.",
    "fact_goal": "Provider goal-event rows. Some events may have missing minutes, scorer identity or score progression; use reconciliation checks before sequence analysis.",
    "fact_team_match": "One row per team per match, with result, goals for/against and points. Useful for form and standings SQL.",
    "dim_team": "Club dimension with canonical names, short names and available club image references.",
    "dim_league": "Competition dimension with league shortcut, name and tier.",
    "dim_venue": "Stadium and venue dimension, including city and stadium name.",
    "elo_rating": "Per-match Elo rating history for each team.",
    "model_prediction": "Pre-match model probabilities and historical outcome/evaluation flags.",
    "model_evaluation": "Stored training and chronological holdout metrics.",
    "sim_results": "Monte Carlo season simulation summaries by league, season and matchday snapshot.",
    "table_validation": "Computed-versus-official standings comparisons and source usability classifications.",
    "mart_team_season": "Team-season analytical mart with played, wins, draws, losses, goals, points and final rank.",
    "mart_season_summary": "Season-level analytical summary for dashboard reporting.",
    "dq_results": "Data-quality rule outcomes recorded by pipeline run.",
    "etl_run_log": "Pipeline run and step history, including start/end times and statuses.",
}


def _record_history(item: dict) -> None:
    history = st.session_state.get("sql_lab_history", [])
    history.insert(0, item)
    st.session_state["sql_lab_history"] = history[:15]


def _load_team_lookup(frame: pd.DataFrame) -> dict:
    """Resolve team IDs through the warehouse's canonical club dimension."""
    id_columns = {str(column).strip().lower().replace(" ", "_") for column in frame.columns}
    if not id_columns.intersection({"team_id", "home_team_id", "away_team_id"}):
        return {}
    try:
        metadata = query_df(
            "SELECT team_id, team_name, short_name, icon_url FROM dim_team ORDER BY team_name"
        )
        return build_team_lookup(metadata)
    except Exception:
        # Query output remains available even where the optional club-dimension lookup is absent.
        return {}


def _render_query_output(block: dict, editor_key: str, query_text: str) -> None:
    signature = hashlib.sha256(query_text.encode("utf-8")).hexdigest()
    result_state = st.session_state.get("sql_lab_result")
    explain_state = st.session_state.get("sql_lab_explain")
    if not result_state or result_state.get("signature") != signature:
        if explain_state and explain_state.get("signature") == signature:
            with st.expander("Query plan · EXPLAIN only", expanded=True):
                st.code(explain_state["plan"], language="text")
                st.caption("Planner estimate only. EXPLAIN ANALYZE is intentionally disabled in the interactive editor.")
        return

    if result_state.get("error"):
        st.error(result_state["error"])
        return

    result = result_state["result"]
    frame = result["frame"]
    st.markdown(result_theme_css(), unsafe_allow_html=True)
    result_type = classify_result(frame)
    result_title = block.get("title", "SQL query output")
    st.markdown(
        result_header_markup(
            result_title,
            result["rows_returned"],
            result["columns_returned"],
            result["elapsed_seconds"],
            result["truncated"],
        ),
        unsafe_allow_html=True,
    )
    if frame.empty:
        st.info("The query ran successfully but returned no rows.")
        return

    if result["truncated"]:
        st.warning(
            f"The result exceeded {result['row_limit']:,} rows. SQL Lab displays the first "
            f"{result['row_limit']:,} rows. Add filters or a LIMIT clause to narrow the result."
        )

    csv_bytes = frame.to_csv(index=False).encode("utf-8-sig")
    download_cols = st.columns([1, 1, 5])
    download_cols[0].download_button(
        "↓ CSV", csv_bytes,
        file_name=f"sql_exercise_{block['section']}.csv",
        mime="text/csv",
        key=f"sql_download_{signature[:12]}",
        use_container_width=True,
    )
    download_cols[1].download_button(
        "↓ JSON", frame.to_json(orient="records", date_format="iso", force_ascii=False).encode("utf-8"),
        file_name=f"sql_exercise_{block['section']}.json",
        mime="application/json",
        key=f"sql_json_{signature[:12]}",
        use_container_width=True,
    )

    views = ["Football view", "Charts", "Data grid", "Column profile"]
    default_view = "Football view" if result_type not in {"generic", "empty"} else "Football view"
    result_view = st.radio(
        "Explore the result", views, horizontal=True, index=views.index(default_view),
        key=f"sql_result_view_{signature[:10]}",
        label_visibility="collapsed",
    )
    team_lookup = _load_team_lookup(frame)

    if result_view == "Football view":
        rendered = render_football_view(frame, result_type, team_lookup, signature[:12])
        if not rendered:
            render_table(frame.head(40), min(560, max(220, 46 + 35 * min(len(frame), 13))))
    elif result_view == "Charts":
        chart_frame = enrich_team_labels(frame, team_lookup)
        numeric_columns = [str(c) for c in chart_frame.columns if pd.api.types.is_numeric_dtype(chart_frame[c])]
        categorical_columns = [
            str(c) for c in chart_frame.columns
            if not pd.api.types.is_numeric_dtype(chart_frame[c]) or str(c).startswith("_display_")
        ]
        if not numeric_columns or not categorical_columns:
            st.info("This result needs at least one category and one numeric measure for a chart. The complete result remains available in Data grid.")
        else:
            default_x = "_display_team" if "_display_team" in categorical_columns else categorical_columns[0]
            chart_cols = st.columns([1.5, 1.5, 1.1])
            x_col = chart_cols[0].selectbox(
                "Category", categorical_columns, index=categorical_columns.index(default_x),
                key=f"sql_chart_x_{signature[:10]}"
            )
            y_col = chart_cols[1].selectbox("Measure", numeric_columns, key=f"sql_chart_y_{signature[:10]}")
            chart_kind = chart_cols[2].selectbox("Style", ["Bar", "Line", "Area"], key=f"sql_chart_kind_{signature[:10]}")
            fig = build_chart(chart_frame, x_col, y_col, chart_kind)
            st.plotly_chart(fig, width="stretch", config={"displaylogo": False, "responsive": True})
            if len(frame) > 60:
                st.caption("Chart preview uses the first 60 eligible rows. Download the result for the complete data set.")
    elif result_view == "Data grid":
        render_table(frame, min(650, max(240, 48 + 35 * min(len(frame), 17))))
    else:
        profile = build_column_profile(frame)
        render_table(profile, min(460, max(200, 46 + 35 * min(len(profile), 12))))
        numeric_frame = frame.select_dtypes(include="number")
        if not numeric_frame.empty:
            st.markdown("**Numeric distribution**")
            render_table(numeric_frame.describe().T.reset_index(names="Column"), 300)

    if explain_state and explain_state.get("signature") == signature:
        with st.expander("Query plan · EXPLAIN only", expanded=False):
            st.code(explain_state["plan"], language="text")
            st.caption("Planner estimate only. EXPLAIN ANALYZE is intentionally disabled in the interactive editor.")


if require_database():
    blocks = load_query_blocks()
    for block in blocks:
        block.setdefault("category", CATEGORY_BY_SECTION.get(block["section"], "Other"))
        block.setdefault("meta", EXERCISE_META.get(block["section"], ("Intermediate", "SQL", "Explore the result.")))

    categories = list(dict.fromkeys(block["category"] for block in blocks))
    st.caption(f"{len(blocks)} practical SQL exercises · {len(categories)} football analytics topics · PostgreSQL read-only mode")
    with st.expander("SQL safety and execution limits", expanded=False):
        st.markdown(
            f"One SELECT/CTE statement per run. PostgreSQL enforces a read-only transaction, "
            f"{DEFAULT_TIMEOUT_SECONDS}-second statement timeout, 3-second lock timeout and a "
            f"{DEFAULT_MAX_ROWS:,}-row display cap. DDL, DML, session commands, administrative functions "
            "and row-locking clauses are blocked. Query history stays in this browser session."
        )

    studio_tab, schema_tab, history_tab = st.tabs(["Exercise Studio", "Database Explorer", "Query History & Performance"])

    with studio_tab:
        st.markdown("### Explore an analytical exercise")
        category_cols = st.columns([1.0, 2.25])
        chosen_category = category_cols[0].selectbox(
            "Topic", categories, key="sql_lab_category_v28",
            help="Choose a football analytics topic.",
        )
        category_blocks = [b for b in blocks if b["category"] == chosen_category]
        selected_idx = category_cols[1].selectbox(
            "Exercise", list(range(len(category_blocks))),
            format_func=lambda idx: f"{category_blocks[idx]['section']} · {category_blocks[idx]['title']}",
            key="sql_lab_exercise_v28",
        )
        block = category_blocks[selected_idx]
        difficulty, concepts, objective = block["meta"]
        editor_key = f"sql_lab_editor_{block['section']}_{selected_idx}"
        st.caption(f"{difficulty} level · {concepts}")
        with st.expander("Exercise brief · What to investigate", expanded=False):
            st.markdown(f"**Objective:** {objective}")
            st.caption(CATEGORY_DESCRIPTIONS.get(chosen_category, "Explore the selected football analytics topic."))
            if block["section"] == "01":
                st.write("Return one row per team-season. Check that rank, goal difference and points are internally consistent.")
            elif block["section"] in {"06", "07"}:
                st.write("Event-sequence queries rely on valid goal minutes and running scores. Incomplete sequences are deliberately excluded.")
            elif block["section"] == "08":
                st.write("Scorer totals reflect credited goal events with usable identities, not every player's full attacking contribution.")
            elif block["section"] == "12":
                st.write("Use the mismatch count to understand provider-event coverage. Do not manufacture missing or duplicate goal events.")
            else:
                st.write("Inspect the result, note the sample and coverage, then explain what the query can and cannot establish.")

        st.markdown("#### SQL editor")
        with st.form(f"sql_lab_form_{block['section']}_{selected_idx}", clear_on_submit=False):
            query_text = st.text_area(
                "SQL query", value=block["sql"], height=265,
                key=editor_key,
                help="The editor accepts read-only SELECT statements and CTEs. Changes are kept in this session only.",
                label_visibility="collapsed",
            )
            button_cols = st.columns([1.15, 1.15, 4])
            run_clicked = button_cols[0].form_submit_button("▶ Run query", type="primary", use_container_width=True)
            explain_clicked = button_cols[1].form_submit_button("Explain plan", use_container_width=True)
            button_cols[2].markdown("<div style='padding:.6rem .2rem;color:#718096;font-size:.78rem'>Read-only PostgreSQL · EXPLAIN does not execute the query.</div>", unsafe_allow_html=True)

        query_signature = hashlib.sha256(query_text.encode("utf-8")).hexdigest()
        if run_clicked:
            try:
                with st.spinner("Executing read-only query against PostgreSQL…"):
                    query_result = execute_read_only_query(engine(), query_text)
                st.session_state["sql_lab_result"] = {"signature": query_signature, "result": query_result}
                _record_history({
                    "time": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
                    "exercise": f"{block['section']} · {block['title']}",
                    "status": "SUCCESS",
                    "rows": query_result["rows_returned"],
                    "seconds": query_result["elapsed_seconds"],
                })
            except Exception as exc:
                message = str(exc).strip() or "The query could not be executed."
                st.session_state["sql_lab_result"] = {"signature": query_signature, "error": message}
                _record_history({
                    "time": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
                    "exercise": f"{block['section']} · {block['title']}",
                    "status": "BLOCKED / ERROR",
                    "rows": 0,
                    "seconds": 0.0,
                })
        if explain_clicked:
            try:
                with st.spinner("Requesting a non-executing query plan…"):
                    plan_result = explain_read_only_query(engine(), query_text)
                st.session_state["sql_lab_explain"] = {"signature": query_signature, **plan_result}
                st.success(f"Planner estimate returned in {plan_result['elapsed_seconds']:.3f}s. The query was not executed.")
            except Exception as exc:
                st.error(str(exc).strip() or "The query plan could not be generated.")

        _render_query_output(block, editor_key, query_text)
        with st.expander("SQL learning notes", expanded=False):
            st.markdown(
                "- **CTE (`WITH`)**: break a long analysis into named steps.\n"
                "- **Window function**: calculate rankings or rolling measures without collapsing detail rows.\n"
                "- **NULL handling**: distinguish missing source data from a real zero.\n"
                "- **Read the denominator**: a percentage is only meaningful when its eligible sample is clear.\n"
                "- **Validate the grain**: know whether one row represents a match, goal, team-match or team-season."
            )

    with schema_tab:
        section_heading("Warehouse schema explorer", "Inspect available PostgreSQL tables, columns, keys and safe sample rows without leaving the dashboard.")
        try:
            inspector = sqlalchemy_inspect(engine())
            schemas = [s for s in inspector.get_schema_names() if s not in {"information_schema", "pg_catalog", "pg_toast"}]
            preferred_schema = "public" if "public" in schemas else (schemas[0] if schemas else None)
            if not preferred_schema:
                st.info("No application schema is visible to the current database user.")
            else:
                schema_idx = schemas.index(preferred_schema)
                schema = st.selectbox("Schema", schemas, index=schema_idx, key="sql_lab_schema_v28")
                tables = inspector.get_table_names(schema=schema)
                views = inspector.get_view_names(schema=schema)
                objects = [(name, "Table") for name in tables] + [(name, "View") for name in views]
                objects.sort(key=lambda row: (row[0].lower(), row[1]))
                summary_cols = st.columns(3)
                summary_cols[0].metric("Tables", f"{len(tables):,}")
                summary_cols[1].metric("Views", f"{len(views):,}")
                summary_cols[2].metric("Schema", schema)
                search_term = st.text_input("Find a table or view", placeholder="Search fact_match, elo_rating…", key="sql_lab_schema_search")
                filtered = [obj for obj in objects if search_term.casefold() in obj[0].casefold()]
                if not filtered:
                    st.info("No database objects match this search.")
                else:
                    selected_object = st.selectbox(
                        "Database object", filtered,
                        format_func=lambda obj: f"{obj[0]}  ·  {obj[1]}",
                        key="sql_lab_schema_object_v28",
                    )
                    object_name, object_type = selected_object
                    columns = inspector.get_columns(object_name, schema=schema)
                    try:
                        primary = inspector.get_pk_constraint(object_name, schema=schema).get("constrained_columns") or []
                    except Exception:
                        primary = []
                    column_rows = [{
                        "Column": col["name"],
                        "Data type": str(col["type"]),
                        "Nullable": bool(col.get("nullable", True)),
                        "Key": "PRIMARY KEY" if col["name"] in primary else "",
                        "Default": str(col.get("default")) if col.get("default") is not None else "",
                    } for col in columns]
                    note = TABLE_NOTES.get(object_name, "Warehouse object. Inspect column names and types before joining or aggregating.")
                    analysis_panel(object_name, note, [f"Object type: {object_type}", f"Columns: {len(columns)}"], "Schema metadata is read from PostgreSQL system catalogs.")
                    render_table(pd.DataFrame(column_rows), min(500, max(200, 44 + 34 * min(len(column_rows), 14))))
                    try:
                        foreign_keys = inspector.get_foreign_keys(object_name, schema=schema)
                    except Exception:
                        foreign_keys = []
                    if foreign_keys:
                        st.markdown("**Foreign-key relationships**")
                        fk_rows = [{
                            "Columns": ", ".join(fk.get("constrained_columns") or []),
                            "References": f"{fk.get('referred_schema') or schema}.{fk.get('referred_table')}",
                            "Referenced columns": ", ".join(fk.get("referred_columns") or []),
                        } for fk in foreign_keys]
                        render_table(pd.DataFrame(fk_rows), 210)
                    if st.button("Preview first 50 rows", key=f"sql_lab_preview_{schema}_{object_name}"):
                        preparer = engine().dialect.identifier_preparer
                        qualified = f"{preparer.quote_schema(schema)}.{preparer.quote(object_name)}"
                        preview_query = f"SELECT * FROM {qualified} LIMIT 50"
                        try:
                            preview = execute_read_only_query(engine(), preview_query, max_rows=50)
                            st.session_state["sql_lab_schema_preview"] = {
                                "key": f"{schema}.{object_name}", "frame": preview["frame"]
                            }
                        except Exception as exc:
                            st.error(str(exc).strip() or "Preview could not be loaded.")
                    preview_state = st.session_state.get("sql_lab_schema_preview")
                    if preview_state and preview_state.get("key") == f"{schema}.{object_name}":
                        st.markdown("**Sample rows**")
                        render_table(preview_state["frame"], 330)
        except Exception as exc:
            st.error("The database schema could not be inspected. Check database permissions and connection health.")
            with st.expander("Schema diagnostic details"):
                st.exception(exc)

        with st.expander("Core warehouse table guide", expanded=False):
            guide_rows = [{"Table": name, "Purpose": note} for name, note in TABLE_NOTES.items()]
            render_table(pd.DataFrame(guide_rows), 420)

    with history_tab:
        section_heading("Your recent SQL activity", "A session-only record of successful and blocked query attempts. Nothing is written to PostgreSQL.")
        history = st.session_state.get("sql_lab_history", [])
        if history:
            history_frame = pd.DataFrame(history)
            render_table(history_frame, min(460, max(180, 46 + 34 * min(len(history_frame), 12))))
            st.download_button(
                "Download session history",
                history_frame.to_csv(index=False).encode("utf-8-sig"),
                file_name="bundesliga_sql_lab_session_history.csv",
                mime="text/csv",
                key="sql_lab_history_download",
            )
        else:
            st.info("No queries have been run in this session yet. Your successful runs will appear here.")

        st.divider()
        section_heading("Exercise 18 · Query performance benchmark", "Compare the measured rolling-form query plan before and after the dedicated indexes.")
        benchmark = ROOT / "reports" / "performance_benchmark.md"
        if benchmark.exists():
            st.markdown(benchmark.read_text(encoding="utf-8"))
        else:
            st.info("No measured benchmark report is available yet. The SQL Lab does not invent execution timings.")
        st.markdown("**Run the controlled benchmark from PowerShell**")
        st.code(".\\.venv\\Scripts\\python.exe scripts\\performance_benchmark.py", language="powershell")
        st.warning(
            "The benchmark manages database indexes and is intentionally not exposed as an in-browser button. "
            "Back up PostgreSQL before running it and use the documented script, which restores indexes in a finally block."
        )
else:
    st.info("Connect to PostgreSQL to open the SQL exercise library and schema explorer.")
