"""Project introduction, reproducibility guide and launch instructions."""
from __future__ import annotations

import html

import streamlit as st

from app_pages.common import page_header, section_heading
from app_pages.sidebar_tabs import capture_tab_selection


HOME_CSS = """
<style>
.bmi-intro-hero{position:relative;overflow:hidden;background:linear-gradient(118deg,#091a2d 0%,#173653 58%,#1b514c 100%);border-radius:18px;padding:1.55rem 1.7rem;margin:.2rem 0 1rem;color:#fff;box-shadow:0 10px 28px rgba(12,31,51,.12)}
.bmi-intro-hero:after{content:"";position:absolute;right:-75px;top:-145px;width:340px;height:340px;border:34px solid rgba(255,255,255,.055);border-radius:50%;pointer-events:none}
.bmi-intro-kicker{font-size:.64rem;letter-spacing:.2em;text-transform:uppercase;color:#c1d1df;font-weight:900}
.bmi-intro-title{color:#fff;font-size:2.05rem;font-weight:950;letter-spacing:-.045em;line-height:1.08;margin:.38rem 0 .55rem}
.bmi-intro-copy{max-width:930px;color:#d0dce6;font-size:.91rem;line-height:1.62}
.bmi-intro-tags{display:flex;flex-wrap:wrap;gap:.42rem;margin-top:1rem}
.bmi-intro-tag{border:1px solid rgba(255,255,255,.22);border-radius:7px;padding:.34rem .58rem;color:#fff;font-size:.65rem;font-weight:850;letter-spacing:.045em}
.bmi-intro-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:.65rem;margin:.6rem 0 1.1rem}
.bmi-intro-card{background:#fff;border:1px solid #e1e7ef;border-radius:12px;padding:.82rem .9rem;box-shadow:0 3px 11px rgba(20,36,58,.035);height:100%}
.bmi-intro-card-kicker{font-size:.61rem;letter-spacing:.12em;color:#d71920;font-weight:900;text-transform:uppercase}
.bmi-intro-card-title{font-size:.9rem;color:#172b43;font-weight:920;margin:.34rem 0 .22rem}
.bmi-intro-card-copy{font-size:.72rem;color:#748195;line-height:1.5}
/* Whole workspace tile is the interactive surface; the native Streamlit button
   is an invisible, keyboard-accessible click layer covering the complete card. */
.bmi-workspace-card{position:relative;display:flex;flex-direction:column;justify-content:flex-start;box-sizing:border-box;min-height:166px;height:100%;padding:1rem 1rem 1.1rem;background:linear-gradient(160deg,#fff 0%,#fbfcfe 100%);border:1px solid #dce4ee;border-radius:14px;box-shadow:0 4px 12px rgba(18,38,61,.055);transition:transform .18s ease,box-shadow .18s ease,border-color .18s ease,background .18s ease;cursor:pointer;overflow:hidden}
.bmi-workspace-card:before{content:"";position:absolute;left:0;top:0;bottom:0;width:4px;background:#d71920;transform:scaleY(.18);transform-origin:center;opacity:.75;transition:transform .18s ease,opacity .18s ease}
.bmi-workspace-card-kicker{font-size:.61rem;letter-spacing:.14em;color:#d71920;font-weight:950;text-transform:uppercase}
.bmi-workspace-card-title{font-size:1rem;color:#142a43;font-weight:950;line-height:1.25;margin:.55rem 0 .4rem}
.bmi-workspace-card-copy{font-size:.74rem;color:#64748b;line-height:1.55;max-width:34ch}
.bmi-workspace-card-open{display:flex;align-items:center;justify-content:space-between;gap:.5rem;margin-top:auto;padding-top:.85rem;color:#52657b;font-size:.68rem;font-weight:850;letter-spacing:.06em;text-transform:uppercase}
.bmi-workspace-card-arrow{display:inline-flex;align-items:center;justify-content:center;width:27px;height:27px;border-radius:50%;background:#eef2f7;color:#243b55;font-size:1rem;transition:transform .18s ease,background .18s ease,color .18s ease}
.bmi-flow{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:.42rem;margin:.55rem 0 1rem;align-items:stretch}
.bmi-flow-step{background:#10263e;border:1px solid #233d59;border-radius:10px;padding:.75rem .65rem;color:#fff;min-height:104px;position:relative}
.bmi-flow-step .num{color:#ef6a70;font-size:.62rem;font-weight:950;letter-spacing:.12em}
.bmi-flow-step .name{font-size:.78rem;font-weight:900;margin:.32rem 0 .22rem}
.bmi-flow-step .desc{font-size:.65rem;line-height:1.42;color:#c3d0dc}
.bmi-flow-arrow{display:none}
.bmi-command{background:#0e2034;border:1px solid #263d56;border-radius:10px;overflow:hidden;margin:.35rem 0 .8rem}
.bmi-command-head{display:flex;justify-content:space-between;gap:.5rem;padding:.5rem .75rem;background:#172e48;color:#bdcbd8;font-size:.62rem;font-weight:900;letter-spacing:.11em;text-transform:uppercase}
.bmi-command-body{padding:.15rem .25rem}
.bmi-command-body pre{margin:0!important}
.bmi-note{background:#edf3f8;border-left:3px solid #d71920;padding:.68rem .85rem;border-radius:0 8px 8px 0;color:#40536a;font-size:.76rem;line-height:1.5;margin:.55rem 0 .9rem}
.bmi-structure{background:#0e2034;color:#dce6ef;border:1px solid #263d56;border-radius:12px;padding:1rem 1.1rem;font-size:.72rem;line-height:1.55;overflow-x:auto;white-space:pre}
.bmi-small{font-size:.72rem;color:#77869a;line-height:1.5}
@media(max-width:900px){.bmi-intro-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.bmi-flow{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:560px){.bmi-intro-title{font-size:1.55rem}.bmi-intro-grid{grid-template-columns:1fr}.bmi-flow{grid-template-columns:1fr}}
/* Streamlit containers keyed per tile give us a stable CSS scope. */
.st-key-home_v32_1_workspace_leadership,
.st-key-home_v32_1_workspace_competition,
.st-key-home_v32_1_workspace_forecasting,
.st-key-home_v32_1_workspace_squad,
.st-key-home_v32_1_workspace_research{position:relative!important;isolation:isolate;min-height:166px;overflow:visible}
.st-key-home_v32_1_workspace_leadership [data-testid="stButton"],
.st-key-home_v32_1_workspace_competition [data-testid="stButton"],
.st-key-home_v32_1_workspace_forecasting [data-testid="stButton"],
.st-key-home_v32_1_workspace_squad [data-testid="stButton"],
.st-key-home_v32_1_workspace_research [data-testid="stButton"]{position:absolute!important;inset:0!important;z-index:5;margin:0!important;padding:0!important;width:100%;height:100%}
.st-key-home_v32_1_workspace_leadership [data-testid="stButton"] button,
.st-key-home_v32_1_workspace_competition [data-testid="stButton"] button,
.st-key-home_v32_1_workspace_forecasting [data-testid="stButton"] button,
.st-key-home_v32_1_workspace_squad [data-testid="stButton"] button,
.st-key-home_v32_1_workspace_research [data-testid="stButton"] button{position:absolute!important;inset:0!important;width:100%!important;height:100%!important;min-height:100%!important;opacity:0!important;border:0!important;background:transparent!important;box-shadow:none!important;padding:0!important;cursor:pointer!important}
.st-key-home_v32_1_workspace_leadership:hover .bmi-workspace-card,
.st-key-home_v32_1_workspace_competition:hover .bmi-workspace-card,
.st-key-home_v32_1_workspace_forecasting:hover .bmi-workspace-card,
.st-key-home_v32_1_workspace_squad:hover .bmi-workspace-card,
.st-key-home_v32_1_workspace_research:hover .bmi-workspace-card{transform:translateY(-5px);border-color:#d71920;box-shadow:0 15px 30px rgba(15,35,57,.16);background:linear-gradient(160deg,#fff 0%,#f7fafd 100%)}
.st-key-home_v32_1_workspace_leadership:hover .bmi-workspace-card:before,
.st-key-home_v32_1_workspace_competition:hover .bmi-workspace-card:before,
.st-key-home_v32_1_workspace_forecasting:hover .bmi-workspace-card:before,
.st-key-home_v32_1_workspace_squad:hover .bmi-workspace-card:before,
.st-key-home_v32_1_workspace_research:hover .bmi-workspace-card:before{transform:scaleY(1);opacity:1}
.st-key-home_v32_1_workspace_leadership:hover .bmi-workspace-card-arrow,
.st-key-home_v32_1_workspace_competition:hover .bmi-workspace-card-arrow,
.st-key-home_v32_1_workspace_forecasting:hover .bmi-workspace-card-arrow,
.st-key-home_v32_1_workspace_squad:hover .bmi-workspace-card-arrow,
.st-key-home_v32_1_workspace_research:hover .bmi-workspace-card-arrow{transform:translate(3px,-3px);background:#d71920;color:#fff}
.st-key-home_v32_1_workspace_leadership:focus-within .bmi-workspace-card,
.st-key-home_v32_1_workspace_competition:focus-within .bmi-workspace-card,
.st-key-home_v32_1_workspace_forecasting:focus-within .bmi-workspace-card,
.st-key-home_v32_1_workspace_squad:focus-within .bmi-workspace-card,
.st-key-home_v32_1_workspace_research:focus-within .bmi-workspace-card{outline:3px solid rgba(215,25,32,.24);outline-offset:3px;border-color:#d71920}
@media(prefers-reduced-motion:reduce){.bmi-workspace-card,.bmi-workspace-card:before,.bmi-workspace-card-arrow{transition:none!important}}
</style>
"""

NAVIGATION_TARGETS = [
    ("LEADERSHIP", "📌  Executive Overview", "League-wide executive intelligence and competition health."),
    ("COMPETITION", "🏆  League Explorer", "Standings, club profiles, match explorer and fixtures."),
    ("FORECASTING", "🎯  Predictions & Scenarios", "Match probabilities and Monte Carlo season simulations."),
    ("SQUAD", "⚽  Players", "Player profiles, goal contributions and scoring trends."),
    ("RESEARCH", "📊  Research Workbench", "Model evaluation, data health and read-only SQL Lab."),
]


def _open_destination(label: str) -> None:
    st.session_state["bmi_main_navigation"] = label
    st.rerun()


def _command(title: str, code: str, note: str | None = None) -> None:
    st.markdown(
        f'<div class="bmi-command"><div class="bmi-command-head"><span>{html.escape(title)}</span>'
        '<span>POWERSHELL</span></div><div class="bmi-command-body">',
        unsafe_allow_html=True,
    )
    st.code(code, language="powershell", line_numbers=False)
    st.markdown("</div></div>", unsafe_allow_html=True)
    if note:
        st.markdown(f'<div class="bmi-small">{html.escape(note)}</div>', unsafe_allow_html=True)


page_header(
    "Home",
    "Project introduction, reproducibility guide and launch instructions.",
    "BUNDESLIGA MATCH INTELLIGENCE",
)
st.markdown(HOME_CSS, unsafe_allow_html=True)
st.markdown(
    '<div class="bmi-intro-hero">'
    '<div class="bmi-intro-kicker">END-TO-END FOOTBALL ANALYTICS ENGINEERING</div>'
    '<div class="bmi-intro-title">Bundesliga Match Intelligence</div>'
    '<div class="bmi-intro-copy">An end-to-end analytics platform for the Bundesliga and 2. Bundesliga. '
    'It turns match data into a reproducible PostgreSQL warehouse, transparent match forecasts, '
    'season simulations and an interactive intelligence workspace — from source extraction to decision-ready analysis.</div>'
    '<div class="bmi-intro-tags"><span class="bmi-intro-tag">PYTHON</span><span class="bmi-intro-tag">POSTGRESQL 16 + POSTGIS</span>'
    '<span class="bmi-intro-tag">DOCKER COMPOSE</span><span class="bmi-intro-tag">ELO + MONTE CARLO</span>'
    '<span class="bmi-intro-tag">STREAMLIT</span><span class="bmi-intro-tag">OPENLIGADB</span></div></div>',
    unsafe_allow_html=True,
)

st.markdown(
    '<div class="bmi-intro-grid">'
    '<div class="bmi-intro-card"><div class="bmi-intro-card-kicker">COMPETITIONS</div><div class="bmi-intro-card-title">1. Bundesliga + 2. Bundesliga</div><div class="bmi-intro-card-copy">Two German professional league competitions, with historical seasons and a separately updated current season.</div></div>'
    '<div class="bmi-intro-card"><div class="bmi-intro-card-kicker">DATA ENGINEERING</div><div class="bmi-intro-card-title">Cache-first ETL</div><div class="bmi-intro-card-copy">API extraction, raw-file persistence, parsing, relational storage, data-quality checks and analytical marts.</div></div>'
    '<div class="bmi-intro-card"><div class="bmi-intro-card-kicker">FORECASTING</div><div class="bmi-intro-card-title">Elo + 3-way probabilities</div><div class="bmi-intro-card-copy">Time-ordered ratings, home/draw/away probabilities, model evaluation and seeded season simulations.</div></div>'
    '<div class="bmi-intro-card"><div class="bmi-intro-card-kicker">DELIVERY</div><div class="bmi-intro-card-title">Docker + Streamlit</div><div class="bmi-intro-card-copy">A persistent PostgreSQL service, interactive dashboard and separate player-image collection worker.</div></div>'
    '</div>',
    unsafe_allow_html=True,
)

st.markdown("### Project guide")
st.caption("Use these tabs to understand the project, reproduce the environment, launch the services and locate the code.")
home_tab_labels = ["Project overview", "How to launch", "Pipeline & models", "Project structure", "Reproducibility"]
home_tabs = st.tabs(home_tab_labels, key="bmi_home_guide_tabs", on_change="rerun")
capture_tab_selection("bmi_home_guide_tabs", home_tab_labels)
overview_tab, launch_tab, architecture_tab, structure_tab, reproduce_tab = home_tabs

with overview_tab:
    section_heading("What the project does", "One workflow from public match data to an interactive football intelligence workspace.")
    col1, col2 = st.columns(2)
    with col1:
        st.markdown("""
**Competition and match intelligence**

- Reconstruct league tables and track club performance across seasons.
- Explore match results, fixtures, scoring events and home/away patterns.
- Compare clubs and inspect player goal-scoring contributions where source records exist.

**Research and governance**

- Run 18 analytical SQL exercises against the warehouse.
- Review source coverage, ETL runs and data-quality checks.
- Inspect model calibration, evaluation metrics and historical comparisons.
""")
    with col2:
        st.markdown("""
**Predictive analytics**

- Update team strength with a chronological Elo rating system.
- Convert pre-match rating differences into home/draw/away probabilities.
- Evaluate forecasts on later seasons to reduce future-result leakage.
- Simulate the remaining season to estimate title, top-four and bottom-three outcomes.

**Data boundary**

The platform is a sporting-performance project. Financial, commercial, wage, transfer-fee, injury and tracking data are not assumed to exist in the current warehouse.
""")
    st.markdown("### Open the live workspace")
    st.caption("The analytical dashboard remains available as separate workspace destinations.")
    action_cols = st.columns(5, gap="small")
    for column, (kicker, target, description) in zip(action_cols, NAVIGATION_TARGETS):
        with column:
            card_key = f"home_v32_1_workspace_{kicker.lower()}"
            title = target.split("  ", 1)[-1]
            with st.container(key=card_key):
                st.markdown(
                    f'<div class="bmi-workspace-card">'
                    f'<div class="bmi-workspace-card-kicker">{html.escape(kicker)}</div>'
                    f'<div class="bmi-workspace-card-title">{html.escape(title)}</div>'
                    f'<div class="bmi-workspace-card-copy">{html.escape(description)}</div>'
                    '<div class="bmi-workspace-card-open"><span>Open workspace</span>'
                    '<span class="bmi-workspace-card-arrow">↗</span></div></div>',
                    unsafe_allow_html=True,
                )
                # This transparent native button covers the entire visual card.
                # It preserves Streamlit session-state navigation and keyboard access.
                st.button(
                    f"Open {title} workspace",
                    key=f"home_v32_1_open_{kicker.lower()}",
                    use_container_width=True,
                    on_click=_open_destination,
                    args=(target,),
                )

with launch_tab:
    section_heading("Launch the platform", "Windows PowerShell · Docker Desktop · project root D:\\Bundesliga_Match_Intelligence")
    st.markdown("#### 1 · Prerequisites")
    st.markdown("- Windows 11 with Docker Desktop and its WSL 2 backend running.\n- Python 3.11 available as `py -3.11` (for local pipeline work and tests).\n- Docker Compose v2.\n- Project files available at `D:\\Bundesliga_Match_Intelligence`.")

    st.markdown("#### 2 · First-time environment setup")
    _command(
        "Create the Python environment",
        'Set-Location "D:\\Bundesliga_Match_Intelligence"\n'
        'py -3.11 -m venv .venv\n'
        '.\\.venv\\Scripts\\Activate.ps1\n'
        'python -m pip install --upgrade pip\n'
        'pip install -r requirements.txt',
    )
    _command(
        "Create and configure the environment file",
        'if (-not (Test-Path .env)) { Copy-Item .env.example .env }\n'
        'notepad .env',
        "Set a strong local POSTGRES_PASSWORD. Keep POSTGRES_PASSWORD and DATABASE_URL credentials aligned when both are present. Never commit .env or API keys.",
    )

    st.markdown("#### 3 · Start the Docker platform")
    _command(
        "Validate and start services",
        'docker compose config --quiet\n'
        'docker compose up -d --build\n'
        'docker compose ps',
    )
    st.success("Open the dashboard at http://localhost:8501")
    st.markdown("**Services started by Docker Compose**")
    services = st.columns(3)
    for column, name, detail in [
        (services[0], "db", "PostgreSQL 16 + PostGIS; persistent `pgdata` volume."),
        (services[1], "dashboard", "Streamlit application; browser UI on port 8501."),
        (services[2], "player-image-collector", "Separate scheduled image worker; optional API-Football credentials."),
    ]:
        with column:
            st.markdown(
                f'<div class="bmi-intro-card"><div class="bmi-intro-card-kicker">DOCKER SERVICE</div>'
                f'<div class="bmi-intro-card-title">{html.escape(name)}</div>'
                f'<div class="bmi-intro-card-copy">{html.escape(detail)}</div></div>',
                unsafe_allow_html=True,
            )

    st.markdown("#### 4 · Normal start and stop")
    _command("Start existing containers", "docker compose up -d\ndocker compose ps")
    _command("Stop containers without deleting the database", "docker compose down")
    st.warning("Do not use `docker compose down -v` unless you intentionally want to delete the persistent PostgreSQL volume and its data.")

    with st.expander("Run the Streamlit UI locally instead of in Docker"):
        st.code(
            'docker compose up -d db\n'
            '.\\.venv\\Scripts\\python.exe -m streamlit run app.py',
            language="powershell",
        )
        st.caption("For this option, the local Python process must connect to PostgreSQL through 127.0.0.1 and the published database port in your .env settings.")

with architecture_tab:
    section_heading("From source data to insight", "The dashboard reads the warehouse; ingestion and model work run as explicit pipeline jobs.")
    st.markdown(
        '<div class="bmi-flow">'
        '<div class="bmi-flow-step"><div class="num">01 · SOURCE</div><div class="name">OpenLigaDB</div><div class="desc">League, season, fixture, result and available goal-event data.</div></div>'
        '<div class="bmi-flow-step"><div class="num">02 · EXTRACT</div><div class="name">Cache-first collector</div><div class="desc">Request spacing, retry/backoff, raw JSON snapshots and request audit.</div></div>'
        '<div class="bmi-flow-step"><div class="num">03 · TRANSFORM</div><div class="name">Parser + validation</div><div class="desc">Normalize nested source records and check data contracts.</div></div>'
        '<div class="bmi-flow-step"><div class="num">04 · WAREHOUSE</div><div class="name">PostgreSQL</div><div class="desc">Dimensions, match/goal facts, Elo, predictions and analytical marts.</div></div>'
        '<div class="bmi-flow-step"><div class="num">05 · INSIGHT</div><div class="name">Models + dashboard</div><div class="desc">Evaluation, Monte Carlo simulations, reports and Streamlit views.</div></div>'
        '</div>',
        unsafe_allow_html=True,
    )
    st.markdown("#### Main analytical components")
    component_cols = st.columns(3)
    component_data = [
        ("Extraction & ETL", "`src/extract/` and `src/transform/`", "Fetches source data, caches responses, parses records and loads the warehouse through the pipeline."),
        ("Analytics & quality", "`src/analytics/` and `src/quality/`", "Builds standings/marts and checks source, fact, model and simulation consistency."),
        ("Forecasting", "`src/models/`", "Chronological Elo updates, three-way probabilities, evaluation and vectorized season simulation."),
        ("Dashboard", "`app.py`, `analysis_pages/`, `sections/`", "Routes users to the Home guide, executive overview and analytical workspaces."),
        ("SQL research", "`sql/` and SQL Lab", "Schema, indexes and analytical exercises; the in-app SQL Lab is read-only."),
        ("Image enrichment", "`scripts/` and `images/players/`", "Optional player portrait collection, identity cache, manifests and daily progress state."),
    ]
    for index, (title, path, detail) in enumerate(component_data):
        with component_cols[index % 3]:
            st.markdown(
                f'<div class="bmi-intro-card"><div class="bmi-intro-card-kicker">{html.escape(path)}</div>'
                f'<div class="bmi-intro-card-title">{html.escape(title)}</div><div class="bmi-intro-card-copy">{html.escape(detail)}</div></div>',
                unsafe_allow_html=True,
            )
    st.markdown("#### Model design")
    st.markdown("""
- **Elo ratings:** teams are processed in kickoff order; pre-match ratings are used to generate predictions before the result updates the rating.
- **Outcome probabilities:** a three-class softmax produces home-win, draw and away-win probabilities.
- **Evaluation:** model tuning uses 2010–2018 training seasons; final historical evaluation uses 2019–2025 test seasons.
- **Season outlook:** seeded Monte Carlo simulations (default 10,000 runs; seed 42) estimate expected points and title, top-four and bottom-three probabilities from a selected matchday snapshot.
- **No future leakage:** each historical prediction and simulation snapshot uses only information available at its cutoff.
""")
    st.info("The model is a transparent sporting baseline. Probabilities express uncertainty; they are not guarantees of match outcomes.")

with structure_tab:
    section_heading("Project structure", "A map of the main source, dashboard, data, test and output locations.")
    structure = r'''Bundesliga_Match_Intelligence/
├── app.py                         # Streamlit entry point and main navigation
├── analysis_pages/                # Home, Executive Overview and analytical pages
├── sections/                      # Workspace-level page composition and routing
├── app_pages/                     # Shared UI, query, match-centre and player helpers
├── src/
│   ├── extract/                    # OpenLigaDB API client, cache and collection
│   ├── transform/                  # JSON parsing, normalization and schemas
│   ├── database/                   # Connections, schema and transactional loading
│   ├── analytics/                  # Standings and analytical marts
│   ├── models/                     # Elo, evaluation and Monte Carlo simulation
│   └── quality/                    # Data-quality rules and validation
├── sql/
│   ├── 01_schema.sql               # Warehouse tables and relationships
│   ├── 02_indexes.sql              # Analytical indexes
│   └── 03_analysis_queries.sql     # SQL research exercises
├── scripts/                        # Backfills, exports, benchmarks and image worker
├── tests/                           # Unit, integration and dashboard regression tests
├── notebooks/                       # API exploration and analysis checkpoints
├── data/
│   ├── raw/                         # Ignored: cached source JSON / API cache
│   └── processed/                   # Ignored: request state and processing logs
├── images/players/                  # Player portraits, manifests and collector cache
├── reports/                         # Pipeline, model, quality and benchmark outputs
├── docs/                            # Runbooks, data dictionary and traceability
├── docker-compose.yml               # Database, dashboard and image-collector services
├── Dockerfile                       # Dashboard/worker container image
├── .env.example                     # Environment variable template
├── requirements.txt                 # Python dependency ranges
└── README.md                         # Full project documentation'''
    st.code(structure, language="text", line_numbers=False)
    st.markdown("**Important working directories**")
    for title, description in [
        ("data/raw/ and data/processed/", "Runtime data and API request state. These are local data assets, not source code."),
        ("reports/", "Latest pipeline summary, model configuration, quality results, benchmark output and exported evidence."),
        ("images/players/", "Verified player portrait files plus manifest, profile/squad caches and daily collector progress."),
        ("backups/", "Timestamped installer backups. Keep these separate from source-controlled code."),
    ]:
        st.markdown(f"- **{title}** {description}")

with reproduce_tab:
    section_heading("Reproducibility & validation", "Repeatable data, model and application runs — with provenance and safety boundaries.")
    st.markdown("#### Recommended clean setup sequence")
    _command(
        "A · Full initial collection and pipeline (new/empty project only)",
        '.\\.venv\\Scripts\\python.exe -m src.pipeline --mode full',
        "Runs the configured extraction/load/model workflow. It contacts OpenLigaDB for source data not already cached; do not run this as a normal dashboard startup step.",
    )
    _command(
        "B · Rebuild facts from existing raw files without API calls",
        '.\\.venv\\Scripts\\python.exe -m src.pipeline --mode full --from-raw --skip-model --skip-simulation',
        "Uses local data/raw snapshots only; skips model fitting and season simulation.",
    )
    _command(
        "C · Re-run models from facts already in PostgreSQL",
        '.\\.venv\\Scripts\\python.exe -m src.pipeline --models-only --simulations 10000 --seed 42',
        "No API extraction or raw reload; runs Elo, evaluation, simulations and analytical marts on existing PostgreSQL facts.",
    )
    _command(
        "D · Incrementally refresh active seasons",
        '.\\.venv\\Scripts\\python.exe -m src.pipeline --mode incremental',
        "Checks for provider changes and refreshes affected active-season data. Uses request caching and throttling.",
    )
    st.markdown("#### Validation commands")
    _command(
        "Run tests and check Python syntax",
        '.\\.venv\\Scripts\\python.exe -m pytest -q\n'
        '.\\.venv\\Scripts\\python.exe -m compileall src app_pages analysis_pages sections app.py',
    )
    _command("Validate services", "docker compose config --quiet\ndocker compose ps")
    st.markdown("#### Reproducibility controls")
    st.markdown("""
- **Fixed simulation seed:** pass `--seed 42` and an explicit `--simulations` count when comparing runs.
- **Time-based evaluation:** training and test periods are separated chronologically (2010–2018 and 2019–2025 in the current historical evaluation design).
- **Raw-data cache:** source responses are persisted so the warehouse can be rebuilt without another API download.
- **Model-only mode:** recompute model outputs from existing PostgreSQL facts without extraction or loading.
- **Audit trail:** inspect `reports/pipeline_latest.json`, `reports/model_config.json`, `data/processed/api_requests.jsonl`, and the `etl_run_log` / `dq_results` tables.
- **Data-quality transparency:** inspect quality warnings before interpreting model output; missing or inconsistent provider fields are not silently fabricated.
""")
    st.warning("The dependency file uses compatible version ranges rather than a fully pinned lockfile. For an exact local environment snapshot, run `python -m pip freeze > reports/environment_freeze.txt` and retain that file with the run evidence.")
    st.markdown("#### Data sources and runtime boundaries")
    st.markdown("""
- **OpenLigaDB:** primary source for league, fixture, match result, team and available goal-event records. The collector caches responses and applies request spacing/backoff.
- **API-Football:** optional supporting source for player-image profile searches. It is used by the separate `player-image-collector` service, not by the dashboard query path.
- **Dashboard:** reads the local PostgreSQL warehouse. Streamlit pages do not call OpenLigaDB directly.
- **Attribution:** retain OpenLigaDB provenance and review the provider's Open Database License 1.0 terms before redistributing a populated derivative database.
""")
    with st.expander("Useful operational commands"):
        st.code(
            'docker compose logs --tail 100 dashboard\n'
            'docker compose logs --tail 100 player-image-collector\n'
            'docker compose restart dashboard\n'
            'docker compose down',
            language="powershell",
        )
        st.caption("Avoid `docker compose down -v` unless deleting the persistent database volume is intentional.")

st.divider()
st.caption(
    "Project scope: sporting performance and reproducible football analytics. "
    "The dashboard only displays records and metrics that are present in the local warehouse; "
    "check the data-health and model-report sections before relying on analytical conclusions."
)
