"""One-command ETL, validation, leakage-aware Elo and matchday season simulation."""
from __future__ import annotations

import argparse
import json
import random
import time
from datetime import datetime, timezone

from src.config import APP_MODE, LEAGUES, RAW_DIR, SEASONS, DEFAULT_SIMULATIONS, ROOT
from src.database.connection import get_engine, execute_schema
from src.extract.historical import collect_full, collect_incremental
from src.extract.client import OpenLigaDBClient
from src.transform.parser import parse_season, parse_official_table
from src.database.loader import load_season
from src.database.reference_loader import load_reference_data
from src.pipeline_log import start_step, finish_step
from src.quality.checks import run_quality_checks, has_error_failures


def _run_logged(engine, step: str, callback, max_retries: int = 3):
    """Execute an idempotent step with up to three logged attempts."""
    last_error = None
    for attempt in range(1, max_retries + 1):
        run_id = start_step(engine, f"{step}_attempt_{attempt}")
        try:
            result = callback()
            extracted = int(result.get("rows_extracted", result.get("matches_downloaded", 0))) if isinstance(result, dict) else 0
            loaded = int(result.get("rows_loaded", sum(result.values()) if isinstance(result, dict) and all(isinstance(v, int) for v in result.values()) else 0)) if isinstance(result, dict) else 0
            finish_step(engine, run_id, "SUCCESS", extracted, loaded)
            return result
        except Exception as exc:
            last_error = exc
            finish_step(engine, run_id, "FAILED", error=str(exc))
            if attempt < max_retries:
                time.sleep((2 ** (attempt - 1)) + random.uniform(0.1, 0.5))
    raise RuntimeError(f"Pipeline step '{step}' failed after {max_retries} attempts: {last_error}") from last_error


def load_raw_files(engine) -> dict:
    total_matches = total_goals = 0
    loaded_seasons = 0
    errors = []
    for league in LEAGUES:
        for season in SEASONS:
            match_file = RAW_DIR / f"{league}_{season}.json"
            table_file = RAW_DIR / f"{league}_{season}_official_table.json"
            if not match_file.exists():
                continue
            try:
                raw_matches = json.loads(match_file.read_text(encoding="utf-8-sig"))
                parsed = parse_season(raw_matches, league, season)
                from src.transform.schemas import validate_parsed_data
                validate_parsed_data(parsed)
                official = None
                if table_file.exists():
                    official_raw = json.loads(table_file.read_text(encoding="utf-8-sig"))
                    official = parse_official_table(official_raw, league, season)
                counts = load_season(engine, parsed, league, season, official)
                total_matches += counts["fact_match"]
                total_goals += counts["fact_goal"]
                loaded_seasons += 1
            except Exception as exc:
                errors.append({"league": league, "season": season, "error": str(exc)})
    result = {"seasons_loaded": loaded_seasons, "rows_extracted": total_matches + total_goals,
              "rows_loaded": total_matches + total_goals, "matches_loaded": total_matches,
              "goals_loaded": total_goals, "errors": errors}
    if errors:
        raise RuntimeError("One or more raw season files failed to transform/load: " + json.dumps(errors[:10]))
    if loaded_seasons == 0:
        raise RuntimeError("No raw season files found. Run extraction or place the required JSON files in data/raw.")
    return result


def _run_quality_step(engine, step_name: str, *, include_core: bool, include_model: bool,
                      include_simulation: bool) -> list[dict]:
    """Run a DQ stage and attach its results to one ETL run log entry."""
    run_id = start_step(engine, step_name)
    try:
        results = run_quality_checks(
            engine, run_id,
            include_core_checks=include_core,
            include_model_checks=include_model,
            include_simulation_checks=include_simulation,
        )
        finish_step(engine, run_id, "SUCCESS", rows_extracted=len(results), rows_loaded=len(results))
        return results
    except Exception as exc:
        finish_step(engine, run_id, "FAILED", error=str(exc))
        raise


def run_latest_season_simulations(engine, n_sims: int = DEFAULT_SIMULATIONS, seed: int = 42) -> dict:
    """Persist one reproducible 10,000-run probability snapshot after every matchday.

    The latest season is selected independently for each league. Matchday 0 is
    the preseason baseline; the final matchday is retained as a deterministic
    end-of-season validation point.
    """
    from sqlalchemy import text
    import pandas as pd
    from src.models.simulation import simulate_from_database

    summary = {}
    total_rows_written = 0
    snapshot_frames = []
    latest_seasons = []
    for league_index, league in enumerate(LEAGUES):
        with engine.connect() as conn:
            row = conn.execute(text("""
                SELECT season_start_year, MAX(matchday) AS max_matchday
                FROM fact_match WHERE league_shortcut=:league
                GROUP BY season_start_year ORDER BY season_start_year DESC LIMIT 1
            """), {"league": league}).mappings().first()
        if row is None or row["max_matchday"] is None:
            raise RuntimeError(f"No matchday data available for simulation in {league}")
        season = int(row["season_start_year"])
        max_day = int(row["max_matchday"])
        rows_written = 0
        latest_seasons.append((league, season))
        for matchday in range(0, max_day + 1):
            result = simulate_from_database(
                engine, league, season, matchday,
                n_sims=n_sims, seed=seed + (league_index * 1000) + matchday,
            )
            if len(result) != 18:
                raise RuntimeError(f"{league} {season} matchday {matchday}: expected 18 simulation rows, got {len(result)}")
            snapshot_frames.append(result)
            rows_written += len(result)
        total_rows_written += rows_written
        summary[f"{league}_{season}"] = {
            "status": "COMPLETE", "matchdays": max_day + 1,
            "first_matchday": 0, "last_matchday": max_day,
            "teams_per_snapshot": 18, "simulations_per_snapshot": n_sims,
            "rows_written": rows_written,
        }
    # Replace both latest-season matchday curves in one transaction. If any
    # snapshot computation fails above, the previously valid curves remain
    # untouched; a database insert failure rolls the complete replacement back.
    combined = pd.concat(snapshot_frames, ignore_index=True)
    with engine.begin() as conn:
        for league, season in latest_seasons:
            conn.execute(text("DELETE FROM sim_results WHERE league_shortcut=:league AND season_start_year=:season"),
                         {"league": league, "season": season})
        combined.to_sql("sim_results", conn, if_exists="append", index=False, method="multi")
    summary["rows_loaded"] = total_rows_written
    return summary


def run_pipeline(mode: str = "full", force_extract: bool = False, skip_model: bool = False,
                 skip_simulation: bool = False, n_sims: int = DEFAULT_SIMULATIONS, seed: int = 42,
                 from_raw: bool = False, models_only: bool = False,
                 include_reference_endpoints: bool = False) -> dict:
    if APP_MODE == "cloud":
        raise PermissionError(
            "The hosted cloud application is read-only. Run ETL maintenance from "
            "a separate operator environment with an explicitly managed writer connection."
        )
    if include_reference_endpoints and (from_raw or mode != "full" or models_only):
        raise ValueError("--include-reference-endpoints is for full API extraction. Run a full extraction; cached match and table files are skipped.")
    if models_only and skip_model:
        raise ValueError("--models-only cannot be combined with --skip-model")

    engine = get_engine()
    execute_schema(engine)
    summary: dict = {
        "started_at": datetime.now(timezone.utc).isoformat(),
        "mode": "models_only" if models_only else mode,
        "source": "existing_postgresql_facts" if models_only else ("local_raw_json" if from_raw else "openligadb_cache_first"),
    }

    if models_only:
        summary["extraction"] = {"status": "NOT_RUN", "reason": "--models-only uses the existing PostgreSQL facts; no API calls"}
        summary["load"] = {"status": "NOT_RUN", "reason": "--models-only uses the already-loaded PostgreSQL facts"}
    else:
        client = OpenLigaDBClient()
        if from_raw:
            summary["extraction"] = {"status": "NOT_RUN", "reason": "--from-raw rebuilds only from local raw JSON; no API calls"}
        else:
            summary["extraction"] = _run_logged(
                engine, f"extract_{mode}",
                lambda: collect_full(client, force=force_extract, include_reference_endpoints=include_reference_endpoints) if mode == "full" else collect_incremental(client),
            )
        summary["load"] = _run_logged(engine, "transform_and_load", lambda: load_raw_files(engine))
        summary["reference_data"] = _run_logged(
            engine, "load_optional_reference_data", lambda: load_reference_data(engine)
        )

    # Pre-model checks validate only source facts. Empty model tables are not tested
    # and can therefore never be incorrectly reported as passing.
    summary["data_quality"] = _run_quality_step(
        engine, "source_data_quality_checks", include_core=True,
        include_model=False, include_simulation=False,
    )
    source_errors = [r for r in summary["data_quality"] if r["severity"] == "ERROR" and not r["passed"]]
    if source_errors:
        raise RuntimeError("Source ERROR-level data-quality checks failed; model and marts were blocked. " + json.dumps(source_errors, indent=2))

    if skip_model:
        summary["model"] = {"status": "NOT_RUN", "reason": "--skip-model was specified"}
        summary["simulation"] = {"status": "NOT_RUN", "reason": "Season simulations require a completed Elo model"}
    else:
        def model():
            from src.models.service import fit_and_persist
            result = fit_and_persist(engine)
            result["rows_extracted"] = result.get("prediction_rows", 0)
            result["rows_loaded"] = result.get("elo_rows", 0) + result.get("prediction_rows", 0)
            return result
        model_result = _run_logged(engine, "fit_elo_and_evaluate", model)
        summary["model"] = {"status": "COMPLETE", **model_result}

        if skip_simulation:
            summary["simulation"] = {"status": "NOT_RUN", "reason": "--skip-simulation was specified"}
        else:
            summary["simulation"] = _run_logged(
                engine, "latest_season_matchday_simulations",
                lambda: run_latest_season_simulations(engine, n_sims=n_sims, seed=seed),
            )

        post_results = _run_quality_step(
            engine, "model_simulation_quality_checks", include_core=False,
            include_model=True, include_simulation=not skip_simulation,
        )
        summary["post_model_data_quality"] = post_results
        post_errors = [r for r in post_results if r["severity"] == "ERROR" and not r["passed"]]
        if post_errors:
            with engine.begin() as conn:
                if not skip_simulation:
                    conn.exec_driver_sql("DELETE FROM sim_results")
                conn.exec_driver_sql("DELETE FROM model_calibration; DELETE FROM model_evaluation; DELETE FROM model_prediction; DELETE FROM elo_rating;")
            raise RuntimeError("Post-model ERROR checks failed; invalid model outputs were removed. " + json.dumps(post_errors, indent=2))

    def refresh_analytical_marts():
        from src.analytics.marts import refresh_marts
        return refresh_marts(engine)
    summary["marts"] = _run_logged(engine, "refresh_analytical_marts", refresh_analytical_marts)

    summary["status"] = "SUCCESS"
    summary["completed_at"] = datetime.now(timezone.utc).isoformat()
    summary_path = ROOT / "reports" / "pipeline_latest.json"
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Bundesliga Match Intelligence end-to-end pipeline")
    parser.add_argument("--mode", choices=["full", "incremental"], default="full")
    parser.add_argument("--force-extract", action="store_true", help="Re-download cached historical season/table responses")
    parser.add_argument("--skip-model", action="store_true", help="Skip Elo training and evaluation")
    parser.add_argument("--skip-simulation", action="store_true", help="Skip season simulations")
    parser.add_argument("--models-only", action="store_true", help="Use existing PostgreSQL facts; skip API extraction and raw loading, then run Elo, simulations and marts")
    parser.add_argument("--simulations", type=int, default=DEFAULT_SIMULATIONS)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--from-raw", action="store_true", help="Never call the API; rebuild from saved raw JSON only")
    parser.add_argument("--include-reference-endpoints", action="store_true",
                        help="Also collect and load getavailableteams and getgoalgetters JSON. Existing match/table raw files are skipped.")
    args = parser.parse_args()
    try:
        result = run_pipeline(args.mode, args.force_extract, args.skip_model, args.skip_simulation,
                              args.simulations, args.seed, args.from_raw, args.models_only,
                              args.include_reference_endpoints)
        print(json.dumps(result, indent=2, default=str))
    except Exception as exc:
        failure = {
            "status": "FAILED",
            "mode": "models_only" if args.models_only else args.mode,
            "failed_at": datetime.now(timezone.utc).isoformat(),
            "error": f"{type(exc).__name__}: {exc}",
        }
        report_path = ROOT / "reports" / "pipeline_latest.json"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(failure, indent=2), encoding="utf-8")
        raise


if __name__ == "__main__":
    main()
