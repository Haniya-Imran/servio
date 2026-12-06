"""
db.py - Database (permanent yaaddasht).

Misaal: school ka register. App band ho jaye to bhi register mein likha hua
mehfooz rehta hai. Laptop par SQLite (ek file), Vercel par Neon Postgres.
Dono ke liye ek hi code: hum SQL mein "?" likhte hain, Postgres ke liye
yeh khud "%s" mein badal jata hai.
"""
import sqlite3
import uuid
from contextlib import contextmanager

from backend import config

USE_POSTGRES = bool(config.DATABASE_URL)

if USE_POSTGRES:
    import psycopg
    from psycopg.rows import dict_row

SCHEMA = [
    # users: login/signup. Password kabhi seedha save nahi hota, sirf hash.
    """CREATE TABLE IF NOT EXISTS users (
        id TEXT PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL, salt TEXT NOT NULL, created_at TEXT NOT NULL)""",
    # wallets: har user ka nakli (simulated) wallet
    """CREATE TABLE IF NOT EXISTS wallets (
        user_id TEXT PRIMARY KEY, balance INTEGER NOT NULL)""",
    # sessions: ek chat = ek session. Memory (area, zubaan) aur us session ka kharcha yahan.
    """CREATE TABLE IF NOT EXISTS sessions (
        id TEXT PRIMARY KEY, user_id TEXT NOT NULL, title TEXT, area TEXT, language TEXT,
        last_service TEXT, last_intent TEXT, spent INTEGER NOT NULL DEFAULT 0, pending TEXT,
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""",
    # messages: chat ki baatein (memory ke liye)
    """CREATE TABLE IF NOT EXISTS messages (
        id TEXT PRIMARY KEY, session_id TEXT NOT NULL, user_id TEXT NOT NULL,
        role TEXT NOT NULL, content TEXT NOT NULL, seq BIGINT NOT NULL, created_at TEXT NOT NULL)""",
    # bookings: Servio ke andar bani bookings
    """CREATE TABLE IF NOT EXISTS bookings (
        id TEXT PRIMARY KEY, user_id TEXT NOT NULL, session_id TEXT,
        provider_id TEXT NOT NULL, provider_name TEXT, service_id TEXT, service_name TEXT,
        category TEXT, area TEXT, date TEXT NOT NULL, slot TEXT NOT NULL,
        amount INTEGER NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL)""",
    # Ek slot par sirf ek "Confirmed" booking (double booking database level par band)
    """CREATE UNIQUE INDEX IF NOT EXISTS one_booking_per_slot
        ON bookings (provider_id, date, slot) WHERE status = 'Confirmed'""",
    # wallet_tx: har charge/refund ka record
    """CREATE TABLE IF NOT EXISTS wallet_tx (
        id TEXT PRIMARY KEY, user_id TEXT NOT NULL, session_id TEXT, booking_id TEXT,
        amount INTEGER NOT NULL, type TEXT NOT NULL, created_at TEXT NOT NULL)""",
    # traces: har agent step / tool call ka record (PII masked)
    """CREATE TABLE IF NOT EXISTS traces (
        id TEXT PRIMARY KEY, user_id TEXT, session_id TEXT, request_id TEXT,
        step INTEGER, agent TEXT, kind TEXT, name TEXT, detail TEXT,
        ms INTEGER, tokens INTEGER, model TEXT, created_at TEXT NOT NULL)""",
    # tickets: complaint par human handoff
    """CREATE TABLE IF NOT EXISTS tickets (
        id TEXT PRIMARY KEY, user_id TEXT NOT NULL, session_id TEXT, subject TEXT,
        message TEXT, status TEXT NOT NULL, created_at TEXT NOT NULL)""",
]


def new_id(prefix: str = "") -> str:
    """Chhota unique ID, jaise SV-4F2A9C1B"""
    return f"{prefix}{uuid.uuid4().hex[:8].upper()}"


@contextmanager
def connect():
    """Database se connection kholna aur kaam ke baad band karna."""
    if USE_POSTGRES:
        conn = psycopg.connect(config.DATABASE_URL, row_factory=dict_row)
    else:
        conn = sqlite3.connect(config.SQLITE_PATH)
        conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _sql(sql: str) -> str:
    return sql.replace("?", "%s") if USE_POSTGRES else sql


def execute(sql: str, params: tuple = ()) -> int:
    """INSERT / UPDATE / DELETE. Kitni rows badlin, woh wapas."""
    with connect() as conn:
        cur = conn.execute(_sql(sql), params)
        return cur.rowcount


def query(sql: str, params: tuple = ()) -> list[dict]:
    """SELECT. Har row ek dictionary."""
    with connect() as conn:
        cur = conn.execute(_sql(sql), params)
        return [dict(r) for r in cur.fetchall()]


def query_one(sql: str, params: tuple = ()):
    rows = query(sql, params)
    return rows[0] if rows else None


def init_db():
    """Tables bana do agar pehle se nahi hain (app start hote hi chalta hai)."""
    if not USE_POSTGRES:
        config.WRITE_DIR.mkdir(parents=True, exist_ok=True)
    with connect() as conn:
        for stmt in SCHEMA:
            conn.execute(stmt)
    # Purani database mein "role" column na ho to add karo (developer view ke liye)
    try:
        with connect() as conn:
            conn.execute("ALTER TABLE users ADD COLUMN role TEXT DEFAULT 'user'")
    except Exception:
        pass  # column pehle se hai


def is_unique_violation(err: Exception) -> bool:
    """Kya error 'yeh slot pehle hi book hai' wala hai?"""
    text = str(err).lower()
    return "unique" in text or "duplicate key" in text
