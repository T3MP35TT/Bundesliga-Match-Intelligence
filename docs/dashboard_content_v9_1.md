# Dashboard V9 — Analyst Readouts and Interpretive Context

V9 is a presentation-layer enrichment of the five-section dashboard. It does not change the warehouse schema, raw data, ETL, Elo training, prediction method, simulation outputs or SQL exercise definitions.

## What is new

- Shared analyst-readout panels with evidence bullets and explicit caveats.
- Compact definition cards explaining common football and modelling measures.
- Season-versus-archive comparisons on the executive overview.
- Table cut-line, attack, defence and points-per-match context on the historical standings view.
- Recent-form and venue-split interpretation on club profiles.
- Last-five form and head-to-head context alongside the match forecast; these are explicitly contextual and do not modify the forecast.
- Expected-goals interpretation next to the scoreline model.
- Probability-mass checks, completed-season disclosure and club probability movement on Season Outlook.
- Match-weighted pre-2020, 2020/21 and post-2020 home-win comparisons, with non-causal interpretation.
- Brier, accuracy and calibration explanations in Model Performance.
- Data-quality triage explanations and source-coverage limitations in Data Health.
- Match score summary and two-sided event timeline for fixtures with known minutes and running scores.
- Points/Elo interpretation, scorer concentration and exercise-specific SQL guidance.

## Data integrity and interpretation

All new readouts are calculated from existing database results at render time. Missing source fields remain unknown. The UI does not infer full squads, appearances, assists or player positions from goal events. It does not treat correlation as causation or forecasts as guarantees.

## Installation scope

The V9 installer backs up and updates only `app_pages/common.py`, `analysis_pages/*.py`, its own tests and this documentation. It runs compilation, the complete project pytest suite and the live dashboard page validator before rebuilding only the dashboard service with `docker compose up -d --no-deps dashboard`.

The installer does not change PostgreSQL, Docker volumes, historical facts, raw JSON, reference data, `.env`, `.venv`, schema, ETL or model files.

## V9.1 corrective notes

- The Time Machine leader record is selected after the derived points-per-game field has been added. This prevents a pandas Series attribute error in the insight panel.
- The Season Outlook page explicitly imports both shared rendering helpers (`analysis_panel` and `definition_strip`) used in its analytical readouts.
- Regression tests cover both defects. The installer requires those tests to pass and the live five-section validator to pass before it rebuilds the dashboard container.
