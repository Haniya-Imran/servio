"""
memory.py - Yaaddasht.

Misaal: achha dukandaar jo yaad rakhta hai "aap DHA mein rehti hain".
- Short-term: is chat (session) ka area, zubaan, pichli service + aakhri baatein.
- Long-term: database (sessions, messages, bookings) - app band ho kar khule to bhi wapas.
Har cheez user_id ke saath judi hai: koi user doosre ki chat nahi dekh sakta.
"""
import json
import time

from backend import config
from backend.core import db


def create_session(user_id: str, title: str = "New chat") -> dict:
    sid = db.new_id("S-")
    now = config.now_iso()
    db.execute("INSERT INTO sessions (id, user_id, title, spent, created_at, updated_at) VALUES (?,?,?,?,?,?)",
               (sid, user_id, title, 0, now, now))
    return get_session(user_id, sid)


def get_session(user_id: str, session_id: str):
    """Session sirf usi user ko milega jis ka hai."""
    return db.query_one("SELECT * FROM sessions WHERE id = ? AND user_id = ?", (session_id, user_id))


def list_sessions(user_id: str) -> list:
    return db.query("SELECT id, title, area, spent, updated_at FROM sessions WHERE user_id = ? "
                    "ORDER BY updated_at DESC LIMIT 30", (user_id,))


def update_session(session_id: str, **fields):
    allowed = {"title", "area", "language", "last_service", "last_intent", "spent", "pending"}
    fields = {k: v for k, v in fields.items() if k in allowed}
    if not fields:
        return
    if "pending" in fields and fields["pending"] is not None and not isinstance(fields["pending"], str):
        fields["pending"] = json.dumps(fields["pending"])
    sets = ", ".join(f"{k} = ?" for k in fields) + ", updated_at = ?"
    db.execute(f"UPDATE sessions SET {sets} WHERE id = ?", (*fields.values(), config.now_iso(), session_id))


def get_pending(session: dict):
    try:
        return json.loads(session["pending"]) if session and session.get("pending") else None
    except (TypeError, json.JSONDecodeError):
        return None


def add_message(user_id: str, session_id: str, role: str, content: str):
    db.execute("INSERT INTO messages (id, session_id, user_id, role, content, seq, created_at) VALUES (?,?,?,?,?,?,?)",
               (db.new_id("M-"), session_id, user_id, role, content, time.time_ns(), config.now_iso()))


def recent_messages(user_id: str, session_id: str, limit: int = 8) -> list:
    rows = db.query("SELECT role, content, created_at FROM messages WHERE session_id = ? AND user_id = ? "
                    "ORDER BY seq DESC LIMIT ?", (session_id, user_id, limit))
    return list(reversed(rows))


def all_messages(user_id: str, session_id: str) -> list:
    return db.query("SELECT role, content, created_at FROM messages WHERE session_id = ? AND user_id = ? "
                    "ORDER BY seq", (session_id, user_id))


def delete_session(user_id: str, session_id: str) -> bool:
    """Chat history delete (sirf apni). Bookings mehfooz rehti hain."""
    if not get_session(user_id, session_id):
        return False
    db.execute("DELETE FROM messages WHERE session_id = ? AND user_id = ?", (session_id, user_id))
    db.execute("DELETE FROM traces WHERE session_id = ? AND user_id = ?", (session_id, user_id))
    db.execute("DELETE FROM sessions WHERE id = ? AND user_id = ?", (session_id, user_id))
    return True
