# API setup and data sources

## 1. Primary source: OpenLigaDB

[OpenLigaDB](https://api.openligadb.de/) is the primary source for historical fixtures, match results, official-table snapshots and selected season reference data.

| League shortcut | Competition |
|---|---|
| `bl1` | 1. Bundesliga |
| `bl2` | 2. Bundesliga |

The season parameter is the calendar year in which the season starts: `2024` means 2024/25. The required history is start years 2010–2025 for each competition.

### Main endpoint families used

- `getmatchdata`: match fixtures, results and available goal events.
- `getbltable`: provider standings snapshots used for comparison with reconstructed tables.
- `getavailableteams`: season-scoped team references.
- `getgoalgetters`: season goal-getter snapshots; this is not a full squad roster.
- `getresulttypes`: global catalogue of result types.
- Available-group / matchday endpoints: matchday IDs and names where supplied.

The OpenLigaDB client does not require a project API key. Configure a meaningful `OPENLIGADB_USER_AGENT` in the local `.env` and replace any contact placeholder before sending live requests.

Fixture timestamps are stored in UTC. The dashboard presents kick-off times in `Asia/Kolkata` while retaining the original UTC timestamp in the warehouse. For the latest completed matchday, the dashboard uses the provider standings snapshot only when it passes the project validation; reconstructed tables and source differences remain available for comparison.

## 2. Request behaviour and safe collection

The project API client uses:

- cache-first retrieval and persisted raw responses;
- request spacing between ordinary network calls (configured with a minimum interval of at least one second);
- request timeouts and retry/backoff for transient failures;
- request logs and update state under `data/processed/` and `data/raw/_api_cache/`;
- a separate longer pacing interval for live requests (the recorded `live=True` default is 45 seconds per league).

Follow the provider's current fair-use guidance. Cache responses, check the provider's last-changed date before refreshing active data, space live requests, and back off when rate limited or when the service returns transient errors. Do not repeatedly redownload the complete historical dataset just to populate additive reference metadata.

### Common commands

```powershell
# Full historical extraction / pipeline
python -m src.pipeline --mode full

# Optional supplementary reference endpoints
python -m src.extract.historical --mode full --include-reference-endpoints

# Retrieve the global result-type catalogue
python -m src.extract.supplemental_endpoints --result-types

# Retrieve season group catalogues (32 league-season requests)
python -m src.extract.supplemental_endpoints --groups

# Backfill newly collected metadata from cached source JSON
python scripts/backfill_api_enrichment.py
```

Use the offline rebuild command in [Reproducibility](reproducibility.md) when the raw source layer already exists and the goal is to rebuild the warehouse without new API requests.

## 3. Raw-data layout and provenance

The original source responses are retained before parsing. Typical files include:

```text
data/raw/
├── bl1_2024.json
├── bl1_2024_official_table.json
├── bl2_2024.json
├── bl2_2024_official_table.json
├── bl1/ and bl2/               # structured season reference snapshots
├── _reference/                 # global reference catalogues
└── _api_cache/                 # regenerable HTTP response cache
```

Request audit and pacing state are stored under `data/processed/`. The cache is regenerable; the raw season and reference snapshots are the source boundary for offline rebuilding. Raw JSON may be distributed separately from a source-only Git clone.

## 4. Result-stage parsing and metadata enrichment

Each `matchResults` stage is retained in `fact_match_result`. The parser prefers the machine-readable `resultTypeKind` (`HalfTime`, `After90Minutes`, `AfterExtraTime`, `AfterPenalties`). For older records with missing or `Unknown` kinds, it falls back to result-name semantics and only then to legacy numeric IDs. It does not infer a global ID-to-kind mapping from per-match historic rows.

The metadata enrichment migration/backfill adds source league/season metadata, timezone and matchday groups, team identity fields, all result stages and goal-event comments. It is additive; it does not rewrite final scores, match status, kickoff, goal-event counts, table validation, Elo ratings or simulations.

The documented current-season refresh is intentionally narrow: it refreshes the 1. Bundesliga 2026/27 season and validates the expected 306 fixtures, 18 distinct clubs and usable standings rows before writing. It does not reload the historical seasons or automatically refit Elo and simulations.

## 5. Optional enrichment source: API-Football / API-Sports

API-Football is used as an optional supplementary source for player profiles, current-squad image collection and a small, separately audited event-recovery investigation. It is not the primary source for the 16-season match dataset.

The scheduled current-squad image worker:

1. Calls the configured API-Football collector from GitHub Actions.
2. Stores portrait objects and resumable collector state in the private Neon Object Storage bucket `player-portraits`.
3. Updates the corresponding image metadata in Neon PostgreSQL.
4. Uses a write-capable object-storage credential only inside the worker.

The Streamlit cloud dashboard has a separate `storage:read` credential. `ENABLE_API_FOOTBALL_IMAGE_DISPLAY` is documented as false until display/redistribution rights are confirmed. Provider images are not automatically public-domain or Creative Commons assets; review the provider's current terms before redistributing them.

## 6. Player identity rules

The project does not guess player identity from partial names. A player portrait is attached only when the profile name and career team history support the expected player/team/season association. Unmatched or ambiguous records remain unresolved rather than receiving an unrelated image.

OpenLigaDB `getgoalgetters` is a season scorer snapshot, not a complete roster or appearance feed. See [Player data and attribution](player_data_and_attribution.md).

## 7. Secrets

Keep all credentials out of source code and version control:

- Local OpenLigaDB configuration and PostgreSQL credentials belong in `.env`.
- Cloud dashboard database and object-storage read credentials belong in Streamlit secrets.
- API-Football, direct Neon worker connection and object-storage write credentials belong in GitHub Actions secrets.

Never use a database-owner URL as the hosted Streamlit dashboard connection.
