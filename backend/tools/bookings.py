"""
bookings.py - Booking banana, cancel karna, dhoondna.

Misaal: clinic ka appointment register.
- propose_booking / propose_cancel: sirf "parchi" (proposal) banate hain, asal booking NAHI.
  Parchi UI mein confirmation card ban kar dikhti hai.
- create_booking / cancel_booking: asal kaam. Yeh sirf confirm.py se chalte hain (Haan dabane par).
"""
import json
from datetime import datetime, timedelta

from backend import config
from backend.core import db
from backend.tools import providers as prov


def propose_booking(provider_id: str, date: str, slot: str, area: str = "") -> dict:
    """Booking ki parchi: sab check karo (provider, date, slot khaali hai?), magar book mat karo."""
    p = prov.provider_by_id(provider_id)
    if not p:
        return {"error": f"Provider {provider_id} not found."}
    day = prov.parse_date(date)
    if not day:
        return {"error": f"Could not understand the date '{date}'."}
    problem = prov.date_problem(day)
    if problem:
        return {"error": problem}
    slot = (slot or "").strip()[:5]
    if len(slot) == 4 and slot[1] == ":":
        slot = "0" + slot
    free = prov.check_availability(p["provider_id"], day.isoformat()).get("free_slots", [])
    if slot not in free:
        return {"error": f"The {slot} slot on {day.isoformat()} is not free.", "free_slots": free}
    svc = prov.load_services()[p["service_id"]]
    canon_area = prov.normalize_area(area) or ""
    if canon_area and canon_area not in p["areas"]:
        return {"error": f"{p['provider_name']} does not serve {canon_area}."}
    return {
        "type": "booking",
        "action_id": db.new_id("A-"),
        "provider_id": p["provider_id"], "provider_name": p["provider_name"],
        "verified": p["verified"], "rating": p["rating_avg"],
        "service_id": svc["service_id"], "service_name": svc["service_name"], "category": svc["category"],
        "area": canon_area or p["areas"][0], "date": day.isoformat(), "slot": slot,
        "amount": svc["min_price_pkr"],
        "price_note": f"Booking fee PKR {svc['min_price_pkr']:,}. The provider confirms the final quote before starting "
                      f"(range PKR {svc['min_price_pkr']:,}-{svc['max_price_pkr']:,}).",
    }


def create_booking(user_id: str, session_id: str, proposal: dict) -> dict:
    """ASAL booking (sirf confirm ke baad). Database ka unique index double booking rok deta hai."""
    booking_id = db.new_id("SV-")
    try:
        db.execute(
            "INSERT INTO bookings (id, user_id, session_id, provider_id, provider_name, service_id, service_name, "
            "category, area, date, slot, amount, status, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (booking_id, user_id, session_id, proposal["provider_id"], proposal["provider_name"],
             proposal["service_id"], proposal["service_name"], proposal["category"], proposal["area"],
             proposal["date"], proposal["slot"], int(proposal["amount"]), "Confirmed", config.now_iso()),
        )
    except Exception as e:
        if db.is_unique_violation(e):
            return {"ok": False, "error": "This slot was just booked by someone else."}
        raise
    return {"ok": True, "booking_id": booking_id}


def _hours_until(day: str, slot: str) -> float:
    start = datetime.fromisoformat(f"{day}T{slot}:00").replace(tzinfo=config.PK_TZ)
    return (start - datetime.now(config.PK_TZ)).total_seconds() / 3600


def propose_cancel(user_id: str, booking_id: str) -> dict:
    """Cancel ki parchi + policy ke mutabiq fee (2 ghante se kam = home services par PKR 200)."""
    b = db.query_one("SELECT * FROM bookings WHERE id = ? AND user_id = ?", ((booking_id or "").upper(), user_id))
    if not b:
        return {"error": f"Booking {booking_id} was not found in your account."}
    if b["status"] != "Confirmed":
        return {"error": f"Booking {b['id']} is already {b['status']}."}
    hours = _hours_until(b["date"], b["slot"])
    if hours < 0:
        return {"error": "This booking time has already passed, so it can't be cancelled. Please contact support."}
    fee = 200 if (hours < 2 and b["category"] == "Home Services") else 0
    return {
        "type": "cancel", "action_id": db.new_id("A-"), "booking_id": b["id"],
        "service_name": b["service_name"], "provider_name": b["provider_name"],
        "date": b["date"], "slot": b["slot"], "amount": b["amount"], "fee": fee,
        "refund": b["amount"] - fee,
        "policy": "Free cancellation up to 2 hours before the slot; late cancellation fee for home services is PKR 200.",
    }


def cancel_booking(user_id: str, booking_id: str) -> dict:
    """ASAL cancel (sirf confirm ke baad)."""
    changed = db.execute("UPDATE bookings SET status = 'Cancelled' WHERE id = ? AND user_id = ? AND status = 'Confirmed'",
                         (booking_id, user_id))
    return {"ok": changed == 1}


def lookup_booking(user_id: str, booking_id: str) -> dict:
    """Booking ka status + refund eligibility. Servio booking (SV-...) ya purani Sahulat booking (B......)."""
    bid = (booking_id or "").strip().upper()
    own = db.query_one("SELECT id, service_name, provider_name, area, date, slot, amount, status FROM bookings "
                       "WHERE id = ? AND user_id = ?", (bid, user_id))
    if own:
        return {"found": True, "source": "Servio", **own}
    for row in _lookup_table():
        if row["booking_id"] == bid:
            # Sirf booking ki maloomat; customer ki koi zaati maloomat nahi
            return {"found": True, "source": "Sahulat records", "booking_id": bid,
                    "service_name": row["service_name"], "area": row["area"],
                    "scheduled_for": row["scheduled_for"], "status": row["status"],
                    "quoted_price_pkr": row["quoted_price_pkr"], "refund_eligible": row["refund_eligible"]}
    return {"found": False, "booking_id": bid, "message": f"Booking {bid} was not found in our records."}


def list_my_bookings(user_id: str) -> list:
    return db.query("SELECT id, service_name, provider_name, area, date, slot, amount, status, created_at "
                    "FROM bookings WHERE user_id = ? ORDER BY created_at DESC", (user_id,))


_LOOKUP = None


def _lookup_table():
    global _LOOKUP
    if _LOOKUP is None:
        with open(config.DATA_DIR / "bookings_lookup.json", encoding="utf-8") as f:
            _LOOKUP = json.load(f)
    return _LOOKUP


def create_ticket(user_id: str, session_id: str, subject: str, message: str) -> dict:
    """Human handoff: complaint ka ticket. Insaan 9am-9pm mein contact karega."""
    from backend.core.pii import mask_text
    ticket_id = db.new_id("TK-")
    db.execute("INSERT INTO tickets (id, user_id, session_id, subject, message, status, created_at) "
               "VALUES (?,?,?,?,?,?,?)",
               (ticket_id, user_id, session_id, (subject or "Complaint")[:120], mask_text(message)[:1000],
                "Open", config.now_iso()))
    return {"ticket_id": ticket_id, "status": "Open",
            "message": "Human support (9am-9pm) will contact you about this ticket."}
