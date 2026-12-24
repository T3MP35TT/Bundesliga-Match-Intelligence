# Player data, profile scope and attribution

## 1. What the player pages represent

Player Statistics is an event/scorer-oriented feature, not a complete squad-management system. Its main historical inputs are:

- OpenLigaDB `getgoalgetters` season scorer snapshots;
- event-derived scorer and goal records in `fact_goal`;
- the scoring-team association in `fact_goal.scoring_team_id`;
- separately verified role references where available;
- independently sourced player portrait assets and their metadata/credits.

Season goal-getter snapshots are compared with event-derived non-own-goal counts by player ID. Differences are displayed for review; neither source is silently forced to match the other.

## 2. Filter and profile behaviour

The documented Player Statistics filter order is Competition → Season → Minimum recorded goals → Team → Player. Team selection narrows the player selector and the individual profile; season-wide scorer KPIs, rankings and reconciliation remain season-wide. The selected player's event profile appears below the filter strip.

Role markers:

- `(C)` indicates the player is listed as that club's captain for the selected season.
- `(G)` indicates a goalkeeper in the verified DFB squad reference for that season.

The documented captain/goalkeeper reference coverage is 1. Bundesliga 2025/26. Do not imply the flags exist for every competition and season.

## 3. Identity matching rules

The profile pipeline favours precision over forced coverage:

- A player-image/profile match requires a supported name match and career team history consistent with the club and season.
- Ambiguous or unmatched records remain unresolved.
- The collector does not use fuzzy or abbreviated-name guesses to attach an image or role.
- Non-scoring outfield players who are not represented in the available role reference may not appear.

This is not a complete registered squad, position, appearance or assists database.

## 4. Portrait sources and rights

Local portraits are stored below `images/players/` with provider, image URL, API player ID and verified project aliases recorded in `images/players/manifest.json` where packaged. Unmatched entries are recorded separately rather than receiving substitute images.

The optional API-Football image collector stores current player portrait objects in the private Neon Object Storage bucket `player-portraits` for the cloud runtime. The Streamlit app uses read-only image access; the scheduled GitHub Actions worker has the separate write-capable credential.

API-Football / API-Sports images are provider content. They are not automatically public-domain or Creative Commons assets. Review the provider's current documentation and terms before redistribution:

- [API-Football documentation](https://www.api-football.com/documentation-v3)
- [API-Football terms](https://www.api-football.com/terms)

The cloud display setting is documented as `ENABLE_API_FOOTBALL_IMAGE_DISPLAY=false` until redistribution/display rights are confirmed. Verified Wikimedia Commons assets may be used where their individual attribution and licence information is retained.

## 5. Role source provenance

The documented 2025/26 Bundesliga captain list is sourced from the [official Bundesliga captain guide](https://www.bundesliga.com/en/bundesliga/news/captains-2025-26-manuel-neuer-bayern-munich-emre-can-borussia-dortmund-33466).

Goalkeeper designations are sourced from the DFB Data Center's 2025/26 Bundesliga squad pages. The role reference CSV retains the source URL with the corresponding row. The source list includes the DFB squad pages for the 18 clubs in that season.

## 6. Analytical caution

Missing scorer identity or minute data limits event-level statistics. Player totals should state whether they come from the API season snapshot or event-derived records, and should not be treated as a complete appearance or player-performance dataset.
