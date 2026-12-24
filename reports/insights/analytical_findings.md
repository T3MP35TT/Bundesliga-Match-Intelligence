# Bundesliga Match Intelligence — Analytical Findings

Generated (UTC): 2026-12-24T17:05:14.397981+00:00

## Dataset coverage

- Match records: 10,098
- Finished matches: 9,910
- Finished matches with full-time scores: 9,910
- League-season combinations: 33
- Distinct clubs: 55
- Season range: 2010 to 2026

## Highest-scoring league-seasons

league_shortcut season_label  matches  goals_per_match
            bl1      2026/27      118            3.483
            bl1      2025/26      306            3.235
            bl1      2023/24      306            3.219
            bl1      2019/20      306            3.209
            bl1      2018/19      306            3.180

## Goal-event data quality

- Goal-event rows: 28,404
- Missing goal minutes: 3,361
- Missing scorer IDs: 3,410
- Missing scorer names: 3,407

## Interpretation notes

- Full-time scores in `fact_match` are used for match outcomes and reconstructed standings.
- Goal-event information is assessed separately because some minutes and scorer details are missing.
- Missing values are not invented or automatically filled.
- Elo and simulation outputs are stored model results, not observed match outcomes.

## Supporting files

- Analytical tables: `reports/tables/`
- Interactive charts: `reports/charts/`
- Data-quality extracts: `reports/data_quality/`
