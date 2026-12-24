# Analytics, Elo model and season simulations

## 1. Analytical approach

The project separates observed match outcomes from metrics derived from those outcomes and from modelled estimates. Reconstructed tables and form measures are deterministic calculations over recorded match facts. Elo probabilities and Monte Carlo season scenarios are estimates and must be interpreted with their assumptions and evaluation results.

## 2. Elo design

- Initial team rating: 1500 Elo points.
- Matches are processed in kickoff order.
- A pre-match prediction is recorded using ratings available before the match result is applied.
- A goal-difference multiplier adjusts the Elo update.
- Home advantage is represented as an Elo-point bonus and fitted using training seasons only.
- The recorded selected configuration used `K = 16` and home advantage of 60 Elo points.

### Chronological evaluation

| Split | Seasons (start years) | Matches |
|---|---:|---:|
| Training | 2010–2018 | 5,508 |
| Held-out test | 2019–2025 | 4,284 |

Test-season outcomes are not used to tune training parameters. The test design and automated guardrails check that each prediction uses pre-match information.

### Recorded model results

| Metric | Training | Chronological test |
|---|---:|---:|
| Elo multi-class Brier score | 0.6205 | 0.6153 |
| Historical-rate baseline Brier | 0.6468 | 0.6509 |
| Accuracy | 47.59% | 48.18% |
| Multiclass log loss | 1.0337 | 1.0271 |
| Actual draw rate | 26.38% | 25.44% |
| Mean predicted draw probability | 26.38% | 25.18% |

Lower Brier and log-loss values are better. On the chronological test sample, the Elo Brier score was lower than the historical-rate baseline. The model has a modal-class limitation: no test match had draw as its single most-likely class (`predicted_draw_rate` 0.0%). This does not mean draw probability was zero; the mean predicted draw probability was 25.18%, compared with an observed draw rate of 25.44%. Report both when discussing performance.

These are recorded historical results, not a guarantee of future accuracy.

## 3. Monte Carlo season simulation

The simulation layer uses Elo-informed team strength to estimate Poisson goal means and vectorised NumPy sampling to simulate remaining fixtures. The recorded configuration uses:

- 10,000 simulations per stored matchday snapshot;
- a fixed seed (`42`) for reproducible runs over identical inputs and package versions;
- latest loaded season per league for the standard saved snapshot set;
- expected final points and title, top-four and bottom-three probabilities.

The recorded acceptance run stored 70 league/matchday snapshots and 1,260 team-snapshot rows. The bottom-three probability is the dashboard's modelled bottom-three finish measure; it should not be described as the exact relegation rule for every historical season.

Player availability and player-level performance are not direct inputs to the model. Simulation probabilities are conditional on the model and current database state.

## 4. Analytical SQL and dashboard measures

The analytical SQL covers standings, outcome rates, attendance, goal timing, comebacks, scorer statistics, matchday scoring, official-table comparisons, goal-event completeness, unbeaten streaks, rolling form, promotion analysis, Elo extremes and favourite outcomes. See [Data model and SQL](data_model_and_sql.md) for the complete exercise catalogue and source file locations.

## 5. Query performance benchmark

Query 18 benchmarks the rolling five-match-points query over `fact_team_match` using `EXPLAIN (ANALYZE, BUFFERS)`. The recorded 23 December 2026 run reported:

| Measurement | Before indexes | After indexes |
|---|---:|---:|
| Execution time | 31.879 ms | 31.346 ms |

That run was approximately 1.67% faster after the dedicated form indexes. This is a measurement from one database/hardware/cache state, not a general performance guarantee. PostgreSQL may choose a sequential scan where it estimates that to be cheaper.

The benchmark script `scripts/performance_benchmark.py` captures both plans, applies the dedicated indexes for the comparison and restores the intended index state. Keep the generated `reports/performance_benchmark.md` and JSON output with the runtime evidence.
