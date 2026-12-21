# Historical Goal-Event Data Completeness

## Scope

The historical goal-event audit covers 9,792 finished matches from the 1. Bundesliga and 2. Bundesliga, seasons 2010/11 through 2025/26. The local raw dataset contains 27,983 goal-event records.

## Findings

- **629 finished 0-0 matches have no goal-event records.** These are valid goalless matches. An empty `goals` list for a 0-0 result is not a data-quality failure.
- **152 matches have a non-zero final score but no goal-event records** in the downloaded historical data. Their match results are present, but individual scorer and goal-minute details are unavailable in the raw response.
- Other matches contain partial or incomplete event metadata, such as missing scorer names, minutes or scoring-team IDs. These limitations are recorded by the goal-event quality audit and should be considered when using event-level statistics.

## OpenLigaDB recovery check

A recovery check was performed for all 152 matches with a non-zero final score and no goal-event records. It checked the OpenLigaDB match-data endpoints at three levels:

1. Full league-season responses.
2. Individual matchday responses.
3. Individual match-ID responses for all 152 affected matches.

**No goal events were returned for any of the 152 matches.** The season and matchday requests did not provide missing events, and the individual match lookups also returned no goal records. The recovery run saved its results separately; it did not overwrite the original JSON files or modify PostgreSQL.

This finding means the missing events could not be recovered from the OpenLigaDB responses available during this check. It does not prove that no third-party source has the information.

## How the project handles this limitation

- The full-time match result remains the source of truth for the score, match outcome, league table, points and team-level results.
- A missing goal-event list does **not** make a match invalid.
- A finished 0-0 match with no goal events is treated as valid, not as missing data.
- Goal-event records are used for scorer, minute, penalty, own-goal and score-progression analysis only where the source supplies usable information.
- Missing goal events or incomplete event metadata are not filled with invented scorers, minutes or goals.
- Original OpenLigaDB responses are retained. Recovery results and quality classifications are kept separately so the source data remains auditable.

## Audit outputs

The local audit and recovery utilities write these files under `reports/data_quality/`:

- `goal_event_quality_matches.csv`
- `goal_event_quality_events.csv`
- `goal_event_quality_seasons.csv`
- `goal_event_quality_summary.txt`
- `goal_event_api_recovery_results.csv`
- `goal_event_api_recovery_events.csv`
- `goal_event_api_recovery_summary.txt`

Recovered-response candidates are stored separately under `data/processed/goal_event_recovery/api_recovery/`.

## Interpretation

The limitation affects historical **goal-event detail**, not the existence or validity of the corresponding match result. League standings, points, wins/draws/losses and match scores continue to use the recorded full-time results. Any analysis based on individual scorers, goal minutes or event sequences must disclose the incomplete source coverage and avoid treating unavailable records as zero goals.
