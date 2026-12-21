"""Database-backed quality rules. ERROR failures block model and mart refresh."""
from __future__ import annotations

from sqlalchemy import text


def _core_rules() -> list[tuple[str, str, str, str]]:
    return [
        ("match_primary_key_duplicates", "fact_match", "ERROR", "SELECT COUNT(*) FROM (SELECT match_id FROM fact_match GROUP BY match_id HAVING COUNT(*)>1) x"),
        ("home_away_teams_differ", "fact_match", "ERROR", "SELECT COUNT(*) FROM fact_match WHERE home_team_id=away_team_id"),
        ("negative_match_scores", "fact_match", "ERROR", "SELECT COUNT(*) FROM fact_match WHERE home_goals_ht<0 OR away_goals_ht<0 OR home_goals_ft<0 OR away_goals_ft<0"),
        ("kickoff_inside_season_window", "fact_match", "ERROR", "SELECT COUNT(*) FROM fact_match WHERE kickoff_utc < make_date(season_start_year,7,1) OR kickoff_utc >= make_date(season_start_year+1,7,1)"),
        ("missing_team_dimension", "fact_match", "ERROR", "SELECT COUNT(*) FROM fact_match m LEFT JOIN dim_team h ON h.team_id=m.home_team_id LEFT JOIN dim_team a ON a.team_id=m.away_team_id WHERE h.team_id IS NULL OR a.team_id IS NULL"),
        ("goal_match_reference_exists", "fact_goal", "ERROR", "SELECT COUNT(*) FROM fact_goal g LEFT JOIN fact_match m ON m.match_id=g.match_id WHERE m.match_id IS NULL"),
        ("negative_goal_event_score", "fact_goal", "ERROR", "SELECT COUNT(*) FROM fact_goal WHERE score_home_after<0 OR score_away_after<0"),
        ("goal_running_score_missing", "fact_goal", "WARN", "SELECT COUNT(*) FROM fact_goal WHERE score_home_after IS NULL OR score_away_after IS NULL"),
        ("goal_score_sequence_invalid", "fact_goal", "WARN", "WITH ordered AS (SELECT g.match_id,g.minute,g.goal_id,g.score_home_after,g.score_away_after,m.home_goals_ft,m.away_goals_ft,ROW_NUMBER() OVER(PARTITION BY g.match_id ORDER BY g.minute,g.goal_id) event_number,COALESCE(LAG(g.score_home_after) OVER(PARTITION BY g.match_id ORDER BY g.minute,g.goal_id),0) prev_home,COALESCE(LAG(g.score_away_after) OVER(PARTITION BY g.match_id ORDER BY g.minute,g.goal_id),0) prev_away FROM fact_goal g JOIN fact_match m USING(match_id) WHERE m.is_finished AND m.home_goals_ft IS NOT NULL AND m.away_goals_ft IS NOT NULL), bad AS (SELECT match_id FROM ordered GROUP BY match_id,home_goals_ft,away_goals_ft HAVING COUNT(*)=home_goals_ft+away_goals_ft AND (COUNT(*) FILTER(WHERE minute IS NULL OR score_home_after IS NULL OR score_away_after IS NULL OR score_home_after+score_away_after<>event_number OR score_home_after<prev_home OR score_away_after<prev_away)>0 OR (ARRAY_AGG(score_home_after ORDER BY minute DESC NULLS LAST,goal_id DESC))[1]<>home_goals_ft OR (ARRAY_AGG(score_away_after ORDER BY minute DESC NULLS LAST,goal_id DESC))[1]<>away_goals_ft)) SELECT COUNT(*) FROM bad"),
        ("goal_minute_valid", "fact_goal", "WARN", "SELECT COUNT(*) FROM fact_goal WHERE minute<0 OR minute>130"),
        ("goal_minute_missing", "fact_goal", "WARN", "SELECT COUNT(*) FROM fact_goal WHERE minute IS NULL"),
        ("goal_scorer_missing", "fact_goal", "WARN", "SELECT COUNT(*) FROM fact_goal WHERE scorer_id IS NULL OR scorer_id=0 OR NULLIF(BTRIM(scorer_name),'') IS NULL"),
        ("required_32_league_seasons_present", "fact_match", "ERROR", "SELECT COUNT(*) FROM (SELECT l.league_shortcut,y.season_start_year FROM (VALUES ('bl1'),('bl2')) l(league_shortcut) CROSS JOIN generate_series(2010,2025) y(season_start_year) LEFT JOIN (SELECT DISTINCT league_shortcut,season_start_year FROM fact_match) f USING(league_shortcut,season_start_year) WHERE f.league_shortcut IS NULL) x"),
        # The 306-fixture / all-finished rule applies to the fixed historical dataset only.
        # The active 2026/27 season is intentionally incomplete while fixtures are in progress.
        ("complete_season_306_matches", "fact_match", "ERROR", "SELECT COUNT(*) FROM (SELECT league_shortcut,season_start_year,COUNT(*) n,COUNT(*) FILTER (WHERE is_finished) f FROM fact_match WHERE season_start_year BETWEEN 2010 AND 2025 GROUP BY 1,2 HAVING COUNT(*)<>306 OR COUNT(*) FILTER (WHERE is_finished)<>306) x"),
        ("complete_season_18_teams", "fact_match", "ERROR", "SELECT COUNT(*) FROM (SELECT league_shortcut,season_start_year,COUNT(DISTINCT team_id) teams FROM (SELECT league_shortcut,season_start_year,home_team_id team_id FROM fact_match UNION ALL SELECT league_shortcut,season_start_year,away_team_id FROM fact_match) x GROUP BY 1,2 HAVING COUNT(DISTINCT team_id)<>18) y"),
        ("official_table_18_rows_per_season", "table_validation", "ERROR", "SELECT COUNT(*) FROM (SELECT l.league_shortcut,y.season_start_year,COUNT(v.team_id) n FROM (VALUES ('bl1'),('bl2')) l(league_shortcut) CROSS JOIN generate_series(2010,2025) y(season_start_year) LEFT JOIN table_validation v USING(league_shortcut,season_start_year) GROUP BY 1,2 HAVING COUNT(v.team_id)<>18) x"),
        ("complete_season_34_matches_per_team", "fact_team_match", "ERROR", "SELECT COUNT(*) FROM (SELECT league_shortcut,season_start_year,team_id,COUNT(*) n FROM fact_team_match GROUP BY 1,2,3 HAVING COUNT(*)<>34) x WHERE (league_shortcut,season_start_year) IN (SELECT league_shortcut,season_start_year FROM fact_match GROUP BY 1,2 HAVING COUNT(*)=306 AND COUNT(*) FILTER (WHERE is_finished)=306)"),
        ("official_points_exceptions_documented", "table_validation", "WARN", "SELECT COUNT(*) FROM table_validation WHERE official_data_status='VALID' AND points_diff<>0 AND (COALESCE(exception_reason,'')='' OR exception_reason LIKE 'REVIEW_REQUIRED:%')"),
        ("official_table_source_unusable", "table_validation", "WARN", "SELECT COUNT(*) FROM (SELECT league_shortcut,season_start_year FROM table_validation GROUP BY league_shortcut,season_start_year HAVING BOOL_OR(official_data_status<>'VALID')) x"),
        ("match_goal_count_reconciliation", "fact_goal", "WARN", "SELECT COUNT(*) FROM fact_match m LEFT JOIN (SELECT match_id,COUNT(*) n FROM fact_goal GROUP BY match_id) g ON g.match_id=m.match_id WHERE m.is_finished AND m.home_goals_ft IS NOT NULL AND m.away_goals_ft IS NOT NULL AND COALESCE(g.n,0)<>m.home_goals_ft+m.away_goals_ft"),
        ("matchday_present_for_scheduled_fixtures", "fact_match", "WARN", "SELECT COUNT(*) FROM fact_match WHERE matchday IS NULL"),
        ("finished_match_has_full_time_score", "fact_match", "WARN", "SELECT COUNT(*) FROM fact_match WHERE is_finished AND (home_goals_ft IS NULL OR away_goals_ft IS NULL)"),
    ]


def _model_rules() -> list[tuple[str, str, str, str]]:
    return [
        ("elo_rating_not_null_and_in_range", "elo_rating", "ERROR", "SELECT COUNT(*) FROM elo_rating WHERE rating_before IS NULL OR rating_after IS NULL OR rating_before NOT BETWEEN 1000 AND 2200 OR rating_after NOT BETWEEN 1000 AND 2200"),
        ("elo_rating_coverage", "elo_rating", "ERROR", "SELECT ABS((SELECT COUNT(*) FROM elo_rating) - 2*(SELECT COUNT(*) FROM fact_match WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL))"),
        ("model_prediction_coverage", "model_prediction", "ERROR", "SELECT ABS((SELECT COUNT(*) FROM model_prediction) - (SELECT COUNT(*) FROM fact_match))"),
        ("model_prediction_probabilities_sum_to_one", "model_prediction", "ERROR", "SELECT COUNT(*) FROM model_prediction WHERE ABS((p_home+p_draw+p_away)-1.0)>0.002"),
        ("model_baseline_probabilities_sum_to_one", "model_prediction", "ERROR", "SELECT COUNT(*) FROM model_prediction WHERE ABS((baseline_home+baseline_draw+baseline_away)-1.0)>0.002 OR baseline_home NOT BETWEEN 0 AND 1 OR baseline_draw NOT BETWEEN 0 AND 1 OR baseline_away NOT BETWEEN 0 AND 1"),
        ("model_prediction_label_matches_probabilities", "model_prediction", "ERROR", "SELECT COUNT(*) FROM model_prediction WHERE NOT ((predicted_outcome='H' AND p_home>=GREATEST(p_draw,p_away)-0.000002) OR (predicted_outcome='D' AND p_draw>=GREATEST(p_home,p_away)-0.000002) OR (predicted_outcome='A' AND p_away>=GREATEST(p_home,p_draw)-0.000002))"),
        ("model_test_actual_outcome_class_coverage", "model_prediction", "ERROR", "SELECT CASE WHEN COUNT(DISTINCT actual_outcome)=3 THEN 0 ELSE 1 END FROM model_prediction WHERE is_test AND actual_outcome IS NOT NULL"),
        ("model_prediction_split_is_time_based", "model_prediction", "ERROR", "SELECT COUNT(*) FROM model_prediction p JOIN fact_match m USING(match_id) WHERE p.is_test <> (m.season_start_year>=2019) OR ((p.actual_outcome IS NOT NULL) <> (m.is_finished AND m.home_goals_ft IS NOT NULL AND m.away_goals_ft IS NOT NULL))"),
        ("model_evaluation_required_metrics_present", "model_evaluation", "ERROR", "SELECT CASE WHEN COUNT(DISTINCT split_name || ':' || metric_name)=18 THEN 0 ELSE 1 END FROM model_evaluation WHERE metric_name IN ('brier_score','baseline_brier_score','multiclass_log_loss','accuracy','elo_favourite_win_share','predicted_draw_rate','actual_draw_rate','mean_predicted_draw_probability','draw_probability_gap') AND split_name IN ('train','test')"),
        ("model_test_brier_metric_present", "model_evaluation", "ERROR", "SELECT CASE WHEN COUNT(*)=1 THEN 0 ELSE 1 END FROM model_evaluation WHERE split_name='test' AND metric_name='brier_score' AND sample_size=(SELECT COUNT(*) FROM fact_match WHERE season_start_year BETWEEN 2019 AND 2025 AND is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL)"),
        ("model_train_brier_metric_present", "model_evaluation", "ERROR", "SELECT CASE WHEN COUNT(*)=1 THEN 0 ELSE 1 END FROM model_evaluation WHERE split_name='train' AND metric_name='brier_score' AND sample_size=(SELECT COUNT(*) FROM fact_match WHERE season_start_year BETWEEN 2010 AND 2018 AND is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL)"),
    ]


def _simulation_rules() -> list[tuple[str, str, str, str]]:
    return [
        ("simulation_title_probabilities_sum_to_one", "sim_results", "ERROR", "SELECT COUNT(*) FROM (SELECT league_shortcut,season_start_year,as_of_matchday,SUM(p_title) s FROM sim_results GROUP BY 1,2,3 HAVING ABS(SUM(p_title)-1.0)>0.001) x"),
        ("simulation_probabilities_valid", "sim_results", "ERROR", "SELECT COUNT(*) FROM sim_results WHERE p_title NOT BETWEEN 0 AND 1 OR p_top4 NOT BETWEEN 0 AND 1 OR p_relegation NOT BETWEEN 0 AND 1 OR n_sims<=0"),
        ("simulation_18_teams_per_snapshot", "sim_results", "ERROR", "SELECT COUNT(*) FROM (SELECT league_shortcut,season_start_year,as_of_matchday,COUNT(*) n FROM sim_results GROUP BY 1,2,3 HAVING COUNT(*)<>18) x"),
        ("simulation_top4_probability_mass", "sim_results", "ERROR", "SELECT COUNT(*) FROM (SELECT league_shortcut,season_start_year,as_of_matchday,SUM(p_top4) s FROM sim_results GROUP BY 1,2,3 HAVING ABS(SUM(p_top4)-4.0)>0.02) x"),
        ("simulation_relegation_probability_mass", "sim_results", "ERROR", "SELECT COUNT(*) FROM (SELECT league_shortcut,season_start_year,as_of_matchday,SUM(p_relegation) s FROM sim_results GROUP BY 1,2,3 HAVING ABS(SUM(p_relegation)-3.0)>0.02) x"),
        ("simulation_latest_season_matchday_coverage", "sim_results", "ERROR", "WITH season_days AS (SELECT league_shortcut,season_start_year,MAX(matchday) max_day FROM fact_match GROUP BY league_shortcut,season_start_year), latest AS (SELECT DISTINCT ON (league_shortcut) league_shortcut,season_start_year,max_day FROM season_days ORDER BY league_shortcut,season_start_year DESC), snapshots AS (SELECT league_shortcut,season_start_year,COUNT(DISTINCT as_of_matchday) n,MIN(as_of_matchday) min_day,MAX(as_of_matchday) max_day FROM sim_results GROUP BY league_shortcut,season_start_year) SELECT COUNT(*) FROM latest l LEFT JOIN snapshots s USING(league_shortcut,season_start_year) WHERE COALESCE(s.n,0)<>l.max_day+1 OR s.min_day<>0 OR s.max_day<>l.max_day"),
        ("simulation_run_count_consistent", "sim_results", "ERROR", "SELECT COUNT(*) FROM (SELECT league_shortcut,season_start_year,as_of_matchday FROM sim_results GROUP BY 1,2,3 HAVING MIN(n_sims)<=0 OR MIN(n_sims)<>MAX(n_sims)) x"),
    ]


def quality_rules(include_core_checks: bool = True, include_model_checks: bool = True,
                  include_simulation_checks: bool = True) -> list[tuple[str, str, str, str]]:
    """Expose the checks selected for a pipeline stage (useful for tests and audit)."""
    rules: list[tuple[str, str, str, str]] = []
    if include_core_checks:
        rules.extend(_core_rules())
    if include_model_checks:
        rules.extend(_model_rules())
    if include_simulation_checks:
        rules.extend(_simulation_rules())
    return rules


def run_quality_checks(engine, run_id: int | None = None, *, include_core_checks: bool = True,
                       include_model_checks: bool = True, include_simulation_checks: bool = True) -> list[dict]:
    """Run only checks for artifacts actually produced in this pipeline stage.

    Skipped model/simulation stages are omitted, never reported as passing merely
    because their tables are empty. The pipeline summary records those stages as NOT_RUN.
    """
    rules = quality_rules(include_core_checks, include_model_checks, include_simulation_checks)
    results: list[dict] = []
    with engine.begin() as conn:
        for name, table_name, severity, sql in rules:
            failed = int(conn.execute(text(sql)).scalar_one())
            details = f"{failed} rows failed"
            if name == "goal_minute_missing":
                total = int(conn.execute(text("SELECT COUNT(*) FROM fact_goal")).scalar_one())
                pct = (100.0 * failed / total) if total else 0.0
                details = f"{failed} of {total} goal rows have no source minute ({pct:.2f}%). Preserved as NULL."
            elif name == "goal_running_score_missing":
                total = int(conn.execute(text("SELECT COUNT(*) FROM fact_goal")).scalar_one())
                reconstructed = int(conn.execute(text("SELECT COUNT(*) FROM fact_goal WHERE score_is_reconstructed")).scalar_one())
                pct = (100.0 * failed / total) if total else 0.0
                details = f"{failed} of {total} goal rows lack a complete running score ({pct:.2f}%); {reconstructed} score values were reconstructed only where scoring_team_id made it deterministic."
            elif name == "goal_score_sequence_invalid":
                details = f"{failed} matches have count-reconciled goal events but an invalid chronological running-score sequence; these matches have incomplete or invalid event sequences (unknown minutes, missing running scores or non-monotonic score progression) and are excluded from sequence-dependent comeback and late-goal analysis."
            elif name == "goal_scorer_missing":
                total = int(conn.execute(text("SELECT COUNT(*) FROM fact_goal")).scalar_one())
                pct = (100.0 * failed / total) if total else 0.0
                details = f"{failed} of {total} goal rows lack a usable scorer identity ({pct:.2f}%). Raw source values were retained."
            elif name == "match_goal_count_reconciliation":
                diagnostic = conn.execute(text("""
                    SELECT COUNT(*) FILTER (WHERE COALESCE(g.n,0)<m.home_goals_ft+m.away_goals_ft) AS too_few,
                           COUNT(*) FILTER (WHERE COALESCE(g.n,0)>m.home_goals_ft+m.away_goals_ft) AS too_many
                    FROM fact_match m LEFT JOIN (SELECT match_id,COUNT(*) n FROM fact_goal GROUP BY match_id) g
                      ON g.match_id=m.match_id
                    WHERE m.is_finished AND m.home_goals_ft IS NOT NULL AND m.away_goals_ft IS NOT NULL
                      AND COALESCE(g.n,0)<>m.home_goals_ft+m.away_goals_ft
                """)).mappings().one()
                details = f"{failed} matches mismatch; too_few_goal_events={diagnostic['too_few']}; too_many_goal_events={diagnostic['too_many']}. Provider event records retained without fabrication."
            row = {"rule_name": name, "table_name": table_name, "severity": severity,
                   "passed": failed == 0, "failed_rows": failed, "details": details}
            results.append(row)
            conn.execute(text("""
                INSERT INTO dq_results(run_id,rule_name,table_name,severity,passed,failed_rows,details)
                VALUES (:run_id,:rule_name,:table_name,:severity,:passed,:failed_rows,:details)
            """), {**row, "run_id": run_id})
    return results


def has_error_failures(results: list[dict]) -> bool:
    return any(r["severity"] == "ERROR" and not r["passed"] for r in results)
