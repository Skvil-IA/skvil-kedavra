"""Application configuration."""

import os
from pathlib import Path

# Paths
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "skvil-kedavra.db"

# App
APP_VERSION = "0.3.0"
APP_TITLE = "Skvil API"

# Admin secret for key generation (required in production)
ADMIN_SECRET = os.environ.get("SKVIL_KEDAVRA_ADMIN_SECRET")

# Crucible integration (optional — disabled if not set)
CRUCIBLE_URL = os.environ.get("CRUCIBLE_URL")  # e.g. https://crucible.skvil.com
CRUCIBLE_SECRET = os.environ.get("CRUCIBLE_SECRET")  # shared secret for kedavra↔crucible auth
# URL kedavra advertises to crucible as the callback destination
CRUCIBLE_CALLBACK_URL = os.environ.get("CRUCIBLE_CALLBACK_URL", "https://api.skvil.com/crucible/callback")

# Discord webhook for activity notifications (optional)
DISCORD_WEBHOOK = os.environ.get("DISCORD_WEBHOOK")

# Rate limits (per day, by tier) — TEMPORARILY DISABLED for external testing.
RATE_LIMITS = {
    "free": 999999,
    "premium": 999999,
    "platform": 999999,
}
