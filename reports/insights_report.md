# Bundesliga Match Intelligence — Results and Insights

This report is generated from the local PostgreSQL warehouse after the model, simulation, SQL and dashboard validation steps. It contains observed project results; it does not fill missing OpenLigaDB values or invent match events.

## Dataset coverage

| matches | goal_events | league_seasons | clubs | elo_rows | prediction_rows | simulation_rows |
|---|---|---|---|---|---|---|
| 9792 | 27983 | 32 | 55 | 19584 | 9792 | 1260 |

The intended historical scope is BL1 and BL2, seasons 2010–2025. Completeness checks are recorded in `reports/pipeline_latest.json` and the `dq_results` table.

## Champions and reconstructed final tables

| league_shortcut | season_start_year | team_name | points | goal_difference |
|---|---|---|---|---|
| bl1 | 2010 | Borussia Dortmund | 75 | 45 |
| bl1 | 2011 | Borussia Dortmund | 81 | 55 |
| bl1 | 2012 | FC Bayern München | 91 | 80 |
| bl1 | 2013 | FC Bayern München | 90 | 71 |
| bl1 | 2014 | FC Bayern München | 79 | 62 |
| bl1 | 2015 | FC Bayern München | 88 | 63 |
| bl1 | 2016 | FC Bayern München | 82 | 67 |
| bl1 | 2017 | FC Bayern München | 84 | 64 |
| bl1 | 2018 | FC Bayern München | 78 | 56 |
| bl1 | 2019 | FC Bayern München | 82 | 68 |
| bl1 | 2020 | FC Bayern München | 78 | 55 |
| bl1 | 2021 | FC Bayern München | 77 | 60 |
| bl1 | 2022 | FC Bayern München | 71 | 54 |
| bl1 | 2023 | Bayer 04 Leverkusen | 90 | 65 |
| bl1 | 2024 | FC Bayern München | 82 | 67 |
| bl1 | 2025 | FC Bayern München | 89 | 86 |
| bl2 | 2010 | Hertha BSC | 74 | 41 |
| bl2 | 2011 | SpVgg Greuther Fürth | 70 | 46 |
| bl2 | 2012 | Hertha BSC | 76 | 37 |
| bl2 | 2013 | 1. FC Köln | 68 | 33 |
| bl2 | 2014 | FC Ingolstadt 04 | 64 | 22 |
| bl2 | 2015 | SC Freiburg | 72 | 36 |
| bl2 | 2016 | VfB Stuttgart | 69 | 26 |
| bl2 | 2017 | Fortuna Düsseldorf | 63 | 13 |
| bl2 | 2018 | 1. FC Köln | 63 | 37 |
| bl2 | 2019 | DSC Arminia Bielefeld | 68 | 35 |
| bl2 | 2020 | VfL Bochum | 67 | 27 |
| bl2 | 2021 | FC Schalke 04 | 65 | 28 |
| bl2 | 2022 | 1. FC Heidenheim 1846 | 67 | 31 |
| bl2 | 2023 | FC St. Pauli | 69 | 26 |
| bl2 | 2024 | 1. FC Köln | 61 | 15 |
| bl2 | 2025 | FC Schalke 04 | 70 | 19 |

The table is reconstructed from finished match results using 3 points for a win, 1 for a draw and 0 for a loss. Ranking uses points, goal difference and goals scored; exact ties share a rank.

## Match outcomes and scoring by season

| league_shortcut | season_start_year | matches | home_win_pct | draw_pct | away_win_pct | goals_per_match |
|---|---|---|---|---|---|---|
| bl1 | 2010 | 306 | 46.078 | 20.588 | 33.333 | 2.922 |
| bl1 | 2011 | 306 | 45.425 | 25.817 | 28.758 | 2.859 |
| bl1 | 2012 | 306 | 42.484 | 25.490 | 32.026 | 2.935 |
| bl1 | 2013 | 306 | 47.386 | 20.915 | 31.699 | 3.160 |
| bl1 | 2014 | 306 | 47.386 | 26.797 | 25.817 | 2.755 |
| bl1 | 2015 | 306 | 44.118 | 23.203 | 32.680 | 2.830 |
| bl1 | 2016 | 306 | 49.020 | 24.183 | 26.797 | 2.866 |
| bl1 | 2017 | 306 | 45.425 | 27.124 | 27.451 | 2.794 |
| bl1 | 2018 | 306 | 45.098 | 23.856 | 31.046 | 3.180 |
| bl1 | 2019 | 306 | 40.196 | 22.222 | 37.582 | 3.209 |
| bl1 | 2020 | 306 | 42.157 | 26.471 | 31.373 | 3.033 |
| bl1 | 2021 | 306 | 46.732 | 23.856 | 29.412 | 3.118 |
| bl1 | 2022 | 306 | 47.386 | 24.510 | 28.105 | 3.173 |
| bl1 | 2023 | 306 | 43.791 | 26.471 | 29.739 | 3.219 |
| bl1 | 2024 | 306 | 38.562 | 25.163 | 36.275 | 3.134 |
| bl1 | 2025 | 306 | 43.791 | 24.510 | 31.699 | 3.235 |
| bl2 | 2010 | 306 | 49.020 | 22.549 | 28.431 | 2.729 |
| bl2 | 2011 | 306 | 45.752 | 29.739 | 24.510 | 2.794 |
| bl2 | 2012 | 306 | 42.157 | 29.412 | 28.431 | 2.582 |
| bl2 | 2013 | 306 | 41.176 | 28.758 | 30.065 | 2.565 |
| bl2 | 2014 | 306 | 41.503 | 31.699 | 26.797 | 2.490 |
| bl2 | 2015 | 306 | 41.503 | 28.105 | 30.392 | 2.641 |
| bl2 | 2016 | 306 | 44.771 | 28.758 | 26.471 | 2.487 |
| bl2 | 2017 | 306 | 41.503 | 29.085 | 29.412 | 2.755 |
| bl2 | 2018 | 306 | 41.830 | 28.758 | 29.412 | 2.954 |
| bl2 | 2019 | 306 | 41.830 | 32.026 | 26.144 | 2.876 |
| bl2 | 2020 | 306 | 45.098 | 23.529 | 31.373 | 2.964 |
| bl2 | 2021 | 306 | 38.889 | 28.105 | 33.007 | 2.915 |
| bl2 | 2022 | 306 | 46.405 | 23.856 | 29.739 | 2.944 |
| bl2 | 2023 | 306 | 45.752 | 23.203 | 31.046 | 3.095 |
| bl2 | 2024 | 306 | 40.523 | 28.105 | 31.373 | 3.013 |
| bl2 | 2025 | 306 | 46.078 | 24.183 | 29.739 | 2.931 |

## Attendance and home advantage context

| league_shortcut | season_start_year | attendance_group | matches | home_win_pct |
|---|---|---|---|---|
| bl1 | 2018 | ATTENDANCE_RECORDED | 11 | 72.727 |
| bl1 | 2018 | MISSING_ATTENDANCE | 295 | 44.068 |
| bl1 | 2019 | ATTENDANCE_RECORDED | 69 | 39.130 |
| bl1 | 2019 | MISSING_ATTENDANCE | 237 | 40.506 |
| bl1 | 2020 | ATTENDANCE_RECORDED | 11 | 72.727 |
| bl1 | 2020 | MISSING_ATTENDANCE | 292 | 40.753 |
| bl1 | 2020 | ZERO_ATTENDANCE | 3 | 66.667 |
| bl1 | 2021 | ATTENDANCE_RECORDED | 1 | 0.000 |
| bl1 | 2021 | MISSING_ATTENDANCE | 305 | 46.885 |
| bl1 | 2022 | ATTENDANCE_RECORDED | 36 | 38.889 |
| bl1 | 2022 | MISSING_ATTENDANCE | 270 | 48.519 |
| bl2 | 2018 | MISSING_ATTENDANCE | 306 | 41.830 |
| bl2 | 2019 | ATTENDANCE_RECORDED | 4 | 25.000 |
| bl2 | 2019 | MISSING_ATTENDANCE | 302 | 42.053 |
| bl2 | 2020 | ATTENDANCE_RECORDED | 11 | 63.636 |
| bl2 | 2020 | MISSING_ATTENDANCE | 295 | 44.407 |
| bl2 | 2021 | ATTENDANCE_RECORDED | 3 | 33.333 |
| bl2 | 2021 | MISSING_ATTENDANCE | 303 | 38.944 |
| bl2 | 2022 | ATTENDANCE_RECORDED | 6 | 50.000 |
| bl2 | 2022 | MISSING_ATTENDANCE | 300 | 46.333 |

Zero attendance and missing attendance are kept in separate groups. A missing attendance value is not interpreted as proof that a match was played behind closed doors.

## Top goal scorers

| league_shortcut | season_start_year | scorer_name | goals | penalties | penalty_share |
|---|---|---|---|---|---|
| bl1 | 2020 | Robert Lewandowski | 39 | 7 | 0.179 |
| bl1 | 2025 | H. Kane | 36 | 10 | 0.278 |
| bl1 | 2021 | Robert Lewandowski | 35 | 5 | 0.143 |
| bl1 | 2023 | H. Kane | 32 | 4 | 0.125 |
| bl1 | 2019 | Robert Lewandowski | 31 | 5 | 0.161 |
| bl1 | 2016 | Robert Lewandowski | 30 | 5 | 0.167 |
| bl1 | 2015 | Robert Lewandowski | 30 | 1 | 0.033 |
| bl1 | 2011 | Huntelaar | 29 | 4 | 0.138 |
| bl1 | 2023 | S. Guirassy | 28 | 4 | 0.143 |
| bl2 | 2021 | S. Terodde | 28 | 1 | 0.036 |
| bl1 | 2024 | H. Kane | 27 | 7 | 0.259 |
| bl1 | 2017 | Robert Lewandowski | 27 | 5 | 0.185 |
| bl1 | 2011 | Gomez | 26 | 3 | 0.115 |
| bl1 | 2010 | Gomez | 26 | 0 | 0.000 |
| bl1 | 2015 | Aubameyang | 25 | 3 | 0.120 |
| bl1 | 2012 | Kießling | 25 | 3 | 0.120 |
| bl1 | 2021 | P. Schick | 24 | 1 | 0.042 |
| bl1 | 2012 | Robert Lewandowski | 24 | 1 | 0.042 |
| bl1 | 2023 | L. Openda | 23 | 2 | 0.087 |
| bl2 | 2022 | T. Kleindienst | 22 | 0 | 0.000 |

Scorer totals exclude own goals and matches whose provider goal-event count does not reconcile with the full-time score. This is deliberately conservative given the event-level source gaps.

## Highest Elo ratings

| team_name | rating_after | kickoff_utc | league_shortcut | season_start_year |
|---|---|---|---|---|
| FC Bayern München | 1,881.8 | 2026-04-25 13:30:00+00:00 | bl1 | 2025 |
| FC Bayern München | 1,878.9 | 2026-04-19 15:30:00+00:00 | bl1 | 2025 |
| FC Bayern München | 1,878.2 | 2026-05-16 13:30:00+00:00 | bl1 | 2025 |
| FC Bayern München | 1,876.6 | 2026-05-09 16:30:00+00:00 | bl1 | 2025 |
| FC Bayern München | 1,875.8 | 2026-04-11 16:30:00+00:00 | bl1 | 2025 |
| FC Bayern München | 1,874.6 | 2026-05-02 13:30:00+00:00 | bl1 | 2025 |
| FC Bayern München | 1,872.9 | 2026-04-04 13:30:00+00:00 | bl1 | 2025 |
| FC Bayern München | 1,872.6 | 2026-01-17 17:30:00+00:00 | bl1 | 2025 |
| FC Bayern München | 1,869.7 | 2026-03-21 14:30:00+00:00 | bl1 | 2025 |
| FC Bayern München | 1,869.5 | 2026-03-06 19:30:00+00:00 | bl1 | 2025 |

## Goal-event reconciliation by season

| league_shortcut | season_start_year | matches | reconciled_matches | mismatches |
|---|---|---|---|---|
| bl1 | 2010 | 306 | 279 | 27 |
| bl1 | 2011 | 306 | 306 | 0 |
| bl1 | 2012 | 306 | 306 | 0 |
| bl1 | 2013 | 306 | 300 | 6 |
| bl1 | 2014 | 306 | 304 | 2 |
| bl1 | 2015 | 306 | 304 | 2 |
| bl1 | 2016 | 306 | 295 | 11 |
| bl1 | 2017 | 306 | 299 | 7 |
| bl1 | 2018 | 306 | 300 | 6 |
| bl1 | 2019 | 306 | 294 | 12 |
| bl1 | 2020 | 306 | 302 | 4 |
| bl1 | 2021 | 306 | 303 | 3 |
| bl1 | 2022 | 306 | 299 | 7 |
| bl1 | 2023 | 306 | 300 | 6 |
| bl1 | 2024 | 306 | 302 | 4 |
| bl1 | 2025 | 306 | 302 | 4 |
| bl2 | 2010 | 306 | 199 | 107 |
| bl2 | 2011 | 306 | 198 | 108 |
| bl2 | 2012 | 306 | 304 | 2 |
| bl2 | 2013 | 306 | 302 | 4 |
| bl2 | 2014 | 306 | 304 | 2 |
| bl2 | 2015 | 306 | 305 | 1 |
| bl2 | 2016 | 306 | 303 | 3 |
| bl2 | 2017 | 306 | 301 | 5 |
| bl2 | 2018 | 306 | 296 | 10 |
| bl2 | 2019 | 306 | 301 | 5 |
| bl2 | 2020 | 306 | 303 | 3 |
| bl2 | 2021 | 306 | 303 | 3 |
| bl2 | 2022 | 306 | 303 | 3 |
| bl2 | 2023 | 306 | 302 | 4 |
| bl2 | 2024 | 306 | 301 | 5 |
| bl2 | 2025 | 306 | 304 | 2 |

The official final score is treated as the match result source. Goal-event counts are not artificially altered to force agreement.

## Official-table source exceptions

| league_shortcut | season_start_year | official_data_status | team_rows |
|---|---|---|---|
| bl2 | 2010 | SOURCE_UNUSABLE_ALL_ZERO | 18 |

## Elo model evaluation

| split_name | metric_name | metric_value | sample_size |
|---|---|---|---|
| test | accuracy | 0.482 | 4284 |
| test | actual_draw_rate | 0.254 | 4284 |
| test | baseline_brier_score | 0.651 | 4284 |
| test | brier_score | 0.615 | 4284 |
| test | draw_probability_gap | -0.003 | 4284 |
| test | elo_favourite_win_share | 0.482 | 4284 |
| test | mean_predicted_draw_probability | 0.252 | 4284 |
| test | multiclass_log_loss | 1.027 | 4284 |
| test | predicted_draw_rate | 0.000 | 4284 |
| train | accuracy | 0.476 | 5508 |
| train | actual_draw_rate | 0.264 | 5508 |
| train | baseline_brier_score | 0.647 | 5508 |
| train | brier_score | 0.621 | 5508 |
| train | draw_probability_gap | 0.000 | 5508 |
| train | elo_favourite_win_share | 0.476 | 5508 |
| train | mean_predicted_draw_probability | 0.264 | 5508 |
| train | multiclass_log_loss | 1.034 | 5508 |
| train | predicted_draw_rate | 0.000 | 5508 |

Accuracy is the share of top-probability 1X2 classes that match the result. Elo-favourite win share is the share of matches won by the side favoured by pre-match Elo; draws count as not winning the favourite. The model-quality gate requires the test predictions to include all three modal outcome classes.

## Season simulation coverage

| league_shortcut | season_start_year | snapshots | first_matchday | last_matchday | min_simulations | max_simulations |
|---|---|---|---|---|---|---|
| bl1 | 2025 | 35 | 0 | 34 | 10000 | 10000 |
| bl2 | 2025 | 35 | 0 | 34 | 10000 | 10000 |

The standard one-command run creates 10,000 vectorized Monte Carlo simulations for each matchday in the latest loaded season in each league. Historical season snapshots can be generated using the documented simulation CLI.

## Pipeline data-quality warnings

- **goal_running_score_missing** (1 rows): 1 of 27983 goal rows lack a complete running score (0.00%); 0 score values were reconstructed only where scoring_team_id made it deterministic.
- **goal_score_sequence_invalid** (1092 rows): 1092 matches have count-reconciled goal events but an invalid chronological running-score sequence; these matches have incomplete or invalid event sequences (unknown minutes, missing running scores or non-monotonic score progression) and are excluded from sequence-dependent comeback and late-goal analysis.
- **goal_minute_missing** (3361 rows): 3361 of 27983 goal rows have no source minute (12.01%). Preserved as NULL.
- **goal_scorer_missing** (3407 rows): 3407 of 27983 goal rows lack a usable scorer identity (12.18%). Raw source values were retained.
- **official_table_source_unusable** (1 rows): 1 rows failed
- **match_goal_count_reconciliation** (368 rows): 368 matches mismatch; too_few_goal_events=264; too_many_goal_events=104. Provider event records retained without fabrication.

These are provider/source limitations where indicated. Missing goal minutes, incomplete scorer metadata and event-count mismatches are preserved and exposed. They limit the affected goal-timing and scorer analyses; they do not change the full-time match-result-based Elo model.

## Query performance benchmark

- Before indexes: 37.218 ms
- After indexes: 35.222 ms
- Relative change: 5.362996399591601%

See `reports/performance_benchmark.md` for the full EXPLAIN ANALYZE plans and actual execution times.

## Reproducibility and interpretation

Raw OpenLigaDB responses remain the source evidence. The ETL is rebuilt from the local raw layer without further API calls when `--from-raw` is used. All predictions are generated before the corresponding match update; exact same-kickoff matches share the same pre-kickoff Elo state. Model parameters and historical baselines are fitted on 2010–2018 only; 2019–2025 is the held-out test period.

**Source attribution:** OpenLigaDB. See the project README for API, usage and ODbL license references.
