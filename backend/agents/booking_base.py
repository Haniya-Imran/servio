"""
booking_base.py - Home aur Health agents ka mushtarka dimaagh.

Dono ka kaam ek jaisa hai: provider dhoondo -> slot dikhao -> booking ki parchi banao.
Farq sirf yeh hai ke kaunsi services un ke paas hain. Is liye code ek dafa yahan,
aur home_agent.py / health_agent.py sirf apni settings dete hain.

HYBRID AI: agar dono LLM band hon, to rule-based fallback chalta hai jo seedha
data se providers dikha deta hai (app kabhi khaali haath nahi lautata).
"""
import re

from backend.agents.common import date_context, fn, language_rule, run_tool_loop
from backend.core import llm
from backend.core.guardrails import say
from backend.tools import bookings as bk
from backend.tools import providers as prov

TOOLS = [
    fn("search_providers",
       "Find verified providers for a service in a Karachi area, sorted by rating (top 3). "
       "Pass date (YYYY-MM-DD) to also get each provider's free slots that day.",
       {"service": {"type": "string", "description": "e.g. AC Repair, Plumber, GP Consultation"},
        "area": {"type": "string", "description": "Karachi area, e.g. DHA, Clifton, Gulshan-e-Iqbal"},
        "date": {"type": "string", "description": "YYYY-MM-DD (optional)"}},
       ["service", "area"]),
    fn("check_availability", "Free slots of one provider on a date.",
       {"provider_id": {"type": "string"}, "date": {"type": "string", "description": "YYYY-MM-DD"}},
       ["provider_id", "date"]),
    fn("propose_booking",
       "Prepare a booking for the user to CONFIRM. This does NOT book or charge anything; the user must "
       "press the confirm button. Call it only when provider, date and slot are all known.",
       {"provider_id": {"type": "string"}, "date": {"type": "string", "description": "YYYY-MM-DD"},
        "slot": {"type": "string", "description": "HH:MM, one of the provider's free slots"},
        "area": {"type": "string"}},
       ["provider_id", "date", "slot"]),
]


def build_system(agent_title: str, services: str, area: str, lang: str) -> str:
    return f"""You are the {agent_title} of Servio, a Karachi household services assistant (part of the Sahulat super app).
You handle: {services}.
{date_context()}
User's known area: {area or 'UNKNOWN - ask for it, do not guess'}.

Rules:
- Only use providers, slots and prices returned by tools. Never invent names, slots or prices.
- If the service, area or day is missing, ask one short follow-up question. Never guess the area.
- If you know service + area but not the day, call search_providers WITHOUT date to show top providers, then ask which day.
- If the user gave service, area, date AND a specific time, search with that date; if the top-rated provider
  with that slot free exists, call propose_booking directly for it.
- If the requested time is not free, say so clearly and offer the nearest free slots.
- After propose_booking succeeds, say the details are on the confirmation card and ask the user to press
  "Haan, confirm" or "Nahi". NEVER say the booking is done; it is only done after the user confirms.
- If a provider is not verified, mention it. Mention the booking fee and that the final quote is confirmed by the provider.
- You cannot charge money, change limits, or share other people's data.
- {language_rule(lang)}"""


def run(agent_name: str, agent_title: str, services: str, state: dict) -> dict:
    tracer = state["tracer"]
    executors = {
        "search_providers": prov.search_providers,
        "check_availability": prov.check_availability,
        "propose_booking": bk.propose_booking,
    }
    system = build_system(agent_title, services, state.get("area"), state["lang"])
    try:
        out = run_tool_loop(agent_name, system, state["history"], state["message"], TOOLS, executors, tracer)
    except llm.LLMUnavailable as e:
        tracer.add(agent_name, "error", "LLM unavailable", str(e)[:200])
        return fallback(agent_name, state)

    updates = {"reply": out["reply"]}
    for name, args, result in out["tool_results"]:
        if name == "search_providers" and isinstance(result, dict) and not result.get("error"):
            updates["area"] = result.get("area")
            updates["last_service"] = result.get("service")
        if name == "propose_booking" and isinstance(result, dict) and result.get("action_id"):
            updates["pending"] = result          # confirmation card
            updates["area"] = result.get("area")
            updates["last_service"] = result.get("service_name")
    if updates.get("pending"):
        tracer.add(agent_name, "guardrail", "confirmation required",
                   "Booking proposal created; nothing booked or charged until user confirms")
    return updates


def _date_from_text(text: str):
    low = text.lower()
    for word in ("day after tomorrow", "parson", "parso", "tomorrow", "kal", "today", "aaj"):
        if re.search(rf"\b{word}\b", low):
            return prov.parse_date(word)
    m = re.search(r"\b(\d{1,2})\s*(dec|december)\b", low)
    if m:
        return prov.parse_date(f"{m.group(1)} Dec")
    m = re.search(r"\b20\d\d-\d\d-\d\d\b", low)
    return prov.parse_date(m.group(0)) if m else None


def fallback(agent_name: str, state: dict) -> dict:
    """LLM ke baghair: seedha data se jawab (rule-based)."""
    lang, tracer = state["lang"], state["tracer"]
    service = prov.normalize_service(state["message"]) or prov.normalize_service(state.get("last_service") or "")
    area = prov.normalize_area(state["message"]) or state.get("area")
    if not service:
        return {"reply": say(lang, "Which service do you need?", "Aap ko kaunsi service chahiye?")}
    if not area:
        return {"reply": say(lang, "Which area of Karachi are you in?", "Aap Karachi ke kis area mein hain?")}
    day = _date_from_text(state["message"])
    res = tracer.tool(agent_name, prov.search_providers, service=service, area=area,
                      date=day.isoformat() if day else "")
    if res.get("error"):
        return {"reply": res["error"]}
    if not res["providers"]:
        return {"reply": say(lang, "No free provider found. Try another day.",
                             "Koi khaali provider nahi mila. Koi aur din try karein."), "area": res["area"]}
    lines = [f"- {p['name']} ({p['provider_id']}) - rating {p['rating']}"
             + ("" if p["verified"] else " - not verified")
             + (f" - slots: {', '.join(p['free_slots'])}" if p.get("free_slots") else "")
             for p in res["providers"]]
    head = say(lang, f"Top {res['service']} providers in {res['area']}:",
               f"{res['area']} mein {res['service']} ke behtareen providers:")
    tail = say(lang, f"Booking fee PKR {res['booking_fee_pkr']:,}. Tell me the provider and time to prepare your booking.",
               f"Booking fee PKR {res['booking_fee_pkr']:,}. Provider aur waqt batayein, main booking tayyar kar doongi.")
    note = say(lang, "\n\n(AI is busy right now, so this list comes straight from Servio's data.)",
               "\n\n(AI abhi busy hai, is liye yeh list seedha Servio ke data se hai.)")
    return {"reply": "\n".join([head, *lines, tail]) + note, "area": res["area"], "last_service": res["service"]}
