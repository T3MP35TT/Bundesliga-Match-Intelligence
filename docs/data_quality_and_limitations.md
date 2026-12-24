# Data quality, exceptions and source limitations

## 1. Data quality principles

OpenLigaDB is a community-maintained source. The project retains source responses and reports missing or inconsistent values rather than fabricating goal events, scorers, minutes, attendance or standings. Data-quality checks are evidence about the supplied source and loaded records; a pipeline run can complete successfully while non-blocking WARN findings remain.

Read a DQ row using all relevant fields:

- `severity`: impact category if the rule fails;
- `passed`: whether the condition passed for that check;
- `failed_rows`: number of affected rows;
- `details`: explanation and scope.

A rule labelled `ERROR` can still have `passed = true` and `failed_rows = 0`. The severity label alone does not indicate that the run failed.

## 2. Latest recorded goal-event quality state

The full offline rebuild on 23 December 2026 completed successfully from the saved raw data and processed all 32 historical league-seasons. The final recorded database quality checks covered 28,404 rows in `fact_goal` and reported:

| Finding | Count / rate |
|---|---:|
| Missing running score | 1 |
| Invalid chronological score sequences | 1,098 |
| Missing goal minutes | 3,361 (11.83%) |
| Missing scorer identities | 3,410 (12.01%) |
| Match/event-count mismatches | 359 (255 too few, 104 too many) |

These are the latest recorded database-wide figures from that rebuild. They are not the same as the initial raw-only audit counts; preserve the date and denominator when quoting them.

## 3. Recovery investigation

An earlier raw-data audit covered 9,792 finished matches and 27,983 raw OpenLigaDB goal-event rows. Match scores implied 28,506 goals. The initial audit identified 368 event-count mismatches and 152 finished non-zero-score matches with no goal-event rows. Retrying OpenLigaDB at season, matchday and individual-match levels did not return events for those 152 matches.

A supplementary API-Football investigation retained ten fixture responses. Seventeen candidate rows were individually reviewed:

- 10 rows were marked `READY_FOR_IMPORT` and inserted across nine matches with audit links.
- 7 rows from BL2 match 63678 (Heidenheim 5–2 Karlsruhe, 2022/23) remained `REVIEW_MATCH_CONFLICT` and were not imported because the score-state sequence could not be mapped safely.

The supplement improves some event detail; it does not resolve all historical source gaps. The raw OpenLigaDB files were not overwritten. Recovery imports are separately audited and preserved by the loader.

## 4. Match results and goal events are different evidence

A completed match score can remain valid even when its event list is incomplete. Use `fact_match` full-time scores for match outcomes, standings, points and team-level win/draw/loss analysis. Use `fact_goal` only for scorer, minute, penalty, own-goal, comeback and score-progression analyses where the event records meet the relevant quality criteria.

A 0–0 match with no goal events is valid. A positive final score with no or incomplete events is an event-coverage limitation, not a reason to discard the match result. Event-sequence analyses should exclude non-reconciling or non-monotonic score sequences and disclose the eligible sample.

## 5. Official-table reconciliation

`table_validation` compares standings reconstructed from match results with the OpenLigaDB standings snapshot where that snapshot is usable.

- `official_data_status='VALID'`: the provider snapshot contains populated standings values and can be compared.
- `official_data_status='SOURCE_UNUSABLE_ALL_ZERO'`: team rows are present, but standings statistics are all zero. This is not a real table and must not be interpreted as a points deduction.
- A non-zero `points_diff` is an observed discrepancy, not proof of a points deduction. Use match-count and W/D/L diagnostics, then check official competition records before assigning a cause.
- The documented `BlTableTeam` source response does not provide an official rank field; `official_rank` should remain NULL unless the source explicitly supplies one.

The 2. Bundesliga 2010/11 all-zero snapshot is a documented unusable source example. Preserve the original response and exception classification.

## 6. Safe exception handling

For an unresolved official-table discrepancy:

1. Inspect the original raw JSON for that league-season.
2. Compare fixtures, match IDs, team mappings and match counts.
3. Check `matchResults` and choose the final result stage by `resultTypeKind` / documented semantic fallback, not array position alone.
4. Check official competition records for a documented adjustment.
5. Record the evidence, source reference and conclusion in the exception fields.
6. Keep unresolved findings explicitly marked as review-required.

Do not alter a result or invent an explanation merely to force reconciliation.

## 7. Player data limitations

`getgoalgetters` is a season scorer snapshot, not a complete squad, appearance or position feed. The Player Statistics page reports recorded scorers and verified role references where available. The documented captain/goalkeeper role reference is limited to 1. Bundesliga 2025/26. Do not describe the page as a complete registered-squad database.

## 8. What a successful pipeline means

A successful pipeline status means the configured processing steps completed and required ERROR-level gates passed. It does not mean every upstream goal event is present or that every official-table snapshot is usable. Source completeness and application execution are separate acceptance dimensions.
