"""Central project configuration."""
from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy.engine import URL

ROOT = Path(__file__).resolve().parents[1]
# Load the project-local file deterministically; it is never committed.
load_dotenv(ROOT / ".env", override=True)

DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
REPORTS_DIR = ROOT / "reports"

_database_url = os.getenv("DATABASE_URL")
_postgres_password = os.getenv("POSTGRES_PASSWORD")
if _postgres_password is not None:
    # URL.create safely quotes @, :, #, / and other reserved characters in passwords.
    DATABASE_URL = URL.create(
        drivername="postgresql+psycopg2",
        username=os.getenv("POSTGRES_USER", "analyst"),
        password=_postgres_password,
        host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        database=os.getenv("POSTGRES_DB", "capstone"),
    )
else:
    DATABASE_URL = _database_url or "postgresql+psycopg2://analyst:change_me@127.0.0.1:5432/capstone"
API_BASE_URL = os.getenv("OPENLIGADB_BASE_URL", "https://api.openligadb.de").rstrip("/")
API_USER_AGENT = os.getenv(
    "OPENLIGADB_USER_AGENT",
    "BundesligaMatchIntelligence/1.0 (+https://github.com/your-account/bundesliga-match-intelligence; contact: replace-me@example.com)",
)
# OpenLigaDB does not currently impose a fixed daily/API quota. Keep the assignment's
# minimum request spacing; live requests are separately paced per league per fair-use terms.
API_MIN_INTERVAL_SECONDS = max(1.0, float(os.getenv("API_MIN_INTERVAL_SECONDS", "1.0")))
# Optional live polls are paced per league; keep within the provider's 30–60 second guidance.
API_LIVE_INTERVAL_SECONDS = max(30.0, float(os.getenv("API_LIVE_INTERVAL_SECONDS", "45")))
API_MAX_RETRIES = int(os.getenv("API_MAX_RETRIES", "4"))
API_TIMEOUT_SECONDS = int(os.getenv("API_TIMEOUT_SECONDS", "30"))

LEAGUES = {
    "bl1": {"name": "1. Bundesliga", "tier": 1},
    "bl2": {"name": "2. Bundesliga", "tier": 2},
}
SEASONS = range(2010, 2026)  # start year: 2010 => 2010/11
TRAIN_START = 2010
TRAIN_END = 2018
TEST_START = 2019
TEST_END = 2025
DEFAULT_SIMULATIONS = 10_000

for directory in (RAW_DIR, PROCESSED_DIR, REPORTS_DIR / "charts", REPORTS_DIR / "tables", REPORTS_DIR / "insights"):
    directory.mkdir(parents=True, exist_ok=True)
