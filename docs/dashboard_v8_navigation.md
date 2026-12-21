# Dashboard V8 – Five-section navigation

## Navigation

The sidebar now contains exactly five user-facing sections:

1. Overview
2. League Explorer
3. Predictions & Scenarios
4. Players & Matches
5. Research Workbench

The app uses a controlled Streamlit sidebar radio navigation instead of Streamlit's automatic multipage navigation. This removes the extra `app` entrypoint item and avoids invalid multipage icon strings.

## Nested analysis tabs

### League Explorer
- Standings – historical Time Machine Table
- Clubs – Club Directory and club deep dive
- Team Profile – Elo history, home/away record and recent form

### Predictions & Scenarios
- Match Predictor – 1X2 probabilities and scoreline matrix
- Season Outlook – 10,000-run title/top-four/relegation simulation
- Home Advantage – historical outcome rates and attendance context

### Players & Matches
- Player Statistics – scorer leaderboard, penalties and recorded goal events
- Match Explorer – historical fixtures and goal events

### Research Workbench
- Model Performance – Brier score, calibration and baseline comparison
- Data Health – ETL logs, quality results and official-table exceptions
- SQL Lab – assignment SQL exercises and measured query benchmark

All 12 original analytical scripts are preserved in `analysis_pages/`. The folder is deliberately not named `pages/`, because Streamlit auto-discovers that reserved folder as a separate navigation list. Section wrappers execute those original files inside Streamlit tabs; the SQL, model, and database calculations are not reimplemented or removed.

## Validation

` scripts/validate_dashboard.py ` validates:
- The exact five-item controlled navigation contract.
- The app entrypoint.
- All four section wrappers.
- All 12 original analytical pages.
- Streamlit AppTest exceptions and visible errors against PostgreSQL.

The dashboard installer changes presentation and navigation files only. It does not alter Docker Compose, Dockerfile, PostgreSQL schema, ETL, Elo models, simulations, raw data, reference data, `.env`, or `.venv`.

## V8.1 compatibility correction

The consolidated navigation stores the 12 analytical page modules in `analysis_pages/`, not Streamlit's reserved `pages/` directory. Two legacy repository tests still asserted the old filesystem path. The installer now backs up and updates those two test references before running the full suite. The migration is exact-match, idempotent, and does not change any page calculations or runtime navigation.
