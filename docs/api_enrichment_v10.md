# API Data Enrichment V10

## Scope

V10 enriches the existing Bundesliga warehouse using cached OpenLigaDB match JSON and the team/scorer reference snapshots already stored in `data/raw`. It does not reload historical fact data, re-run Elo, re-create simulations, or replace the PostgreSQL volume.

## Source fields preserved

- Match: source league ID/name, source season, timezone, matchday group ID/name, kickoff update timestamp already in the base fact, venue and attendance.
- Team: team group, three-letter abbreviation (TLA), Wikidata ID and existing badge/short name.
- Match results: every result stage, source result ID/order/name, scores, numeric type ID, machine-readable type kind and description.
- Goal event: source comment in addition to scorer, minute, credited team, running score, penalty/own-goal and overtime flags.
- Reference snapshots: official global result-type catalogue and matchday group catalogue when collected.

## How score parsing works

`resultTypeKind` is preferred for result selection: `HalfTime`, `After90Minutes`, `AfterExtraTime` and `AfterPenalties`. For historic records with `Unknown` or missing kind, the parser falls back to result-name semantics and only then to legacy numeric result IDs. Each raw result stage is retained independently in `fact_match_result`.

The global `ref_result_type` map is populated only from `/getresulttypes`. The parser deliberately does not infer a global ID-to-kind mapping by grouping individual match result rows, since older seasons can reuse legacy numeric IDs inconsistently.

## Player scorer reconciliation

`Player Statistics` compares the season snapshot in `ref_goal_getter` with event-derived non-own-goal counts from `fact_goal`, keyed by scorer ID. Differences are displayed for review rather than silently forcing either source to match. The page still discloses missing scorer identity and incomplete goal-event coverage. These records do not represent a complete squad roster or player appearance statistics.

## Matchday & Fixtures

The new tab in Players & Matches uses `fact_match`, `ref_available_group`, `fact_goal` and `fact_match_result` to show:
- fixture calendar and matchday labels;
- finished versus scored fixture coverage;
- goals per scored matchday;
- per-fixture kickoff, venue, city, attendance and event count;
- all source result stages for a selected fixture.

## Safe backfill

The installer applies `sql/04_api_enrichment.sql` and runs `scripts/backfill_api_enrichment.py`. The backfill reads existing `data/raw/{league}_{season}.json` files and optional `available_groups.json` / `_reference/result_types.json` files. It only updates the additive metadata columns and inserts metadata rows. It does not update full-time scores, match status, kickoff, `fact_goal` event counts, `table_validation`, Elo, predictions, simulations or marts.

## Optional API calls

No artificial daily API budget is imposed by this project. OpenLigaDB's current Terms of Use state that the API is free and available without registration or a fixed request quota. Their fair-use guidance asks clients to cache responses, check `getlastchangedate`, stagger requests, back off for 429/5xx, and during live matches make at most one request every 30–60 seconds per league. This client keeps at least one second between ordinary network calls; its optional `live=True` methods additionally apply a 45-second per-league interval by default.

After V10 is installed, these optional calls can populate metadata not already present in match JSON:

```powershell
# One global result-type catalogue request:
.\.venv\Scripts\python.exe -m src.extract.supplemental_endpoints --result-types

# Optional group catalogue for every configured league-season (32 API requests):
.\.venv\Scripts\python.exe -m src.extract.supplemental_endpoints --groups

# Load any newly collected catalogues; facts are not reloaded:
.\.venv\Scripts\python.exe scripts\backfill_api_enrichment.py
```

The full `getmatchdata` history should not be re-fetched solely for this enrichment. Follow the provider's caching/fair-use terms and use `getlastchangedate` when refreshing active data.
