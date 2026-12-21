"""Create a strict acceptance summary from live pipeline and deliverable validators."""
from __future__ import annotations
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"


def read_json(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"Required validation report not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    pipeline = read_json(REPORTS / "pipeline_latest.json")
    sql = read_json(REPORTS / "sql_validation" / "latest.json")
    dashboard = read_json(REPORTS / "dashboard_validation.json")
    performance = read_json(REPORTS / "performance_benchmark.json")
    insights_path = REPORTS / "insights_report.md"

    source_dq = pipeline.get("data_quality", [])
    model_dq = pipeline.get("post_model_data_quality", [])
    all_dq = source_dq + model_dq
    dq_errors = [r for r in all_dq if r.get("severity") == "ERROR" and not r.get("passed", False)]

    model = pipeline.get("model", {})
    simulation = pipeline.get("simulation", {})
    simulation_sets = [
        (name, value) for name, value in simulation.items()
        if name != "rows_loaded" and isinstance(value, dict)
    ]
    simulation_coverage = {
        name: {
            "status": value.get("status"),
            "matchdays": value.get("matchdays"),
            "teams_per_snapshot": value.get("teams_per_snapshot"),
            "simulations_per_snapshot": value.get("simulations_per_snapshot"),
            "rows_written": value.get("rows_written"),
        }
        for name, value in simulation_sets
    }
    pipeline_ok = (
        pipeline.get("status") == "SUCCESS"
        and not dq_errors
        and model.get("status") == "COMPLETE"
        and {name.split("_", 1)[0] for name, _ in simulation_sets} >= {"bl1", "bl2"}
        and all(value.get("status") == "COMPLETE" for _, value in simulation_sets)
        and all(int(value.get("simulations_per_snapshot", 0)) == 10000 for _, value in simulation_sets)
    )
    sql_ok = sql.get("status") == "PASS" and int(sql.get("read_only_statements_executed", 0)) >= 18
    dashboard_ok = dashboard.get("status") == "PASS" and int(dashboard.get("pages_tested", 0)) >= 8
    insights_ok = insights_path.exists() and insights_path.stat().st_size > 1000
    performance_ok = (
        performance.get("status") == "PASS"
        and performance.get("indexes_restored") is True
        and performance.get("before_ms") is not None
        and performance.get("after_ms") is not None
    )
    checks = {
        "pipeline_and_model": pipeline_ok,
        "all_required_latest_season_simulations_10k": pipeline_ok,
        "sql_exercises_01_to_17_executed": sql_ok,
        "streamlit_pages_rendered": dashboard_ok,
        "query_18_explain_analyze_measured": performance_ok,
        "database_backed_insights_report_created": insights_ok,
        "no_error_level_data_quality_failures": not dq_errors,
    }

    result = {
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "model_metrics": {
            "train": model.get("train_metrics"),
            "test": model.get("test_metrics"),
            "training_matches": model.get("train_metrics", {}).get("sample_size"),
            "test_matches": model.get("test_metrics", {}).get("sample_size"),
        },
        "simulation_coverage": simulation_coverage,
        "sql_statements_executed": sql.get("read_only_statements_executed"),
        "dashboard_pages_tested": dashboard.get("pages_tested"),
        "insights_report": str(insights_path.relative_to(ROOT)) if insights_ok else None,
        "warehouse_counts": pipeline.get("load", {}).get("rows_loaded"),
        "performance": {
            "before_ms": performance.get("before_ms"),
            "after_ms": performance.get("after_ms"),
            "relative_change_percent": performance.get("relative_change_percent"),
        },
        "source_data_warnings": [r for r in source_dq if r.get("severity") == "WARN" and not r.get("passed", False)],
        "model_simulation_warnings": [r for r in model_dq if r.get("severity") == "WARN" and not r.get("passed", False)],
        "notes": [
            "OpenLigaDB source gaps are disclosed and preserved; the pipeline does not invent missing goals, minutes or scorers.",
            "PASS means the live project pipeline, SQL exercises, Streamlit page renders and measured EXPLAIN benchmark all completed in this local environment.",
            "Simulation coverage is explicitly scoped to the latest loaded season in each league; older selected seasons can be simulated with the documented CLI.",
        ],
    }
    out = REPORTS / "final_validation_summary.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    print(json.dumps(result, indent=2, default=str))
    if result["status"] != "PASS":
        raise RuntimeError("Final acceptance validation incomplete; see reports/final_validation_summary.json")
    print("PASS: final validation summary written to reports/final_validation_summary.json")


if __name__ == "__main__":
    main()
