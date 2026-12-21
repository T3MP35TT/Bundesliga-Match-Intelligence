# Official Table Exception Resolution Guide

The pipeline compares points reconstructed from `fact_match` against the official `getbltable` response. A non-zero `points_diff` is not automatically labelled as a confirmed points deduction. The loader records the observed pattern with `REVIEW_REQUIRED` so the exception is visible and cannot be mistaken for a verified explanation.

| Diagnostic category | Evidence recorded | Investigation steps |
|---|---|---|
| `MATCH_COUNT_MISMATCH` | Reconstructed appearances differ from official match count | Compare source match IDs, postponed/cancelled fixtures, duplicate fixtures and team mapping |
| `RESULT_DATA_MISMATCH` | Match count is aligned but reconstructed W/D/L differs from official totals | Inspect `matchResults`, confirm final `resultTypeID`, corrected scores and match completion flags |
| `POINTS_ONLY_MISMATCH` | Match count and available W/D/L totals reconcile, but points differ | Check documented league points deductions, official-table adjustments and corrected source records |
| `NO_COMPUTED_MATCH_ROWS` | Official team has no reconstructed team-match rows | Check whether the team or its fixtures are missing from the raw response |

## Required manual close-out

For every row in `table_validation` where `points_diff <> 0`:

1. Open the raw JSON file for that league and season.
2. Compare all fixtures involving the team against the official match count and W/D/L totals.
3. Verify the full-time result using `resultTypeID` rather than assuming the order of `matchResults`.
4. Check official competition records for a confirmed points deduction or adjustment.
5. Update `exception_reason` with the evidence, source reference and conclusion. Do not remove the original discrepancy.
6. Keep unresolved items labelled as review-required; do not claim the table is fully reconciled until the reason is confirmed.

No real discrepancy is pre-filled in this project because the historical API datasets have not yet been downloaded in the build environment.


## Unusable official-table snapshot
An official table response containing the expected team rows but zero values for all standings statistics is not a valid ground truth. It is recorded as `SOURCE_UNUSABLE_ALL_ZERO`; official points differences are left NULL and the cached raw JSON is retained. Do not report these rows as points deductions or alter reconstructed standings to match placeholders. The API's documented table schema contains no `rank` field; an absent official rank is therefore not itself a data-quality failure.
