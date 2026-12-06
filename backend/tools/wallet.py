"""
wallet.py - Nakli (simulated) Servio Wallet.

Misaal: bachon ka gullak. Har naye user ke gullak mein PKR 20,000 (nakli) hote hain.
IMPORTANT: wallet_charge ko LLM kabhi seedha nahi bula sakta. Yeh sirf
confirm.py se chalta hai, jab user ne "Haan, confirm" dabaya ho aur spend limit check ho chuki ho.
"""
from backend import config
from backend.core import db


def get_balance(user_id: str) -> dict:
    row = db.query_one("SELECT balance FROM wallets WHERE user_id = ?", (user_id,))
    if not row:
        db.execute("INSERT INTO wallets (user_id, balance) VALUES (?, ?)", (user_id, config.STARTING_WALLET_PKR))
        return {"balance_pkr": config.STARTING_WALLET_PKR}
    return {"balance_pkr": row["balance"]}


def wallet_charge(user_id: str, session_id: str, amount: int, booking_id: str = "") -> dict:
    """Paise kaatna. Balance kam ho to mana."""
    amount = int(amount)
    # "balance >= amount" waali shart UPDATE ke andar hai: balance kabhi minus mein nahi jayega
    changed = db.execute("UPDATE wallets SET balance = balance - ? WHERE user_id = ? AND balance >= ?",
                         (amount, user_id, amount))
    if changed == 0:
        return {"ok": False, "error": "Not enough balance in the wallet."}
    db.execute("INSERT INTO wallet_tx (id, user_id, session_id, booking_id, amount, type, created_at) "
               "VALUES (?,?,?,?,?,?,?)",
               (db.new_id("TX-"), user_id, session_id, booking_id, -amount, "charge", config.now_iso()))
    return {"ok": True, "charged_pkr": amount, **get_balance(user_id)}


def wallet_refund(user_id: str, session_id: str, amount: int, booking_id: str = "") -> dict:
    amount = int(amount)
    if amount <= 0:
        return {"ok": True, "refunded_pkr": 0, **get_balance(user_id)}
    db.execute("UPDATE wallets SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
    db.execute("INSERT INTO wallet_tx (id, user_id, session_id, booking_id, amount, type, created_at) "
               "VALUES (?,?,?,?,?,?,?)",
               (db.new_id("TX-"), user_id, session_id, booking_id, amount, "refund", config.now_iso()))
    return {"ok": True, "refunded_pkr": amount, **get_balance(user_id)}
