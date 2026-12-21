# Rolling-form query performance benchmark

Measured at (UTC): 2026-12-18T12:08:36.436890+00:00

The benchmark compares the same `fact_team_match` rolling-five-points query with the two dedicated covering partial indexes absent and present. Existing project indexes are not otherwise changed. The script restores both intended indexes in a `finally` block.

- Before index execution time: **37.218 ms**
- After index execution time: **35.222 ms**
- Difference (before - after): **1.9960000000000022 ms**
- Relative change: **5.36%**

The measured after-index execution was faster on this run. This is environment- and cache-dependent; retain both measured plans and timings.

## Before indexes

```text
WindowAgg  (cost=2703.36..3144.00 rows=19584 width=66) (actual time=19.910..36.243 rows=19584 loops=1)
  Buffers: shared hit=426
  ->  Sort  (cost=2703.36..2752.32 rows=19584 width=58) (actual time=19.895..22.513 rows=19584 loops=1)
        Sort Key: "*SELECT* 1".team_id, "*SELECT* 1".kickoff_utc, "*SELECT* 1".match_id
        Sort Method: quicksort  Memory: 1840kB
        Buffers: shared hit=426
        ->  Result  (cost=0.00..1307.28 rows=19584 width=58) (actual time=0.008..11.207 rows=19584 loops=1)
              Buffers: shared hit=426
              ->  Append  (cost=0.00..1111.44 rows=19584 width=58) (actual time=0.007..9.295 rows=19584 loops=1)
                    Buffers: shared hit=426
                    ->  Subquery Scan on "*SELECT* 1"  (cost=0.00..506.76 rows=9792 width=58) (actual time=0.007..4.404 rows=9792 loops=1)
                          Buffers: shared hit=213
                          ->  Seq Scan on fact_match  (cost=0.00..408.84 rows=9792 width=69) (actual time=0.006..2.824 rows=9792 loops=1)
                                Filter: (is_finished AND (home_goals_ft IS NOT NULL) AND (away_goals_ft IS NOT NULL))
                                Buffers: shared hit=213
                    ->  Subquery Scan on "*SELECT* 2"  (cost=0.00..506.76 rows=9792 width=58) (actual time=0.014..3.531 rows=9792 loops=1)
                          Buffers: shared hit=213
                          ->  Seq Scan on fact_match fact_match_1  (cost=0.00..408.84 rows=9792 width=69) (actual time=0.012..2.620 rows=9792 loops=1)
                                Filter: (is_finished AND (home_goals_ft IS NOT NULL) AND (away_goals_ft IS NOT NULL))
                                Buffers: shared hit=213
Planning:
  Buffers: shared hit=51
Planning Time: 0.242 ms
Execution Time: 37.218 ms
```

## After indexes

```text
WindowAgg  (cost=2703.36..3144.00 rows=19584 width=66) (actual time=20.164..34.404 rows=19584 loops=1)
  Buffers: shared hit=426
  ->  Sort  (cost=2703.36..2752.32 rows=19584 width=58) (actual time=20.148..22.688 rows=19584 loops=1)
        Sort Key: "*SELECT* 1".team_id, "*SELECT* 1".kickoff_utc, "*SELECT* 1".match_id
        Sort Method: quicksort  Memory: 1840kB
        Buffers: shared hit=426
        ->  Result  (cost=0.00..1307.28 rows=19584 width=58) (actual time=0.008..10.734 rows=19584 loops=1)
              Buffers: shared hit=426
              ->  Append  (cost=0.00..1111.44 rows=19584 width=58) (actual time=0.008..8.754 rows=19584 loops=1)
                    Buffers: shared hit=426
                    ->  Subquery Scan on "*SELECT* 1"  (cost=0.00..506.76 rows=9792 width=58) (actual time=0.007..3.814 rows=9792 loops=1)
                          Buffers: shared hit=213
                          ->  Seq Scan on fact_match  (cost=0.00..408.84 rows=9792 width=69) (actual time=0.007..2.864 rows=9792 loops=1)
                                Filter: (is_finished AND (home_goals_ft IS NOT NULL) AND (away_goals_ft IS NOT NULL))
                                Buffers: shared hit=213
                    ->  Subquery Scan on "*SELECT* 2"  (cost=0.00..506.76 rows=9792 width=58) (actual time=0.011..3.531 rows=9792 loops=1)
                          Buffers: shared hit=213
                          ->  Seq Scan on fact_match fact_match_1  (cost=0.00..408.84 rows=9792 width=69) (actual time=0.010..2.611 rows=9792 loops=1)
                                Filter: (is_finished AND (home_goals_ft IS NOT NULL) AND (away_goals_ft IS NOT NULL))
                                Buffers: shared hit=213
Planning:
  Buffers: shared hit=31 read=2
Planning Time: 0.500 ms
Execution Time: 35.222 ms
```
