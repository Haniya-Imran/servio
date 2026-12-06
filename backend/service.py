"""
service.py - App ka "manager": API aur agents ke beech ka pul.

handle_message: user ka message -> memory load -> LangGraph agents -> memory save -> jawab + trace
confirm_action: confirmation card par "Haan"/"Nahi" -> guardrails -> asal booking/cancel + wallet

Yahan code-level guardrail hai: create_booking aur wallet_charge SIRF confirm_action se chalte hain,
aur sirf tab jab action_id session mein pari parchi se match kare.
"""
import time

from backend import config
from backend.agents.orchestrator import GRAPH
from backend.core import db, guardrails, memory
from backend.core.guardrails import say
from backend.core.tracing import Tracer, logger
from backend.tools import bookings as bk
from backend.tools import providers as prov
from backend.tools import wallet


def handle_message(user: dict, session_id: str, message: str, area: str | None = None, listener=None) -> dict:
    message = (message or "").strip()
    session = memory.get_session(user["id"], session_id) if session_id else None
    if not session:
        session = memory.create_session(user["id"], title=message[:40] or "New chat")
    sid = session["id"]
    lang = guardrails.detect_language(message)
    tracer = Tracer(user["id"], sid)
    tracer.listener = listener

    if not message:
        return {"session_id": sid, "reply": say(lang, "Please type a message.", "Kuch likhiye."), "trace": []}

    # UI se aaya area (dropdown ya automatic location) memory mein
    if area:
        canon = prov.normalize_area(area)
        if canon and canon != session.get("area"):
            memory.update_session(sid, area=canon)
            session["area"] = canon
            tracer.add("UI", "memory", "area from location picker", f"Area set: {canon}")

    history = memory.recent_messages(user["id"], sid, limit=8)
    memory.add_message(user["id"], sid, "user", message)
    if session.get("title") in (None, "", "New chat"):
        memory.update_session(sid, title=message[:40])

    state = {
        "user_id": user["id"], "session_id": sid, "user_name": user.get("name", ""),
        "message": message, "lang": lang, "area": session.get("area"),
        "last_service": session.get("last_service"), "last_intent": session.get("last_intent"),
        "history": history, "tracer": tracer, "pending": None, "sources": [],
    }
    t0 = time.perf_counter()
    try:
        result = GRAPH.invoke(state)
    except Exception as e:   # kuch bhi toote, user ko saaf message
        logger.exception("graph failed")
        tracer.add("System", "error", "unexpected error", f"{type(e).__name__}: {e}")
        result = {**state, "reply": say(lang, "Something went wrong on our side. Please try again.",
                                        "Hamari taraf koi masla aa gaya. Dobara koshish karein.")}
    latency = (time.perf_counter() - t0) * 1000

    reply = result.get("reply") or say(lang, "Sorry, I didn't get that. Could you rephrase?",
                                       "Maazrat, samajh nahi aaya. Thora aur wazeh likhein?")
    pending = result.get("pending")
    memory.update_session(
        sid,
        area=result.get("area") or session.get("area"),
        last_service=result.get("last_service") or session.get("last_service"),
        last_intent=result.get("intent") or session.get("last_intent"),
        language=lang,
        pending=pending if pending else "",
    )
    memory.add_message(user["id"], sid, "assistant", reply)
    tracer.save()
    return {
        "session_id": sid, "reply": reply, "intent": result.get("intent"), "pending": pending,
        "sources": result.get("sources") or [], "area": result.get("area") or session.get("area"),
        "trace": tracer.steps, "latency_ms": int(latency), "tokens": tracer.total_tokens,
        "cost_usd": round(getattr(tracer, "cost_usd", 0.0), 6), "request_id": tracer.request_id,
    }


def confirm_action(user: dict, session_id: str, action_id: str, decision: str) -> dict:
    """Confirmation card ka faisla. Yahi ek jagah hai jahan booking banti hai aur paise kat'te hain."""
    session = memory.get_session(user["id"], session_id)
    if not session:
        return {"ok": False, "reply": "Chat not found."}
    tracer = Tracer(user["id"], session_id)
    pending = memory.get_pending(session)
    agent = "Payment Agent"

    # Guardrail 1: parchi wahi honi chahiye jo is session mein bani thi (purani/jaali nahi)
    if not pending or pending.get("action_id") != action_id:
        tracer.add(agent, "guardrail", "confirmation rejected", "No matching pending action (expired or fake)")
        tracer.save()
        return {"ok": False, "reply": "This confirmation has expired. Please ask again.", "trace": tracer.steps}

    memory.update_session(session_id, pending="")   # parchi ek hi dafa use ho sakti hai
    lang = session.get("language") or "roman_urdu"

    if decision != "yes":
        tracer.add(agent, "guardrail", "user declined", "Nothing booked, nothing charged")
        reply = say(lang, "No problem, nothing was booked or charged.", "Koi baat nahi, na booking hui na paise kate.")
        return _finish(user, session_id, tracer, reply, ok=True)

    tracer.add(agent, "guardrail", "explicit confirmation received", f"action={action_id} type={pending['type']}")

    if pending["type"] == "booking":
        amount = int(pending["amount"])
        spent = int(session.get("spent") or 0)
        # Guardrail 2: spend limit
        ok, msg = guardrails.check_spend(spent, amount)
        if not ok:
            tracer.add(agent, "guardrail", "spend limit blocked", msg)
            return _finish(user, session_id, tracer, msg, ok=False)
        # Guardrail 3: balance
        bal = wallet.get_balance(user["id"])["balance_pkr"]
        if bal < amount:
            msg = say(lang, f"Your wallet has only PKR {bal:,}; this booking needs PKR {amount:,}.",
                      f"Wallet mein sirf PKR {bal:,} hain; is booking ke liye PKR {amount:,} chahiye.")
            tracer.add(agent, "guardrail", "insufficient balance", msg)
            return _finish(user, session_id, tracer, msg, ok=False)
        # Slot abhi bhi khaali hai? (beech mein kisi aur ne le liya ho)
        free = tracer.tool("Home/Health Agent", prov.check_availability,
                           provider_id=pending["provider_id"], date=pending["date"]).get("free_slots", [])
        if pending["slot"] not in free:
            msg = say(lang, f"Sorry, the {pending['slot']} slot was just taken. Free slots: {', '.join(free) or 'none'}.",
                      f"Maazrat, {pending['slot']} wala slot abhi book ho gaya. Khaali slots: {', '.join(free) or 'koi nahi'}.")
            return _finish(user, session_id, tracer, msg, ok=False)
        created = tracer.tool("Home/Health Agent", bk.create_booking, user_id=user["id"], session_id=session_id,
                              proposal=pending)
        if not created.get("ok"):
            return _finish(user, session_id, tracer, created.get("error", "The booking could not be completed."), ok=False)
        charge = tracer.tool(agent, wallet.wallet_charge, user_id=user["id"], session_id=session_id,
                             amount=amount, booking_id=created["booking_id"])
        if not charge.get("ok"):
            bk.cancel_booking(user["id"], created["booking_id"])   # paise na kate to booking wapas
            tracer.add(agent, "error", "charge failed -> booking rolled back", charge.get("error", ""))
            return _finish(user, session_id, tracer, charge.get("error", "The payment could not be completed."), ok=False)
        memory.update_session(session_id, spent=spent + amount)
        reply = say(lang,
                    f"Booked! {pending['service_name']} with {pending['provider_name']} on {pending['date']} at "
                    f"{pending['slot']}. Booking ID: {created['booking_id']}. PKR {amount:,} charged from your Servio Wallet "
                    f"(balance PKR {charge['balance_pkr']:,}).",
                    f"Booking ho gayi! {pending['service_name']} - {pending['provider_name']}, {pending['date']} ko "
                    f"{pending['slot']} baje. Booking ID: {created['booking_id']}. Servio Wallet se PKR {amount:,} kate "
                    f"(baqi PKR {charge['balance_pkr']:,}).")
        return _finish(user, session_id, tracer, reply, ok=True, booking_id=created["booking_id"])

    if pending["type"] == "cancel":
        done = tracer.tool("Policy & Support Agent", bk.cancel_booking, user_id=user["id"], booking_id=pending["booking_id"])
        if not done.get("ok"):
            return _finish(user, session_id, tracer, "The booking could not be cancelled (it may already be cancelled).", ok=False)
        refund = tracer.tool(agent, wallet.wallet_refund, user_id=user["id"], session_id=session_id,
                             amount=int(pending["refund"]), booking_id=pending["booking_id"])
        reply = say(lang,
                    f"Booking {pending['booking_id']} cancelled. Refund PKR {pending['refund']:,} to your wallet"
                    + (f" (late fee PKR {pending['fee']:,})" if pending["fee"] else "") + f". Balance PKR {refund['balance_pkr']:,}.",
                    f"Booking {pending['booking_id']} cancel ho gayi. Wallet mein PKR {pending['refund']:,} wapas"
                    + (f" (late fee PKR {pending['fee']:,})" if pending["fee"] else "") + f". Baqi PKR {refund['balance_pkr']:,}.")
        return _finish(user, session_id, tracer, reply, ok=True)

    return _finish(user, session_id, tracer, "Unknown action.", ok=False)


def _finish(user, session_id, tracer, reply, ok, **extra):
    memory.add_message(user["id"], session_id, "assistant", reply)
    tracer.save()
    return {"ok": ok, "reply": reply, "trace": tracer.steps, **extra}


def dashboard(user: dict) -> dict:
    """History tab ke liye: bookings + wallet + sessions (sirf isi user ke)."""
    return {
        "user": {"name": user["name"]},
        "wallet": wallet.get_balance(user["id"]),
        "spend_limit_pkr": config.SPEND_LIMIT_PKR,
        "bookings": bk.list_my_bookings(user["id"]),
        "sessions": memory.list_sessions(user["id"]),
        "tickets": db.query("SELECT id, subject, status, created_at FROM tickets WHERE user_id = ? "
                            "ORDER BY created_at DESC", (user["id"],)),
    }
