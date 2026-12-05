"""Global settings for BioPact.

Every module reads settings and secrets from here; never read os.environ elsewhere.
Secrets come from a local .env file (copy .env.example to .env and fill it in).
"""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")


def require(name: str) -> str:
    """Return a setting that must be present, with a clear error if it is missing."""
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"{name} is not set. Add it to .env (see .env.example).")
    return value


# --- Server ---------------------------------------------------------------
HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("PORT", "8000"))
APP_DIR = ROOT / "app"  # HTML + JavaScript served by FastAPI
DEMO_MODE = os.getenv("DEMO_MODE", "false").lower() == "true"

# --- Database (SQLite) ----------------------------------------------------
# One database file for the whole app (Jay's decision, 2026-12-05). The logical stores
# (goal_DB, bioprofiles_DB, pacts_DB, coupons_DB) are groups of tables inside it; each
# module prefixes its table names. The per-store variables stay so tests can split them.
DB_DIR = ROOT / "DB" / "data"
DB_PATH = Path(os.getenv("DB_PATH", DB_DIR / "biopact.db"))
GOAL_DB_PATH = Path(os.getenv("GOAL_DB_PATH", DB_PATH))
BIOPROFILES_DB_PATH = Path(os.getenv("BIOPROFILES_DB_PATH", DB_PATH))
PACTS_DB_PATH = Path(os.getenv("PACTS_DB_PATH", DB_PATH))
COUPONS_DB_PATH = Path(os.getenv("COUPONS_DB_PATH", DB_PATH))

# --- SensorBio --------------------------------------------------------------
# The API accepts HTTP/2 only: create clients with httpx.Client(http2=True).
SENSORBIO_API_BASE = os.getenv("SENSORBIO_API_BASE", "https://api.sensorbio.com")
SENSORBIO_AUTH_BASE = os.getenv("SENSORBIO_AUTH_BASE", "https://auth.sensorbio.com")
SENSORBIO_ORG_API_KEY = os.getenv("SENSORBIO_ORG_API_KEY")  # header: Authorization: APIKey <key>
SENSORBIO_SDK_KEY = os.getenv("SENSORBIO_SDK_KEY")  # only for minting mobile SDK tokens
SENSORBIO_OAUTH_CLIENT_ID = os.getenv("SENSORBIO_OAUTH_CLIENT_ID")  # optional "Sign in with SensorBio"
SENSORBIO_OAUTH_CLIENT_SECRET = os.getenv("SENSORBIO_OAUTH_CLIENT_SECRET")
SENSORBIO_OAUTH_REDIRECT_URI = os.getenv("SENSORBIO_OAUTH_REDIRECT_URI", f"http://{HOST}:{PORT}/auth/callback")
SENSORBIO_MIN_REQUEST_INTERVAL_S = 0.4  # pace calls like the official MCP client
SYNC_DAYS_BACK = int(os.getenv("SYNC_DAYS_BACK", "14"))
TIMEZONE = os.getenv("TIMEZONE", "America/Chicago")  # one timezone for day boundaries

# --- Claude API -------------------------------------------------------------
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-opus-5-5")  # goal compiler, debrief
CLAUDE_FAST_MODEL = os.getenv("CLAUDE_FAST_MODEL", "claude-haiku-5-5")  # cheap saved-goal matching
