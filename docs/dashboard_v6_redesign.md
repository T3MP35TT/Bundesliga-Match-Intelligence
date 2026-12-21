# Dashboard V6 — presentation redesign

## Why this revision exists

The supplied V5 page captures showed a technically functional but visually unfinished interface: inconsistent dark Plotly canvases on a light page, undersized charts, clipped tables, too much unstructured whitespace, weak page hierarchy and a technical `app` navigation entry. The title-race page also plotted title, top-four and relegation probabilities on a shared axis even though their ranges can be very different.

## Shared design system

- Bundesliga-inspired navy and red identity, with a light analytical canvas.
- Grouped sidebar navigation; the internal `app.py` router is no longer exposed as a page.
- Reusable page headers, KPI cards and section headings.
- Consistent Plotly white template, typography, hover styling, axis grid and chart sizing.
- Responsive full-width charts and larger readable result tables.
- Database connection errors are placed in a diagnostic expander rather than dumping technical details into the main page.

## Page-level changes

| Page | Presentation changes |
|---|---|
| Executive Overview | Competition/season filters, archive KPIs, scoring trend, outcome trend and season snapshot |
| Time Machine Table | Compact filters, snapshot KPIs, full-width standings and sorted horizontal points chart |
| Team Profile | Elo trajectory, home/away split and clearer recent-results section |
| Match Predictor | 1X2 probability chart, larger scoreline matrix and ranked likely scorelines |
| Title & Relegation Race | Snapshot KPI cards, full ranking and separate title/top-four/relegation charts to avoid scale distortion |
| Home Advantage Lab | Season outcome trend, zero-vs-missing attendance distinction and grouped attendance comparison |
| Model Report Card | Brier/baseline scorecards, reliability curve, draw calibration diagnostics and metrics detail |
| Data Health | ETL and DQ scorecards, key findings first, raw detail tables in expanders |
| Historical Match Explorer | Fixture summary, readable score display and selected-match event detail |
| Club Directory | Wider league table, points-vs-Elo view and club deep dive with history/scoring contributors |
| Player Statistics | Scorer KPI cards, ranked table, clearer leaderboard and selected-player event profile |
| SQL Lab | Exercise workbench layout, read-only labels, result table and CSV export |

## Data and model scope preserved

V6 does not alter the warehouse schema, fact data, API extraction, Elo training, backtest, simulations, SQL query definitions or source-data warning policy. It uses the same PostgreSQL data and the same assignment SQL. The dashboard remains SQL-only at runtime.

Player statistics remain event-based. OpenLigaDB's goal events and goal-getter endpoint do not establish complete squad membership, appearances, assists or playing positions. Those values are not fabricated.

## Safe installation over V5

1. Extract the V6 ZIP into a separate staging folder, for example `D:\Bundesliga_Match_Intelligence_V6_Staging`.
2. Run `INSTALL_DASHBOARD_V6.ps1 -ProjectRoot D:\Bundesliga_Match_Intelligence` from that staging folder.
3. The installer backs up the previous dashboard files, copies only UI source/theme files, runs compilation, pytest and the live dashboard validator, then rebuilds only the dashboard service.
4. Open `http://localhost:8501` after the dashboard container is healthy.

No `docker compose down -v`, database recreation, historical reload or model retraining is performed.
