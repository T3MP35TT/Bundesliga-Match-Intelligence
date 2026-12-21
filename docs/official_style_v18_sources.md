# Official-style fixture, player and standings pages — V18

## Fixture data

- Fixture schedule, kick-off UTC, matchday/group, results and match status: OpenLigaDB `getmatchdata/{league}/{season}`.
- Team names, short names, abbreviations and crest URLs: OpenLigaDB season team records and the project's `dim_team` records.
- Goal events and result stages: the project's `fact_goal` and `fact_match_result` records.
- Fixture dates are grouped and displayed in `Asia/Kolkata`; the original UTC timestamp remains stored unchanged.

## Standings

The latest completed matchday table uses the season-scoped OpenLigaDB `getbltable/{league}/{season}` snapshot when it passes the project's validation. The dashboard compares it with a table reconstructed from completed match scores and shows a visible difference report if the two disagree. Historical matchday snapshots and Basic/Form/Home/Away views are reconstructed from the recorded match results.

OpenLigaDB is a third-party community data provider, not the official Bundesliga website. The dashboard links to the official Bundesliga table so the user can compare sources. The source label in the dashboard deliberately identifies the provider used.

## Player profile

- Recorded goals, penalties, match log and goal timing: project `fact_goal`/`fact_match` records.
- Season goal-getter comparison: `ref_goal_getter` compared with non-own-goal `fact_goal` rows by player ID. Differences are disclosed, never silently reconciled.
- Portrait images are exact-name references to independently sourced Wikimedia Commons files; attribution and licence links are shown beside the image. No fuzzy name matching is used.
- The Niclas Füllkrug profile snapshot is a manually captured, season-scoped official Bundesliga player-profile reference (2026/27, captured 18 December 2026). It is displayed separately from OpenLigaDB event totals. Its source URL and capture date are visible in the page. It is not represented as a live feed.
- No full squad roster, appearance list or advanced running/physical metrics are inferred for other players. Where a verified source snapshot is absent, those metrics are omitted.

## Current-season refresh

` scripts/refresh_current_season.py ` is run by the V18 Windows installer for `bl1`, season start year `2026` only. It fetches the season fixtures, provider table, available teams and goal-getter snapshot. Before writing any raw file or database row, the first-division loader requires 306 fixtures, 18 distinct clubs and 18 usable table rows. If these checks fail, the script aborts without importing a partial current season.

The loader upserts only the `bl1` 2026/27 season and its reference rows. It does not reload older seasons, retrain Elo, rebuild model evaluations, or rerun season simulations.
