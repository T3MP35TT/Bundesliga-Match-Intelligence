# Elo model and season simulations

## Elo update design

Teams begin at 1500 Elo points. Matches are processed in kickoff order. A match prediction uses each team's pre-match rating; the current result is applied only after the prediction is recorded. A goal-difference multiplier adjusts the Elo update. Home advantage is represented as a rating-point bonus and is fitted using training seasons only.

The recorded run used `K = 16` and a fitted home-advantage bonus of `60` Elo points. The model converts the adjusted rating difference to home-win, draw and away-win probabilities. A historical home/draw/away rate baseline is evaluated on the same fixtures.

## Leakage-safe evaluation

- Training period: 2010–2018.
- Chronological test period: 2019–2025.
- Training matches: 5,508.
- Test matches: 4,284.

No test-season outcomes are used to tune the training parameters. The regression suite includes a test for pre-match rating chronology.

## Recorded performance

| Metric | Training | Chronological test |
|---|---:|---:|
| Matches | 5,508 | 4,284 |
| Elo Brier score | 0.6205 | 0.6153 |
| Historical-rate baseline Brier | 0.6468 | 0.6509 |
| Accuracy | 47.59% | 48.18% |
| Multiclass log loss | 1.0337 | 1.0271 |
| Actual draw rate | 26.38% | 25.44% |
| Mean predicted draw probability | 26.38% | 25.18% |

On the chronological test set, the Elo Brier score is approximately 5.46% lower than the historical-rate baseline. Lower Brier score is better.

**Known limitation:** `predicted_draw_rate` is 0.0%: no test match has draw as its single most-likely class. The mean predicted draw probability (25.18%) is close to the observed draw rate (25.44%), but that does not remove the modal-class limitation. Report both facts. The result is an observed historical backtest, not a guarantee of future accuracy.

## Monte Carlo season simulation

The simulation layer converts Elo-informed team strength into Poisson goal means and uses vectorised NumPy sampling rather than a Python loop for each simulation. Each saved matchday snapshot runs 10,000 seeded simulations. The result is stored in `sim_results` as expected final points and title, top-four and bottom-three probabilities.

The recorded final pipeline run completed:

- `bl1_2026`: 35 snapshots, matchdays 0–34, 18 teams per snapshot, 10,000 simulations per snapshot, 630 rows.
- `bl2_2025`: 35 snapshots, matchdays 0–34, 18 teams per snapshot, 10,000 simulations per snapshot, 630 rows.
- Total: 1,260 simulation rows.

The current-season selection is determined independently for each league by the latest season present in PostgreSQL. Older seasons can be simulated through the documented simulation code/CLI when required; the standard final run stores the latest season curves only.

## Interpretation

Simulation probabilities are estimates under the model's assumptions. Player availability and player-level performance are not direct model inputs. `p_relegation` is defined as finishing in the bottom three, as the dashboard labels it; it should not be read as a claim about every season's exact league relegation rule.
