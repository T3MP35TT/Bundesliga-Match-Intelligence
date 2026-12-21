# 10-minute project demonstration plan

| Time | Demonstration | Evidence to show |
|---|---|---|
| 0:00–0:45 | Introduce the business problem and leagues/seasons | Project objective and coverage |
| 0:45–1:45 | Show Docker and PostgreSQL | `docker compose ps`, schema and persistent volume |
| 1:45–2:45 | Explain API extraction and raw cache | A raw match JSON, official-table JSON, request log |
| 2:45–3:45 | Run the ETL pipeline | One-command execution, run log, upsert/idempotency evidence |
| 3:45–4:45 | Demonstrate data quality and ground truth | `dq_results`, 306-match checks, points exceptions |
| 4:45–5:45 | Show SQL analysis | Reconstructed table, home advantage, rolling form, EXPLAIN evidence |
| 5:45–6:45 | Explain Elo and leakage prevention | Training/test split, rating history, pre-match prediction test |
| 6:45–7:45 | Show model report card and predictor | Brier vs baseline, calibration, win/draw/loss, scoreline heatmap |
| 7:45–8:45 | Demonstrate Monte Carlo season race | 10,000 runs, title/top-four/relegation probabilities |
| 8:45–9:30 | Explore dashboard pages | Team profile, home advantage, time machine, data health |
| 9:30–10:00 | Summarise limitations and key insights | Data-source caveats, model limits, next steps |

Use actual measured model metrics, query timings and validated data coverage. Do not use illustrative/demo values as actual findings.
