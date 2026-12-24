# Warehouse data-quality and coverage summary

Generated (UTC): 2026-12-24T16:29:41.447537+00:00

## Warehouse coverage

- Fixture rows: 10,098
- Finished matches: 9,910
- Finished matches with full-time scores: 9,910
- League-season combinations: 33
- Distinct clubs: 55
- Season start years: 2010–2026
- Zero attendance values: 26
- Missing attendance values: 7,490

## Goal-event field completeness

- Recorded goal-event rows: 28,404
- Missing minute: 3,361
- Missing scorer ID: 3,410
- Missing scorer name: 3,407
- Missing running score: 1
- Reconstructed running-score rows: 10

## Interpretation notes

- Missing attendance and a numeric zero attendance value are kept separate.
- Goal-event completeness is evaluated separately from match-result completeness.
- Full-time scores in `fact_match` remain the source for match outcomes, standings and Elo results.
- Unusable official-table snapshots are identified by `official_data_status`; they are not interpreted as points deductions.
- The extracts describe the current database state at notebook execution time.

## Goal-event reconciliation by league-season

| League | Season | Scored matches | Reconciled | Mismatches | Reconciliation % |
|---|---:|---:|---:|---:|---:|
| bl1 | 2010/11 | 306 | 279 | 27 | 91.18 |
| bl1 | 2011/12 | 306 | 306 | 0 | 100.0 |
| bl1 | 2012/13 | 306 | 306 | 0 | 100.0 |
| bl1 | 2013/14 | 306 | 300 | 6 | 98.04 |
| bl1 | 2014/15 | 306 | 304 | 2 | 99.35 |
| bl1 | 2015/16 | 306 | 304 | 2 | 99.35 |
| bl1 | 2016/17 | 306 | 295 | 11 | 96.41 |
| bl1 | 2017/18 | 306 | 299 | 7 | 97.71 |
| bl1 | 2018/19 | 306 | 300 | 6 | 98.04 |
| bl1 | 2019/20 | 306 | 294 | 12 | 96.08 |
| bl1 | 2020/21 | 306 | 302 | 4 | 98.69 |
| bl1 | 2021/22 | 306 | 303 | 3 | 99.02 |
| bl1 | 2022/23 | 306 | 299 | 7 | 97.71 |
| bl1 | 2023/24 | 306 | 303 | 3 | 99.02 |
| bl1 | 2024/25 | 306 | 302 | 4 | 98.69 |
| bl1 | 2025/26 | 306 | 302 | 4 | 98.69 |
| bl1 | 2026/27 | 118 | 118 | 0 | 100.0 |
| bl2 | 2010/11 | 306 | 199 | 107 | 65.03 |
| bl2 | 2011/12 | 306 | 198 | 108 | 64.71 |
| bl2 | 2012/13 | 306 | 304 | 2 | 99.35 |
| bl2 | 2013/14 | 306 | 302 | 4 | 98.69 |
| bl2 | 2014/15 | 306 | 304 | 2 | 99.35 |
| bl2 | 2015/16 | 306 | 305 | 1 | 99.67 |
| bl2 | 2016/17 | 306 | 303 | 3 | 99.02 |
| bl2 | 2017/18 | 306 | 301 | 5 | 98.37 |
| bl2 | 2018/19 | 306 | 296 | 10 | 96.73 |
| bl2 | 2019/20 | 306 | 301 | 5 | 98.37 |
| bl2 | 2020/21 | 306 | 303 | 3 | 99.02 |
| bl2 | 2021/22 | 306 | 303 | 3 | 99.02 |
| bl2 | 2022/23 | 306 | 304 | 2 | 99.35 |
| bl2 | 2023/24 | 306 | 304 | 2 | 99.35 |
| bl2 | 2024/25 | 306 | 304 | 2 | 99.35 |
| bl2 | 2025/26 | 306 | 304 | 2 | 99.35 |