import plotly.express as px
import pandas as pd
import streamlit as st

from app_pages.common import metric_cards, page_header, query_df, render_chart, render_table, require_database, section_heading, insight_callout, analysis_panel, definition_strip

page_header("Model Report Card", "Audit the Elo probability model on chronological holdout seasons and compare it with the historical-rate baseline.", "MODEL VALIDATION")

if require_database():
    metrics = query_df("""SELECT split_name,metric_name,metric_value,sample_size,calculated_at
        FROM model_evaluation ORDER BY calculated_at DESC,split_name,metric_name""")
    if metrics.empty:
        st.info("Model metrics will appear after the Elo training and backtest pipeline completes.")
    else:
        latest = metrics.sort_values("calculated_at").groupby(["split_name", "metric_name"], as_index=False).tail(1)

        def metric(split: str, name: str):
            row = latest.loc[(latest.split_name == split) & (latest.metric_name == name), "metric_value"]
            return float(row.iloc[0]) if not row.empty and pd.notna(row.iloc[0]) else None

        test_brier = metric("test", "brier_score")
        base_brier = metric("test", "baseline_brier_score")
        test_acc = metric("test", "accuracy")
        test_n = latest.loc[latest.split_name == "test", "sample_size"]
        sample_size = int(test_n.max()) if not test_n.empty else 0
        delta = ((base_brier - test_brier) / base_brier * 100) if test_brier is not None and base_brier else None
        metric_cards([
            ("Test Brier score", f"{test_brier:.4f}" if test_brier is not None else "N/A", "Lower is better"),
            ("Historical baseline", f"{base_brier:.4f}" if base_brier is not None else "N/A", "Same test fixtures"),
            ("Test accuracy", f"{test_acc:.1%}" if test_acc is not None else "N/A", "Highest-probability class"),
            ("Test observations", f"{sample_size:,}", "2019–2025 chronological holdout"),
            ("Brier improvement", f"{delta:.1f}%" if delta is not None else "N/A", "Relative to historical baseline"),
        ])
        if delta is not None:
            if delta > 0:
                insight_callout("Backtest result", f"The Elo model improves on the historical-rate baseline by {delta:.1f}% on the chronological test Brier score.")
            else:
                insight_callout("Backtest result", f"The historical-rate baseline has the lower test Brier score by {abs(delta):.1f}%. Treat this as a model limitation, not a win for Elo.")
        if test_brier is not None and base_brier is not None:
            backtest_summary = (
                f"On {sample_size:,} chronological holdout matches, the Elo model's Brier score is {test_brier:.4f} "
                f"versus {base_brier:.4f} for the historical-rate baseline. "
                + (f"That is a {delta:.1f}% relative reduction in probability error." if delta is not None and delta > 0 else f"The baseline is {abs(delta or 0):.1f}% better on this score.")
            )
        else:
            backtest_summary = "The stored evaluation run is incomplete: a test-set Brier score or historical baseline value is missing. Re-run the evaluation pipeline before drawing a model comparison."
        accuracy_bullet = f"Accuracy is {test_acc:.1%}; it counts whether the most-probable class matched the actual outcome." if test_acc is not None else "Test accuracy is not available in the latest stored evaluation."
        analysis_panel(
            "What the backtest says",
            backtest_summary,
            [accuracy_bullet,
             "Brier score evaluates the full probability vector, so a model can have modest accuracy but still improve probability quality.",
             "Calibration checks whether events assigned similar probabilities occur at similar observed frequencies."],
            "The test seasons are held out chronologically (2019–2025). These figures measure this historical sample; they do not guarantee future performance."
        )
        definition_strip([
            ("Brier score", "Mean squared error across the home/draw/away probability vector; lower is better."),
            ("Accuracy", "Share of matches where the class with the highest predicted probability was the actual outcome."),
            ("Calibration", "Agreement between predicted probability and observed frequency across probability buckets."),
        ])

        section_heading("Probability calibration", "Reliability curves compare predicted class probabilities with observed frequencies.")
        calibration = query_df("""SELECT outcome,probability_bin,predicted_probability,observed_frequency,sample_size
            FROM model_calibration
            WHERE calculated_at=(SELECT MAX(calculated_at) FROM model_calibration)
            ORDER BY outcome,probability_bin""")
        if not calibration.empty:
            fig = px.line(calibration, x="predicted_probability", y="observed_frequency", color="outcome",
                          markers=True, color_discrete_map={"H": "#d71920", "D": "#e3a12f", "A": "#2f6f9f"},
                          labels={"predicted_probability": "Mean predicted probability", "observed_frequency": "Observed frequency", "outcome": "Outcome"})
            fig.add_shape(type="line", x0=0, y0=0, x1=1, y1=1, line=dict(dash="dash", color="#8793a3", width=1.5))
            fig.update_xaxes(range=[0, 1], tickformat=".0%")
            fig.update_yaxes(range=[0, 1], tickformat=".0%")
            render_chart(fig, 470)
        else:
            st.info("No calibration buckets are available yet.")

        section_heading("Draw probability diagnostics", "A draw need not be the most likely single outcome for the model to assign it a useful probability.")
        split = st.radio("Evaluation split", ["test", "train"], horizontal=True, index=0, key="model_split")
        actual = metric(split, "actual_draw_rate")
        predicted = metric(split, "mean_predicted_draw_probability")
        modal = metric(split, "predicted_draw_rate")
        gap = metric(split, "draw_probability_gap")
        metric_cards([
            ("Actual draw frequency", f"{actual:.1%}" if actual is not None else "N/A", f"{split.title()} set"),
            ("Mean predicted draw probability", f"{predicted:.1%}" if predicted is not None else "N/A", "Average assigned probability"),
            ("Draw picked as most likely", f"{modal:.1%}" if modal is not None else "N/A", "Modal class share"),
            ("Marginal calibration gap", f"{gap:+.2%}" if gap is not None else "N/A", "Predicted minus actual"),
        ])
        if gap is not None and abs(gap) > .05:
            st.warning("The draw class has a marginal calibration gap above five percentage points. Inspect the reliability curve and class-specific samples.")
        elif gap is not None:
            st.info("Marginal draw probability is close to observed draw frequency. A zero modal-draw rate is not automatically a calibration failure.")

        section_heading("Model metrics by split", "Full metrics are provided for transparent inspection.")
        brier = latest[latest.metric_name.isin(["brier_score", "baseline_brier_score"])].copy()
        if not brier.empty:
            brier["metric_label"] = brier.metric_name.map({"brier_score": "Elo model", "baseline_brier_score": "Historical baseline"})
            fig = px.bar(brier, x="split_name", y="metric_value", color="metric_label", barmode="group",
                         color_discrete_map={"Elo model": "#d71920", "Historical baseline": "#7891aa"},
                         labels={"split_name": "Evaluation split", "metric_value": "Brier score", "metric_label": "Model"})
            render_chart(fig, 320)
        render_table(latest.sort_values(["split_name", "metric_name"]), 430)
