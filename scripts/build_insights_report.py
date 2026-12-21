"""Build a factual, database-backed project insights report after validation."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "reports" / "insights_report.md"


def md_table(frame: pd.DataFrame, limit: int | None = None) -> str:
    if frame is None or frame.empty:
        return "_No rows returned._"
    view = frame.head(limit) if limit else frame
    columns = [str(c) for c in view.columns]
    lines = ["| " + " | ".join(columns) + " |", "|" + "|".join(["---"] * len(columns)) + "|"]
    for row in view.itertuples(index=False, name=None):
        values = []
        for value in row:
            if pd.isna(value):
                text_value = "—"
            elif isinstance(value, float):
                text_value = f"{value:.3f}" if abs(value) < 100 else f"{value:,.1f}"
            else:
                text_value = str(value)
            values.append(text_value.replace("|", "\\|"))
        lines.append("| " + " | ".join(values) + " |")
    return "\n".join(lines)


def read_json(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def main() -> None:
    from src.database.connection import get_engine

    engine = get_engine()
    with engine.connect() as conn:
        counts = pd.read_sql(text("""
            SELECT
              (SELECT COUNT(*) FROM fact_match) matches,
              (SELECT COUNT(*) FROM fact_goal) goal_events,
              (SELECT COUNT(DISTINCT (league_shortcut,season_start_year)) FROM fact_match) league_seasons,
              (SELECT COUNT(*) FROM dim_team) clubs,
              (SELECT COUNT(*) FROM elo_rating) elo_rows,
              (SELECT COUNT(*) FROM model_prediction) prediction_rows,
              (SELECT COUNT(*) FROM sim_results) simulation_rows
        """), conn).iloc[0].to_dict()

        champions = pd.read_sql(text("""
            WITH ranked AS (
              SELECT league_shortcut,season_start_year,team_id,points,goal_difference,goals_for,position,
                     RANK() OVER(PARTITION BY league_shortcut,season_start_year
                       ORDER BY points DESC,goal_difference DESC,goals_for DESC) source_rank
              FROM mart_team_season
            )
            SELECT r.league_shortcut,r.season_start_year,t.team_name,r.points,r.goal_difference
            FROM ranked r JOIN dim_team t USING(team_id)
            WHERE source_rank=1
            ORDER BY r.league_shortcut,r.season_start_year
        """), conn)

        outcomes = pd.read_sql(text("""
            SELECT league_shortcut,season_start_year,COUNT(*) matches,
              100.0*COUNT(*) FILTER(WHERE home_goals_ft>away_goals_ft)/COUNT(*) home_win_pct,
              100.0*COUNT(*) FILTER(WHERE home_goals_ft=away_goals_ft)/COUNT(*) draw_pct,
              100.0*COUNT(*) FILTER(WHERE home_goals_ft<away_goals_ft)/COUNT(*) away_win_pct,
              AVG(home_goals_ft+away_goals_ft) goals_per_match
            FROM fact_match
            WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL
            GROUP BY 1,2 ORDER BY 1,2
        """), conn)

        attendance = pd.read_sql(text("""
            SELECT league_shortcut,season_start_year,
              CASE WHEN attendance=0 THEN 'ZERO_ATTENDANCE'
                   WHEN attendance IS NULL THEN 'MISSING_ATTENDANCE'
                   ELSE 'ATTENDANCE_RECORDED' END attendance_group,
              COUNT(*) matches,
              100.0*COUNT(*) FILTER(WHERE home_goals_ft>away_goals_ft)/COUNT(*) home_win_pct
            FROM fact_match
            WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL
              AND season_start_year BETWEEN 2018 AND 2022
            GROUP BY 1,2,3 ORDER BY 1,2,3
        """), conn)

        top_scorers = pd.read_sql(text("""
            WITH reliable_matches AS (
              SELECT m.match_id,m.league_shortcut,m.season_start_year
              FROM fact_match m JOIN fact_goal g USING(match_id)
              WHERE m.is_finished AND m.home_goals_ft IS NOT NULL AND m.away_goals_ft IS NOT NULL
              GROUP BY m.match_id,m.league_shortcut,m.season_start_year,m.home_goals_ft,m.away_goals_ft
              HAVING COUNT(*)=m.home_goals_ft+m.away_goals_ft
                AND COUNT(*) FILTER(WHERE NOT g.is_own_goal AND
                  (g.scorer_id IS NULL OR g.scorer_id=0 OR NULLIF(BTRIM(g.scorer_name),'') IS NULL))=0
            ), scorers AS (
              SELECT m.league_shortcut,m.season_start_year,g.scorer_name,
                     COUNT(*) goals,COUNT(*) FILTER(WHERE g.is_penalty) penalties
              FROM fact_goal g JOIN reliable_matches m USING(match_id)
              WHERE NOT g.is_own_goal
              GROUP BY 1,2,3
            )
            SELECT league_shortcut,season_start_year,scorer_name,goals,penalties,
                   penalties::numeric/NULLIF(goals,0) penalty_share
            FROM scorers ORDER BY goals DESC,season_start_year DESC,scorer_name LIMIT 20
        """), conn)

        elo_top = pd.read_sql(text("""
            SELECT t.team_name,e.rating_after,m.kickoff_utc,m.league_shortcut,m.season_start_year
            FROM elo_rating e JOIN fact_match m USING(match_id) JOIN dim_team t USING(team_id)
            ORDER BY e.rating_after DESC LIMIT 10
        """), conn)

        goal_quality = pd.read_sql(text("""
            SELECT m.league_shortcut,m.season_start_year,COUNT(*) matches,
              COUNT(*) FILTER(WHERE COALESCE(g.n,0)=m.home_goals_ft+m.away_goals_ft) reconciled_matches,
              COUNT(*) FILTER(WHERE COALESCE(g.n,0)<>m.home_goals_ft+m.away_goals_ft) mismatches
            FROM fact_match m LEFT JOIN (SELECT match_id,COUNT(*) n FROM fact_goal GROUP BY match_id) g USING(match_id)
            WHERE m.is_finished AND m.home_goals_ft IS NOT NULL AND m.away_goals_ft IS NOT NULL
            GROUP BY 1,2 ORDER BY 1,2
        """), conn)

        official = pd.read_sql(text("""
            SELECT league_shortcut,season_start_year,official_data_status,COUNT(*) team_rows
            FROM table_validation GROUP BY 1,2,3
            HAVING BOOL_OR(official_data_status<>'VALID')
            ORDER BY 1,2
        """), conn)

        model_metrics = pd.read_sql(text("""
            SELECT split_name,metric_name,metric_value,sample_size
            FROM model_evaluation
            WHERE calculated_at=(SELECT MAX(calculated_at) FROM model_evaluation)
            ORDER BY split_name,metric_name
        """), conn)

        simulation_coverage = pd.read_sql(text("""
            SELECT league_shortcut,season_start_year,COUNT(DISTINCT as_of_matchday) snapshots,
                   MIN(as_of_matchday) first_matchday,MAX(as_of_matchday) last_matchday,
                   MIN(n_sims) min_simulations,MAX(n_sims) max_simulations
            FROM sim_results GROUP BY 1,2 ORDER BY 1,2
        """), conn)

    pipeline = read_json(ROOT / "reports" / "pipeline_latest.json")
    source_warnings = [r for r in pipeline.get("data_quality", []) if r.get("severity") == "WARN" and not r.get("passed", True)]
    model_warnings = [r for r in pipeline.get("post_model_data_quality", []) if r.get("severity") == "WARN" and not r.get("passed", True)]
    performance = read_json(ROOT / "reports" / "performance_benchmark.json")

    lines = [
        "# Bundesliga Match Intelligence — Results and Insights",
        "",
        "This report is generated from the local PostgreSQL warehouse after the model, simulation, SQL and dashboard validation steps. It contains observed project results; it does not fill missing OpenLigaDB values or invent match events.",
        "",
        "## Dataset coverage",
        "",
        md_table(pd.DataFrame([counts])),
        "",
        "The intended historical scope is BL1 and BL2, seasons 2010–2025. Completeness checks are recorded in `reports/pipeline_latest.json` and the `dq_results` table.",
        "",
        "## Champions and reconstructed final tables",
        "",
        md_table(champions),
        "",
        "The table is reconstructed from finished match results using 3 points for a win, 1 for a draw and 0 for a loss. Ranking uses points, goal difference and goals scored; exact ties share a rank.",
        "",
        "## Match outcomes and scoring by season",
        "",
        md_table(outcomes),
        "",
        "## Attendance and home advantage context",
        "",
        md_table(attendance),
        "",
        "Zero attendance and missing attendance are kept in separate groups. A missing attendance value is not interpreted as proof that a match was played behind closed doors.",
        "",
        "## Top goal scorers",
        "",
        md_table(top_scorers),
        "",
        "Scorer totals exclude own goals and matches whose provider goal-event count does not reconcile with the full-time score. This is deliberately conservative given the event-level source gaps.",
        "",
        "## Highest Elo ratings",
        "",
        md_table(elo_top),
        "",
        "## Goal-event reconciliation by season",
        "",
        md_table(goal_quality),
        "",
        "The official final score is treated as the match result source. Goal-event counts are not artificially altered to force agreement.",
        "",
        "## Official-table source exceptions",
        "",
        md_table(official),
        "",
        "## Elo model evaluation",
        "",
        md_table(model_metrics),
        "",
        "Accuracy is the share of top-probability 1X2 classes that match the result. Elo-favourite win share is the share of matches won by the side favoured by pre-match Elo; draws count as not winning the favourite. The model-quality gate requires the test predictions to include all three modal outcome classes.",
        "",
        "## Season simulation coverage",
        "",
        md_table(simulation_coverage),
        "",
        "The standard one-command run creates 10,000 vectorized Monte Carlo simulations for each matchday in the latest loaded season in each league. Historical season snapshots can be generated using the documented simulation CLI.",
        "",
        "## Pipeline data-quality warnings",
        "",
    ]

    if source_warnings or model_warnings:
        for warning in source_warnings + model_warnings:
            lines.append(f"- **{warning.get('rule_name')}** ({warning.get('failed_rows')} rows): {warning.get('details')}")
    else:
        lines.append("- No non-passing warning checks were returned by the latest pipeline run.")
    lines += [
        "",
        "These are provider/source limitations where indicated. Missing goal minutes, incomplete scorer metadata and event-count mismatches are preserved and exposed. They limit the affected goal-timing and scorer analyses; they do not change the full-time match-result-based Elo model.",
        "",
        "## Query performance benchmark",
        "",
        f"- Before indexes: {performance.get('before_ms', 'not measured')} ms",
        f"- After indexes: {performance.get('after_ms', 'not measured')} ms",
        f"- Relative change: {performance.get('relative_change_percent', 'not available')}%",
        "",
        "See `reports/performance_benchmark.md` for the full EXPLAIN ANALYZE plans and actual execution times.",
        "",
        "## Reproducibility and interpretation",
        "",
        "Raw OpenLigaDB responses remain the source evidence. The ETL is rebuilt from the local raw layer without further API calls when `--from-raw` is used. All predictions are generated before the corresponding match update; exact same-kickoff matches share the same pre-kickoff Elo state. Model parameters and historical baselines are fitted on 2010–2018 only; 2019–2025 is the held-out test period.",
        "",
        "**Source attribution:** OpenLigaDB. See the project README for API, usage and ODbL license references.",
        "",
    ]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"PASS: generated {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
