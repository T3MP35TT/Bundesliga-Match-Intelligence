# Dashboard V7 – visual design update

V7 is a presentation-layer update for the existing Bundesliga Match Intelligence Streamlit application.

## Design direction

- Light analyst workspace with a neutral canvas and white analytical surfaces.
- Deep navy navigation, Bundesliga-red active state and red section accents.
- Consistent page headers with category labels, clear titles and explanatory subtitles.
- Responsive KPI-card grid for headline metrics.
- Shared Plotly styling with white canvases, consistent typography, axes, hover labels and responsive sizing.
- Consistent table containers, filters, section headings, callouts and mobile breakpoints.
- The application entrypoint is hidden from navigation; users see the grouped competition, match intelligence, research and data sections.

## Page-level presentation improvements

- Executive Overview: adds an archive-level finding alongside scoring and outcome trends.
- Time Machine: adds a snapshot summary explaining the leader and points gap at the selected historical cutoff.
- Team Profile: adds a visual recent-form strip and improves chart hierarchy.
- Match Predictor: adds a focused home/away matchup header, probability cards, and a larger scoreline matrix.
- Title & Relegation Race: retains separate probability trajectories for title, top-four and relegation so incomparable scales are not overlaid.
- Home Advantage Lab: adds an evidence-led takeaway and keeps zero attendance separate from missing attendance.
- Model Report Card: presents baseline comparison as a clear interpretation rather than a generic status banner.
- Club Directory and Player Statistics: add concise data-backed insight summaries.

## Data and runtime scope

V7 does not change ETL, SQL definitions, source data, schemas, Elo calculations, calibration, simulations, Docker Compose, or PostgreSQL configuration. It only replaces the Streamlit presentation layer, dashboard validation source, and adds visual regression tests.

## Deployment

Run `INSTALL_DASHBOARD_V7_1.ps1` from a separate staging directory and target the existing project root. The installer backs up the existing presentation files, compiles the app, runs the project test suite and live dashboard page validation, then rebuilds and replaces only the dashboard container. The PostgreSQL container and named database volume are not reset.
