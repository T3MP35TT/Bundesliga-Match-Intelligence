# Player Profile V11.1 — role metadata and scope

## Filter and layout behaviour

The Player Statistics page now uses this control order: Competition → Season → Minimum recorded goals → Team → Player. The selected Team narrows only the Player dropdown and individual event profile. The season-wide scorer KPIs, rankings, API reconciliation and leaderboard remain season-wide and are not filtered by Team or Player.

The selected player's event profile (portrait, statistics and match event table) is rendered directly below the filter strip and before all season-wide scoring analysis.

Player dropdown role markers:

- `(C)` means the player is listed as that club's captain for the chosen season.
- `(G)` means the DFB squad reference identifies the player as a goalkeeper for the chosen season.
- Both markers appear when both flags apply.

## Data coverage limitation

OpenLigaDB's `getgoalgetters` endpoint is a season scorer snapshot, not a complete squad, position or captaincy feed. The existing local database has scorer and goal-event records but does not contain a full roster/position/captain schema. This update therefore combines:

1. Recorded goal scorers linked to their team through `fact_goal.scoring_team_id`.
2. Separate, exact-name role records for captains and goalkeepers in `data/reference/player_roles_2025_26_bl1.csv`.

This is **not a complete squad list**. Non-scoring outfield players who are neither captain nor goalkeeper will not appear unless a future verified roster source is added. Names are matched exactly after whitespace/case normalization; no fuzzy or abbreviated-name identity guesses are made. This avoids attaching a role to the wrong player.

Role reference coverage in this package is `bl1`, season start year `2025` (2025/26). Other competition-seasons display no role badges unless a separately verified role reference is added.

## Role source references

Captain assignments are sourced from the official Bundesliga 2025/26 captain guide:

- https://www.bundesliga.com/en/bundesliga/news/captains-2025-26-manuel-neuer-bayern-munich-emre-can-borussia-dortmund-33466

Goalkeeper designations are sourced from the DFB data center's 2025/26 Bundesliga squad pages, one per club. The CSV stores the direct squad-page URL on every goalkeeper row:

- Bayern München: https://datencenter.dfb.de/en/competitions/12/seasons/2025-2026/teams/209
- Bayer 04 Leverkusen: https://datencenter.dfb.de/en/competitions/bundesliga/seasons/2025-2026/teams/bayer-leverkusen
- Eintracht Frankfurt: https://datencenter.dfb.de/en/competitions/12/seasons/2025-2026/teams/530
- Borussia Dortmund: https://datencenter.dfb.de/en/competitions/bundesliga/seasons/2025-2026/teams/borussia-dortmund
- SC Freiburg: https://datencenter.dfb.de/en/competitions/bundesliga/seasons/2025-2026/teams/sc-freiburg
- 1. FSV Mainz 05: https://datencenter.dfb.de/en/competitions/bundesliga/seasons/2025-2026/teams/1-fsv-mainz-05
- RB Leipzig: https://datencenter.dfb.de/en/competitions/bundesliga/seasons/2025-2026/teams/rb-leipzig
- SV Werder Bremen: https://datencenter.dfb.de/en/competitions/bundesliga/seasons/2025-2026/teams/werder-bremen
- VfB Stuttgart: https://datencenter.dfb.de/en/competitions/bundesliga/seasons/2025-2026/teams/vfb-stuttgart
- Borussia Mönchengladbach: https://datencenter.dfb.de/en/competitions/bundesliga/seasons/2025-2026/teams/borussia-monchengladbach
- VfL Wolfsburg: https://datencenter.dfb.de/en/competitions/bundesliga/seasons/2025-2026/teams/vfl-wolfsburg
- FC Augsburg: https://datencenter.dfb.de/en/competitions/bundesliga/seasons/2025-2026/teams/fc-augsburg
- 1. FC Union Berlin: https://datencenter.dfb.de/en/competitions/bundesliga/seasons/2025-2026/teams/1-fc-union-berlin
- FC St. Pauli: https://datencenter.dfb.de/en/competitions/bundesliga/seasons/2025-2026/teams/fc-st-pauli
- TSG Hoffenheim: https://datencenter.dfb.de/en/competitions/bundesliga/seasons/2025-2026/teams/tsg-hoffenheim
- 1. FC Heidenheim 1846: https://datencenter.dfb.de/en/competitions/bundesliga/seasons/2025-2026/teams/1-fc-heidenheim
- 1. FC Köln: https://datencenter.dfb.de/en/competitions/bundesliga/seasons/2025-2026/teams/1-fc-cologne
- Hamburger SV: https://datencenter.dfb.de/en/competitions/bundesliga/seasons/2025-2026/teams/hamburger-sv-943

## Data integrity

- No PostgreSQL schema changes or migrations are required.
- No OpenLigaDB API calls are made by the page or installer.
- No raw match/goal data, ELO ratings, predictions, simulations or model outputs are recalculated.
- The minimum-goals filter applies only to season-wide scorer analysis. It does not hide a selected team's role-only captain/goalkeeper entries from the player selector.
- Season-wide ranking calculations remain independent of Team and Player selections.
