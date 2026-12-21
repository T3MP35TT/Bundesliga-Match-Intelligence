"""Capture compact summaries from the currently selected page and inner tab.

All values come from DataFrames, Series and scalars already computed by the page.
This module does not issue SQL, API or model calls.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pandas as pd


def _get(obj: Any, key: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, Mapping):
        return obj.get(key, default)
    if isinstance(obj, pd.Series):
        return obj.get(key, default)
    try:
        return getattr(obj, key)
    except (AttributeError, TypeError):
        return default


def _num(value: Any, default: float | None = None) -> float | None:
    try:
        if value is None or pd.isna(value):
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _int(value: Any, default: int | None = None) -> int | None:
    number = _num(value, None)
    return int(number) if number is not None else default


def _fmt_pct(value: Any) -> str | None:
    number = _num(value)
    if number is None:
        return None
    return f"{number * 100:.1f}%" if abs(number) <= 1 else f"{number:.1f}%"


def _season_label(value: Any) -> str | None:
    year = _int(value)
    if year is None:
        return None
    return f"{year}/{str(year + 1)[-2:]}"


def _base(ns: Mapping[str, Any]) -> str | None:
    explicit = ns.get("league_title")
    if explicit:
        league = str(explicit)
    else:
        raw = ns.get("league")
        names = ns.get("league_names") or {}
        league = str(names.get(raw, raw)) if raw else ""
        league = {"BL1": "1. Bundesliga", "BL2": "2. Bundesliga", "bl1": "1. Bundesliga", "bl2": "2. Bundesliga"}.get(league, league)
    season = ns.get("season_title") or _season_label(ns.get("season"))
    parts = [str(item) for item in (league, season) if item not in (None, "")]
    return " · ".join(parts) if parts else None


def _item(label: str, value: Any, detail: Any = None) -> dict[str, str] | None:
    if value is None or str(value).strip() in {"", "nan", "None", "NaN"}:
        return None
    out = {"label": str(label), "value": str(value)}
    if detail not in (None, ""):
        out["detail"] = str(detail)
    return out


def _first_row(frame: Any) -> Any:
    if isinstance(frame, pd.DataFrame) and not frame.empty:
        return frame.iloc[0]
    return None


def _frame_count(frame: Any) -> int | None:
    return len(frame) if isinstance(frame, pd.DataFrame) else None


def _metrics_for_page(slug: str, ns: Mapping[str, Any], active_tab: str | None = None) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    base = _base(ns)

    if slug == "0_Home":
        guide = active_tab or "Project overview"
        rows.append(_item("Project guide", guide, "Selected documentation section"))
        rows.append(_item("Competitions", "1. Bundesliga + 2. Bundesliga", "Coverage scope"))
        rows.append(_item("Forecast engine", "Chronological Elo + Monte Carlo", "Match probabilities and season simulations"))
        guide_details = {
            "Project overview": ("Platform scope", "1. Bundesliga + 2. Bundesliga"),
            "How to launch": ("Runtime", "Docker Compose · PostgreSQL · Streamlit"),
            "Pipeline & models": ("Forecast engine", "Chronological Elo + Monte Carlo"),
            "Project structure": ("Code layout", "analysis_pages · sections · app_pages · src"),
            "Reproducibility": ("Validation", "Pinned environment · fixed chronological evaluation"),
        }
        label, value = guide_details.get(guide, ("Project scope", "Football analytics"))
        rows.append(_item(label, value, "Project guide"))
        rows.append(_item("Data source", "OpenLigaDB", "Public match and competition records"))
        rows.append(_item("Warehouse", "PostgreSQL 16 + PostGIS", "Docker-backed local database"))

    elif slug == "1_Executive_Overview":
        fixtures = _int(ns.get("fixtures"))
        completed = _int(ns.get("completed"))
        goals = _int(ns.get("goals"))
        gpm = _num(ns.get("gpm"))
        leader = ns.get("leader")
        team_table = ns.get("team_table")
        title_pick = ns.get("title_pick")
        top4_pick = ns.get("top4_pick")
        if active_tab == "Competitive balance":
            leader_name = _get(leader, "team_name") or _get(_first_row(team_table), "team_name")
            leader_points = _int(_get(leader, "points"))
            if leader_points is None:
                leader_points = _int(_get(_first_row(team_table), "points"))
            rows.append(_item("Observed table leader", leader_name, f"{leader_points} points" if leader_points is not None else base))
            rows.append(_item("Leader's advantage", f"{_int(ns.get('leader_gap'), 0)} pts", "Gap to second place"))
            if title_pick is not None:
                rows.append(_item("Model title favourite", _get(title_pick, "team_name"), _fmt_pct(_get(title_pick, "p_title"))))
            if top4_pick is not None:
                rows.append(_item("Top-four favourite", _get(top4_pick, "team_name"), _fmt_pct(_get(top4_pick, "p_top4"))))
            rows.append(_item("Points spread", f"{_num(ns.get('points_std'), 0):.1f} std. dev.", "Across the current table"))
        elif active_tab == "Club & player performance":
            if isinstance(team_table, pd.DataFrame) and not team_table.empty:
                attack = team_table.sort_values("goals_for_per_match", ascending=False).iloc[0]
                defence = team_table.sort_values("goals_against_per_match", ascending=True).iloc[0]
                rows.append(_item("Best attack", attack.team_name, f"{_num(attack.goals_for_per_match):.2f} goals / match"))
                rows.append(_item("Best defence", defence.team_name, f"{_num(defence.goals_against_per_match):.2f} conceded / match"))
            scorers = ns.get("scorers")
            top_scorer = _first_row(scorers)
            if top_scorer is not None:
                rows.append(_item("Top recorded scorer", _get(top_scorer, "player_name"), f"{_int(_get(top_scorer, 'goals'), 0)} goals"))
            rows.append(_item("Clubs benchmarked", _frame_count(team_table), base))
        elif active_tab == "Matchday operations":
            status = ns.get("matchday_status")
            if isinstance(status, pd.DataFrame) and not status.empty:
                completed_total = _int(pd.to_numeric(status.get("completed"), errors="coerce").fillna(0).sum(), 0)
                unfinished_total = _int(pd.to_numeric(status.get("unfinished"), errors="coerce").fillna(0).sum(), 0)
                rows.append(_item("Completed fixtures", f"{completed_total:,}", "By matchday"))
                rows.append(_item("Unfinished fixtures", f"{unfinished_total:,}", "Scheduled or awaiting final result"))
                rows.append(_item("Matchdays in schedule", len(status), f"Through MD {_int(status.matchday.max(), 0)}"))
            if fixtures is not None and completed is not None:
                rows.append(_item("Schedule completion", f"{100 * completed / max(1, fixtures):.1f}%", f"{completed:,} / {fixtures:,} scored fixtures"))
        elif active_tab == "Historical context & governance":
            rows.append(_item("Archive scoring baseline", f"{_num(ns.get('archive_goals'), 0):.2f} goals / match", "Match-weighted historical average"))
            rows.append(_item("Current scoring delta", f"{_num(ns.get('scoring_delta'), 0):+.2f}", "Goals / match vs archive"))
            dq = ns.get("dq")
            if dq is not None:
                rows.append(_item("Failed ERROR checks", _int(_get(dq, "failed_errors"), 0), "Recorded data-quality results"))
            event_quality = ns.get("event_quality")
            if event_quality is not None:
                events = _int(_get(event_quality, "goal_events"), 0)
                missing = _int(_get(event_quality, "missing_minutes"), 0)
                rows.append(_item("Goal-minute coverage", f"{100 * (events - missing) / max(1, events):.1f}%", f"{events - missing:,} / {events:,} events"))
        else:  # Competition pulse
            if completed is not None and fixtures is not None:
                pct = 100 * completed / fixtures if fixtures else 0
                rows.append(_item("Scored fixtures", f"{completed:,} / {fixtures:,}", f"{pct:.1f}% of schedule"))
            rows.append(_item("Goals recorded", f"{goals:,}" if goals is not None else None, f"{gpm:.2f} per scored match" if gpm is not None else None))
            stats = ns.get("season_stats")
            if stats is not None:
                rows.append(_item("Home / draw / away", f"{_int(_get(stats, 'home_wins'), 0)} / {_int(_get(stats, 'draws'), 0)} / {_int(_get(stats, 'away_wins'), 0)}", "Completed scoreline outcomes"))
                rows.append(_item("Both teams scored", _fmt_pct(_get(stats, 'btts_matches') / max(1, completed) if completed else None), "Share of scored matches"))
            if active_tab is None:
                leader_row = ns.get("leader")
                if leader_row is None:
                    leader_row = _first_row(team_table)
                rows.append(_item("Table leader", _get(leader_row, "team_name"), f"{_int(_get(leader_row, 'points'))} points" if _get(leader_row, "points") is not None else None))
                pick = ns.get("title_pick")
                rows.append(_item("Model title favourite", _get(pick, "team_name"), _fmt_pct(_get(pick, "p_title"))))

    elif slug == "2_Time_Machine_Table":
        table = ns.get("table")
        leader = ns.get("leader")
        if leader is None:
            leader = _first_row(table)
        leader_name = _get(leader, "team_name")
        leader_points = _int(_get(leader, "points"))
        rows.append(_item("Table leader", leader_name, f"{leader_points} points" if leader_points is not None else None))
        matches = _int(ns.get("completed_matches"))
        if matches is None and isinstance(table, pd.DataFrame) and "played" in table:
            matches = int(pd.to_numeric(table["played"], errors="coerce").fillna(0).sum() // 2)
        rows.append(_item("Matches played", f"{matches:,}" if matches is not None else None, f"After matchday {ns.get('snapshot')}" if ns.get("snapshot") is not None else None))
        rows.append(_item("Clubs ranked", len(table) if isinstance(table, pd.DataFrame) and not table.empty else None, base))
        rows.append(_item("Table view", ns.get("table_view"), "Selected standings filter"))

    elif slug == "3_Team_Profile":
        selected = ns.get("selected")
        name = _get(selected, "team_name") or ns.get("team_name")
        season_row = ns.get("season_row")
        position, points = _int(_get(season_row, "position")), _int(_get(season_row, "points"))
        detail = " · ".join(x for x in [f"Position #{position}" if position else None, f"{points} pts" if points is not None else None] if x)
        rows.append(_item("Selected club", name, detail or base))
        rows.append(_item("Recent record", ns.get("recent_record"), f"{_int(ns.get('recent_points'), 0)} points in last 10"))
        ppg = _num(ns.get("last5_ppm"))
        rows.append(_item("Last-five points / match", f"{ppg:.2f}" if ppg is not None else None, "Recent form"))

    elif slug == "10_Club_Directory":
        selected = ns.get("selected")
        name = _get(selected, "team_name") or ns.get("selected_team_name")
        rows.append(_item("Selected club", name, base))
        recent = ns.get("recent")
        rows.append(_item("Recent matches", len(recent) if isinstance(recent, pd.DataFrame) else None, "Club result history"))
        elo_value = _num(ns.get("elo_value"))
        rows.append(_item("Latest Elo rating", f"{elo_value:.0f}" if elo_value is not None else None, "Team-strength index"))

    elif slug == "9_Historical_Match_Explorer":
        filtered = ns.get("filtered")
        rows.append(_item("Filtered matches", f"{len(filtered):,}" if isinstance(filtered, pd.DataFrame) else None, base))
        rows.append(_item("Completed matches", f"{_int(ns.get('completed_count'), 0):,}" if ns.get("completed_count") is not None else None))
        rows.append(_item("Upcoming matches", f"{_int(ns.get('upcoming_count'), 0):,}" if ns.get("upcoming_count") is not None else None))
        rows.append(_item("Matchday filter", ns.get("matchday"), "Selected archive filter"))

    elif slug == "13_Matchday_Fixtures":
        total_round = ns.get("total_round")
        rows.append(_item("Selected matchday", f"MD {ns.get('selected_day')}" if ns.get("selected_day") is not None else None, f"{len(total_round)} scheduled fixtures" if isinstance(total_round, pd.DataFrame) else None))
        completed = ns.get("round_completed")
        rows.append(_item("Completed", len(completed) if isinstance(completed, pd.DataFrame) else None, f"{_int(ns.get('upcoming_count'), 0)} upcoming"))
        rows.append(_item("Goals scored", _int(ns.get("round_goals")), "Selected matchday"))

    elif slug == "4_Match_Predictor":
        home, away = ns.get("home_name"), ns.get("away_name")
        if active_tab == "Recent form & H2H":
            form, h2h = ns.get("form"), ns.get("h2h")
            rows.append(_item("Selected matchup", f"{home} vs {away}" if home and away else None, base))
            if isinstance(form, pd.DataFrame) and not form.empty:
                result_counts = form.result.value_counts().to_dict() if "result" in form else {}
                rows.append(_item("Recent match records", len(form), f"{result_counts.get('W', 0)} wins · {result_counts.get('D', 0)} draws · {result_counts.get('L', 0)} losses across both clubs"))
            if isinstance(h2h, pd.DataFrame):
                rows.append(_item("Head-to-head matches", len(h2h), "Latest completed meetings in the archive"))
        elif active_tab == "Goals & scorelines":
            markets = ns.get("markets") or {}
            lambdas = (_num(ns.get("lambda_home")), _num(ns.get("lambda_away")))
            if all(value is not None for value in lambdas):
                rows.append(_item("Expected total goals", f"{sum(lambdas):.2f}", f"{home} {lambdas[0]:.2f} · {away} {lambdas[1]:.2f}"))
            if "Both teams score" in markets:
                rows.append(_item("Both teams score", _fmt_pct(markets["Both teams score"]), "Poisson estimate"))
            heat = ns.get("heat")
            if isinstance(heat, pd.DataFrame) and not heat.empty:
                flat = heat.stack().sort_values(ascending=False)
                score = flat.index[0]
                rows.append(_item("Most likely scoreline", f"{score[0]}–{score[1]}", _fmt_pct(flat.iloc[0])))
        elif active_tab == "What-if scenario":
            rows.append(_item("Scenario home advantage", f"{_int(ns.get('scenario_bonus'), 0)} Elo pts" if ns.get("scenario_bonus") is not None else None, "On-screen scenario only"))
            for label, key in (("Home", "s_home"), ("Draw", "s_draw"), ("Away", "s_away")):
                rows.append(_item(f"Scenario {label}", _fmt_pct(ns.get(key)), "Adjusted 1X2 probability"))
            rows.append(_item("Selected matchup", f"{home} vs {away}" if home and away else None, base))
        else:
            if home and away:
                rows.append(_item("Selected matchup", f"{home} vs {away}", base))
            probabilities = [_fmt_pct(ns.get(key)) for key in ("p_home", "p_draw", "p_away")]
            if all(probabilities):
                rows.append(_item("1X2 probabilities", " / ".join(probabilities), "Home win / Draw / Away win · Elo model"))
            exp_home, exp_away = _num(ns.get("lambda_home")), _num(ns.get("lambda_away"))
            if exp_home is not None and exp_away is not None:
                rows.append(_item("Expected goals", f"{exp_home:.2f} – {exp_away:.2f}", "Poisson goal model"))

    elif slug == "5_Title_Race":
        simulation = ns.get("simulation")
        if isinstance(simulation, pd.DataFrame) and not simulation.empty:
            if active_tab == "Finish top four":
                top = simulation.sort_values(["p_top4", "expected_points"], ascending=[False, False]).iloc[0]
                rows.append(_item("Top-four favourite", _get(top, "team_name"), _fmt_pct(_get(top, "p_top4"))))
                rows.append(_item("Expected points", f"{_num(_get(top, 'expected_points'), 0):.1f}", "Top-four probability leader"))
            elif active_tab == "Finish bottom three":
                risk = simulation.sort_values(["p_relegation", "expected_points"], ascending=[False, True]).iloc[0]
                rows.append(_item("Highest bottom-three risk", _get(risk, "team_name"), _fmt_pct(_get(risk, "p_relegation"))))
                rows.append(_item("Expected points", f"{_num(_get(risk, 'expected_points'), 0):.1f}", "Highest relegation probability"))
            else:
                champion = simulation.sort_values(["p_title", "expected_points"], ascending=[False, False]).iloc[0]
                rows.append(_item("Title favourite", _get(champion, "team_name"), _fmt_pct(_get(champion, "p_title"))))
                rows.append(_item("Expected points", f"{_num(_get(champion, 'expected_points'), 0):.1f}", "Title probability leader"))
            sims = _int(pd.to_numeric(simulation.get("n_sims"), errors="coerce").max()) if "n_sims" in simulation else None
            rows.append(_item("Simulation runs", f"{sims:,}" if sims is not None else None, f"Matchday {ns.get('day')} snapshot"))
        else:
            for label, key, field in (("Title favourite", "title_pick", "p_title"), ("Top-four favourite", "top4_pick", "p_top4"), ("Highest bottom-three risk", "bottom_pick", "p_relegation")):
                pick = ns.get(key)
                rows.append(_item(label, _get(pick, "team_name"), _fmt_pct(_get(pick, field))))

    elif slug == "6_Home_Advantage_Lab":
        if active_tab == "Club home/away split":
            team_row = ns.get("team_row")
            team_name = _get(team_row, "team_name") or ns.get("team_name")
            rows.append(_item("Selected club", team_name, base))
            home_ppg, away_ppg = _num(ns.get("home_ppg")), _num(ns.get("away_ppg"))
            rows.append(_item("Home / away PPG", f"{home_ppg:.2f} / {away_ppg:.2f}" if home_ppg is not None and away_ppg is not None else None, f"Home edge {_num(ns.get('ppg_gap'), 0):+.2f}"))
            rows.append(_item("Home win rate", _fmt_pct(ns.get("home_win")), f"Away {_fmt_pct(ns.get('away_win'))}"))
        elif active_tab == "Season detail":
            selected = ns.get("selected")
            rows.append(_item("Season profile", _season_label(_get(selected, "season_start_year") or _get(selected, "season")), base))
            rows.append(_item("Matches analysed", _int(_get(selected, "matches")), "Completed scorelines"))
            rows.append(_item("Home-win rate", _fmt_pct(_get(selected, "home_win_pct")), f"{_int(_get(selected, 'home_wins'), 0)} home wins"))
        else:
            rows.append(_item("Archive home-win rate", _fmt_pct(ns.get("overall_home")), base))
            rows.append(_item("Archive matches", f"{_int(ns.get('archive_matches'), 0):,}" if ns.get("archive_matches") is not None else None, "Historical completed fixtures"))
            selected = ns.get("selected")
            rows.append(_item("Selected season", _season_label(_get(selected, "season_start_year") or _get(selected, "season")), f"{_int(_get(selected, 'matches'), 0):,} matches" if selected is not None else None))

    elif slug == "11_Player_Statistics":
        selected_name = ns.get("selected_name")
        stats = ns.get("stats")
        goals = ns.get("goals")
        rows.append(_item("Selected player", selected_name, ns.get("team_title") or base))
        recorded_goals = _int(_get(stats, "recorded_goals"), 0)
        rows.append(_item("Recorded goals", recorded_goals, f"{_int(_get(stats, 'penalties'), 0)} penalties"))
        if active_tab == "Goal timing" and isinstance(goals, pd.DataFrame):
            minutes = pd.to_numeric(goals.get("minute"), errors="coerce").dropna() if "minute" in goals else pd.Series(dtype=float)
            rows.append(_item("Known goal minutes", f"{len(minutes):,} / {len(goals):,}", "Recorded event-minute coverage"))
            rows.append(_item("Missing goal minutes", f"{len(goals) - len(minutes):,}", "Not imputed"))
        elif active_tab == "Match log":
            render = ns.get("render")
            if isinstance(render, pd.DataFrame):
                rows.append(_item("Match-log rows", len(render), "Player goal-event match log"))
            rows.append(_item("Scoring matches", _int(_get(stats, "matches_with_goal")), "Matches with recorded goal events"))
        else:
            if isinstance(goals, pd.DataFrame):
                matchdays = goals.matchday.nunique() if "matchday" in goals else None
                rows.append(_item("Matchdays with goals", matchdays, "Goal event distribution"))
            rows.append(_item("Scoring matches", _int(_get(stats, "matches_with_goal")), "Matches with recorded goal events"))
            rows.append(_item("Season top scorer", _get(_first_row(ns.get("season_scorers")), "player_name"), f"{_int(_get(_first_row(ns.get('season_scorers')), 'goals'), 0)} recorded goals"))

    elif slug == "7_Model_Report_Card":
        test_brier = _num(ns.get("test_brier"))
        base_brier = _num(ns.get("base_brier"))
        delta = _num(ns.get("delta"))
        if test_brier is not None:
            detail = f"Baseline {base_brier:.4f}" if base_brier is not None else "Lower is better"
            if delta is not None:
                detail += f" · {delta:+.1f}%"
            rows.append(_item("Test Brier score", f"{test_brier:.4f}", detail))
        accuracy = _num(ns.get("test_acc"))
        rows.append(_item("Test accuracy", _fmt_pct(accuracy), f"{_int(ns.get('sample_size'), 0):,} chronological holdout matches"))

    elif slug == "8_Data_Health":
        run_summary, dq_summary = ns.get("run_summary"), ns.get("dq_summary")
        runs, failed = _int(_get(run_summary, "runs")), _int(_get(run_summary, "failed"))
        successful = _int(_get(run_summary, "successful"))
        rows.append(_item("ETL runs", f"{runs:,}" if runs is not None else None, f"{successful or 0:,} successful · {failed or 0:,} failed"))
        errors, warnings = _int(_get(dq_summary, "failed_errors")), _int(_get(dq_summary, "failed_warnings"))
        checks = _int(_get(dq_summary, "checks"))
        rows.append(_item("Quality checks", checks, f"{_int(_get(dq_summary, 'passed_checks'), 0):,} passed" if checks is not None else None))
        rows.append(_item("Failed ERROR checks", errors, "Investigate before publishing"))
        rows.append(_item("Failed WARN checks", warnings, "Source-data limitations"))

    elif slug == "12_SQL_Lab":
        result = ns.get("result")
        frame = ns.get("frame")
        data = result if isinstance(result, pd.DataFrame) else frame
        rows.append(_item("Query rows", f"{len(data):,}" if isinstance(data, pd.DataFrame) else None, f"{len(data.columns)} columns returned" if isinstance(data, pd.DataFrame) else None))
        rows.append(_item("SQL workspace", "Read-only", "SELECT / WITH queries only"))

    # Include the current tab as a useful anchor when the page has no tab-specific
    # calculated value. This is data from the current selected control, not copy.
    compact = []
    seen_labels = set()
    for row in rows:
        if row and row["label"] not in seen_labels:
            compact.append(row)
            seen_labels.add(row["label"])
    return compact[:5]


_SESSION_STATE_FALLBACK: dict[str, Any] = {}


def _session_state():
    """Return Streamlit state at runtime, with a tiny fallback for unit tests."""
    try:
        import streamlit as st
    except ModuleNotFoundError:
        return _SESSION_STATE_FALLBACK
    return st.session_state


def publish_sidebar_metrics(rows: Sequence[Mapping[str, Any]]) -> None:
    """Allow a deeply nested visual component (for example Match Centre) to
    publish values it already computed in its local scope."""
    state = _session_state()
    if not state.get("_bmi_sidebar_capture_enabled", True):
        return
    clean = []
    for row in rows:
        item = _item(str(row.get("label", "")), row.get("value"), row.get("detail"))
        if item:
            clean.append(item)
    if clean:
        state["_bmi_sidebar_live_override"] = clean[:5]


def capture_sidebar_page(
    active_section: str | None,
    script_path: str | Path,
    namespace: Mapping[str, Any],
    store: Any,
) -> None:
    """Store the active page and selected inner-tab summary for this rerun."""
    state = _session_state()
    if not active_section or not state.get("_bmi_sidebar_capture_enabled", True):
        return
    slug = Path(script_path).stem
    # Section wrapper modules have no page metrics. Do not overwrite the child
    # page summary that was captured from inside render_section().
    known_slugs = {
        "0_Home", "1_Executive_Overview", "2_Time_Machine_Table", "3_Team_Profile",
        "4_Match_Predictor", "5_Title_Race", "6_Home_Advantage_Lab", "7_Model_Report_Card",
        "8_Data_Health", "9_Historical_Match_Explorer", "10_Club_Directory",
        "11_Player_Statistics", "12_SQL_Lab", "13_Matchday_Fixtures",
    }
    if slug not in known_slugs:
        return
    active_tab = state.get("_bmi_sidebar_inner_tab")
    if not active_tab:
        active_tab = state.get("_bmi_sidebar_primary_tab")
    override = state.pop("_bmi_sidebar_live_override", None)
    metrics = list(override or _metrics_for_page(slug, namespace, active_tab))
    record = {
        "slug": slug,
        "title": slug.replace("_", " "),
        "context": _base(namespace),
        "primary_tab": state.get("_bmi_sidebar_primary_tab"),
        "inner_tab": state.get("_bmi_sidebar_inner_tab"),
        "active_tab": active_tab,
        "metrics": metrics[:5],
    }
    # In the real app, app.py sets this marker before executing the current
    # workspace. Keep only that active page's data. The section-keyed fallback
    # preserves the older helper contract used by isolated unit tests/tools.
    runtime_managed = state.get("_bmi_sidebar_active_section") == active_section
    if runtime_managed:
        store["_active"] = record
    else:
        previous = store.get(active_section, {}) if isinstance(store, Mapping) else {}
        prior_metrics = list(previous.get("metrics", [])) if isinstance(previous, Mapping) else []
        merged = []
        seen = set()
        for item in record["metrics"] + prior_metrics:
            if item.get("label") not in seen:
                merged.append(item)
                seen.add(item.get("label"))
        record["metrics"] = merged
        store[active_section] = record
    state["_bmi_sidebar_active_page_slug"] = slug


def sidebar_metrics_for_workspace(active_section: str, store: Mapping[str, Any]) -> list[dict[str, str]]:
    """Return active page metrics, with a section-keyed compatibility fallback."""
    active = store.get("_active") if isinstance(store, Mapping) else None
    runtime_record = isinstance(active, Mapping)
    if not runtime_record and isinstance(store, Mapping):
        active = store.get(active_section)
    if isinstance(active, Mapping):
        metrics = list(active.get("metrics", []))
        return metrics[:5] if runtime_record else metrics
    return []
