"""
config.py - Servio ki saari settings ek jagah.

Misaal: ghar ka "switch board". Har setting (API keys, database, limits)
yahin se on/off hoti hai, taake code mein jagah jagah dhoondna na pare.
"""
import os
from datetime import datetime, timedelta, timezone, date
from pathlib import Path

# .env file se keys parhna (sirf laptop par; Vercel par keys dashboard mein hoti hain)
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

BASE_DIR = Path(__file__).resolve().parent          # backend/ folder
DATA_DIR = BASE_DIR / "data"                         # Data Pack files
PROJECT_DIR = BASE_DIR.parent                        # servio/ folder

# Vercel par sirf /tmp folder mein likh sakte hain
ON_VERCEL = bool(os.getenv("VERCEL"))
WRITE_DIR = Path("/tmp") if ON_VERCEL else PROJECT_DIR

# ---- LLM keys (dono rakhte hain: Groq pehle, busy ho to Gemini) ----
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
# Comma se kai models de sakte hain: pehla na chale (busy / band) to agla
GROQ_MODELS = [m.strip() for m in os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile,openai/gpt-oss-120b").split(",") if m.strip()]
GEMINI_MODELS = [m.strip() for m in os.getenv(
    "GEMINI_MODEL", "gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-3.8-flash,gemini-2.5-flash").split(",") if m.strip()]
LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "20"))

# ---- Database ----
# DATABASE_URL ho (Neon Postgres) to woh, warna laptop par SQLite file
DATABASE_URL = os.getenv("DATABASE_URL", "") or os.getenv("POSTGRES_URL", "")
SQLITE_PATH = os.getenv("SQLITE_PATH", str(WRITE_DIR / "servio.db"))

# ---- Login token ka secret (Vercel par apna lamba random secret rakhein) ----
SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-me")
TOKEN_DAYS = 7

# ---- Developer view: Agent Activity sirf un users ko jo yeh code daalein (judges/developers) ----
DEV_ACCESS_CODE = os.getenv("DEV_ACCESS_CODE", "")

# ---- Guardrails ----
SPEND_LIMIT_PKR = int(os.getenv("SPEND_LIMIT_PKR", "15000"))   # ek chat session ki hadd
STARTING_WALLET_PKR = int(os.getenv("STARTING_WALLET_PKR", "20000"))  # nakli wallet

# ---- Logs ----
LOG_DIR = WRITE_DIR / "logs"

# ---- "Aaj" ki date (Pakistan time, UTC+5, koi daylight saving nahi) ----
PK_TZ = timezone(timedelta(hours=5))


def today() -> date:
    """Aaj ki date. APP_TODAY env se demo ke liye fix bhi kar sakte hain (jaise 2026-12-06)."""
    fixed = os.getenv("APP_TODAY")
    if fixed:
        return date.fromisoformat(fixed)
    return datetime.now(PK_TZ).date()


def now_iso() -> str:
    return datetime.now(PK_TZ).strftime("%Y-%m-%d %H:%M:%S")
