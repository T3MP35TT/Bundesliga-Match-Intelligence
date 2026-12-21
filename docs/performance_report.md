# SQL Performance Report

## Query evaluated

Query 14: rolling five-match points per team, implemented over the `fact_team_match` view.

## Method

1. Load the full historical dataset.
2. Run the `EXPLAIN (ANALYZE, BUFFERS)` statement in section 18 of `sql/03_analysis_queries.sql` before creating `ix_match_home_form` and `ix_match_away_form`.
3. Save the full plan and `Execution Time` below.
4. Create the two indexes and run `ANALYZE fact_match`.
5. Run the identical query again and save the plan and `Execution Time`.
6. Use the same PostgreSQL instance and comparable cache conditions for both runs.

## Results (fill after execution on the populated Docker database)

| Measurement | Before index | After index |
|---|---:|---:|
| Execution time (ms) | Pending local measurement | Pending local measurement |
| Shared hit blocks | Pending | Pending |
| Shared read blocks | Pending | Pending |
| Plan type | Pending | Pending |

## Interpretation

Do not claim an improvement unless the measured execution time supports it. PostgreSQL may choose a sequential scan for a small table; this is a planner decision, not necessarily a defect. Record row count, PostgreSQL version, hardware and cache state alongside the plans.
