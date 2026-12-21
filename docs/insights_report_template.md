# Bundesliga Match Intelligence – Findings Report

> Populate this report only after the full source data, SQL analyses and independent test have been run. Do not replace missing data or unverified discrepancies with estimates.

## 1. Executive summary

Pending validated historical load.

## 2. Coverage and completeness

- League-seasons collected:
- Total fixtures:
- Complete 306-match seasons:
- Seasons with incomplete/missing data:
- Goal-event coverage:

## 3. Official-table reconciliation

List each points difference, its match-count/W-D-L diagnostic and the verified cause from the official source or match history. Leave unresolved cases explicitly marked as unresolved.

## 4. Home advantage

Insert season-level home/draw/away win rates and the 2020/21 attendance comparison. Separate zero attendance from missing attendance.

## 5. Goals, comebacks and late drama

Summarize goals per match, 15-minute buckets, halftime reversals, two-goal comebacks, late result-changing goals and top scorers.

## 6. Team performance

Summarize unbeaten streaks, rolling form, promoted-team points and Elo history.

## 7. Elo model and independent test

- Selected K-factor:
- Selected home advantage:
- Training window: 2010–2018
- Test window: 2019–2025
- Test sample size:
- Elo multi-class Brier:
- Baseline multi-class Brier:
- Calibration observations:
- Favourite win share:

Explain where the model is well calibrated and where it is not.

## 8. Season simulations

Describe simulation snapshots, number of runs, seed, expected points and title/top-four/relegation distributions.

## 9. Pipeline, data quality and performance

Insert ETL run log, DQ rule pass/fail, SQL plans and before/after performance measurements.

## 10. Limitations

Discuss community-maintained source quality, missing attendance/goal events, tie-breaking assumptions in simulations, simple Elo-to-Poisson goal allocation and lack of guarantees for predictions.
