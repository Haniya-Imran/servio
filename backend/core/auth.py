"""
auth.py - Login / Signup.

Misaal: building ka gate pass. Signup = pass banwana, Login = pass dikhana.
Har request ke saath "token" (pass) aata hai, jis se pata chalta hai ke yeh kaun hai,
taake har user ko SIRF apni history aur bookings dikhein.

- Password kabhi seedha save nahi hota: PBKDF2 hash + salt (bank wala tareeqa).
- Token = user_id + expiry + HMAC signature. Koi token badle to signature match nahi hoga.
"""
import base64
import hashlib
import hmac
import re
import secrets
import time

from backend import config
from backend.core import db

EMAIL_OK = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class AuthError(Exception):
    pass


def _hash_password(password: str, salt: str) -> str:
    raw = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200_000)
    return raw.hex()


def signup(name: str, email: str, password: str) -> dict:
    name = (name or "").strip()
    email = (email or "").strip().lower()
    if len(name) < 2:
        raise AuthError("Name must be at least 2 characters.")
    if not EMAIL_OK.match(email):
        raise AuthError("Please enter a valid email address.")
    if len(password or "") < 6:
        raise AuthError("Password must be at least 6 characters.")
    if db.query_one("SELECT id FROM users WHERE email = ?", (email,)):
        raise AuthError("An account with this email already exists. Please sign in.")

    user_id = db.new_id("U-")
    salt = secrets.token_hex(16)
    db.execute(
        "INSERT INTO users (id, name, email, password_hash, salt, created_at) VALUES (?,?,?,?,?,?)",
        (user_id, name, email, _hash_password(password, salt), salt, config.now_iso()),
    )
    # Naye user ko nakli wallet milta hai
    db.execute("INSERT INTO wallets (user_id, balance) VALUES (?, ?)",
               (user_id, config.STARTING_WALLET_PKR))
    return {"user_id": user_id, "name": name, "role": "user", "token": make_token(user_id)}


def login(email: str, password: str) -> dict:
    email = (email or "").strip().lower()
    user = db.query_one("SELECT * FROM users WHERE email = ?", (email,))
    if not user or not hmac.compare_digest(user["password_hash"], _hash_password(password or "", user["salt"])):
        raise AuthError("Incorrect email or password.")
    return {"user_id": user["id"], "name": user["name"], "role": user.get("role") or "user", "token": make_token(user["id"])}


def _sign(payload: str) -> str:
    sig = hmac.new(config.SECRET_KEY.encode(), payload.encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(sig).decode().rstrip("=")


def make_token(user_id: str) -> str:
    expires = int(time.time()) + config.TOKEN_DAYS * 86400
    payload = f"{user_id}.{expires}"
    return f"{payload}.{_sign(payload)}"


def verify_token(token: str) -> dict:
    """Token sahi ho to user wapas, warna AuthError."""
    try:
        user_id, expires, sig = (token or "").split(".")
    except ValueError:
        raise AuthError("Please sign in again.")
    if not hmac.compare_digest(sig, _sign(f"{user_id}.{expires}")):
        raise AuthError("Please sign in again.")
    if int(expires) < time.time():
        raise AuthError("Your session has expired. Please sign in again.")
    user = db.query_one("SELECT id, name, email, role FROM users WHERE id = ?", (user_id,))
    if not user:
        raise AuthError("Account not found. Please sign in again.")
    return user


def set_developer(user_id: str, code: str, enable: bool = True) -> str:
    """Developer view on/off. On karne ke liye sahi access code chahiye."""
    if enable:
        if not config.DEV_ACCESS_CODE or not hmac.compare_digest((code or "").strip(), config.DEV_ACCESS_CODE):
            raise AuthError("Invalid access code.")
        db.execute("UPDATE users SET role = 'developer' WHERE id = ?", (user_id,))
        return "developer"
    db.execute("UPDATE users SET role = 'user' WHERE id = ?", (user_id,))
    return "user"
