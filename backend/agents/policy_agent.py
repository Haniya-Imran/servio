"""
policy_agent.py - Policy & Support Agent (rule book parhne wali baji).

- Policy sawal (refund, cancel, fee, payment fail, female provider, support hours):
  jawab SIRF sahulat_policies_faq.md se (retrieve_policy tool), source ke saath.
  Kuch na mile to "mujhe yakeen nahi" + human support. Khud se kuch nahi banata.
- Booking status / refund eligibility: lookup_booking.
- Cancel: propose_cancel (parchi) -> user confirm kare.
- Complaint: create_ticket (human handoff, bonus).
"""
from backend.agents.common import fn, language_rule, run_tool_loop
from backend.core import llm
from backend.core.guardrails import say
from backend.tools import bookings as bk
from backend.tools import policy as pol

TOOLS = [
    fn("retrieve_policy", "Search Servio/Sahulat policy FAQ. ALWAYS call this before answering any policy question.",
       {"question": {"type": "string"}}, ["question"]),
    fn("lookup_booking", "Get status and refund eligibility of a booking by its ID (e.g. SV-1A2B3C4D or B001995).",
       {"booking_id": {"type": "string"}}, ["booking_id"]),
    fn("propose_cancel", "Prepare cancellation of the user's own Servio booking (user must confirm on a card).",
       {"booking_id": {"type": "string"}}, ["booking_id"]),
    fn("create_ticket", "Create a complaint ticket for human support (provider no-show, overcharging, bad service).",
       {"subject": {"type": "string"}, "message": {"type": "string"}}, ["subject", "message"]),
]

SYSTEM = """You are the Policy & Support Agent of Servio (Karachi household services assistant, part of Sahulat).
Rules:
- For ANY policy question call retrieve_policy first and answer ONLY from the returned FAQ text.
  End with a line: "Source: sahulat_policies_faq.md - <section name>".
- If retrieve_policy finds nothing relevant, say you are not sure and suggest human support (9am-9pm). Never make up rules.
- For booking status / refund status, call lookup_booking. If not found, say clearly it was not found; do not guess.
- To cancel, call propose_cancel and tell the user to confirm on the card. Never say it is cancelled before confirmation.
- For complaints (provider did not come, overcharged, rude, damage) call create_ticket and share the ticket ID,
  and say human support (9am-9pm) will contact them. Urgent safety issues are escalated immediately.
- Never share other customers' personal data. Only the user's own bookings.
- {lang_rule}"""


def policy_agent(state: dict) -> dict:
    tracer, user_id, session_id = state["tracer"], state["user_id"], state["session_id"]

    # user_id yahan andar se lagta hai: LLM kisi aur user ka data maang hi nahi sakta
    def lookup_booking(booking_id: str):
        return bk.lookup_booking(user_id, booking_id)

    def propose_cancel(booking_id: str):
        return bk.propose_cancel(user_id, booking_id)

    def create_ticket(subject: str, message: str):
        return bk.create_ticket(user_id, session_id, subject, message)

    executors = {"retrieve_policy": pol.retrieve_policy, "lookup_booking": lookup_booking,
                 "propose_cancel": propose_cancel, "create_ticket": create_ticket}
    agent = "Policy & Support Agent"
    try:
        out = run_tool_loop(agent, SYSTEM.format(lang_rule=language_rule(state["lang"])),
                            state["history"], state["message"], TOOLS, executors, tracer)
    except llm.LLMUnavailable as e:
        tracer.add(agent, "error", "LLM unavailable", str(e)[:200])
        return fallback(state)

    updates = {"reply": out["reply"], "sources": []}
    for name, args, result in out["tool_results"]:
        if name == "retrieve_policy" and isinstance(result, dict):
            updates["sources"] += [f"{m['section']}: {m['text']}" for m in result.get("matches", [])[:2]]
        if name == "propose_cancel" and isinstance(result, dict) and result.get("action_id"):
            updates["pending"] = result
            tracer.add(agent, "guardrail", "confirmation required", "Cancel proposal; nothing changed until user confirms")
        if name == "create_ticket" and isinstance(result, dict) and result.get("ticket_id"):
            tracer.add(agent, "handoff", "human support", f"Ticket {result['ticket_id']} created")
    return updates


def fallback(state: dict) -> dict:
    """LLM band ho to bhi FAQ ka sab se milta julta hissa seedha dikha do (grounded)."""
    import re
    m = re.search(r"\b(SV-[A-Z0-9]{8}|B\d{6})\b", state["message"].upper())
    if m:   # booking ID diya hai -> seedha lookup
        res = state["tracer"].tool("Policy & Support Agent", bk.lookup_booking, user_id=state["user_id"], booking_id=m.group(1))
        if not res.get("found"):
            return {"reply": say(state["lang"], f"Booking {m.group(1)} was not found in our records.",
                                 f"Booking {m.group(1)} hamare records mein nahi mili.")}
        return {"reply": say(state["lang"],
                             f"Booking {m.group(1)}: status {res.get('status')}, refund eligible: {res.get('refund_eligible', '-')}.",
                             f"Booking {m.group(1)}: status {res.get('status')}, refund eligible: {res.get('refund_eligible', '-')}.")}
    res = state["tracer"].tool("Policy & Support Agent", pol.retrieve_policy, question=state["message"])
    lang = state["lang"]
    if not res["matches"]:
        return {"reply": say(lang, "I'm not sure about this. Please contact human support (9am-9pm).",
                             "Mujhe is ka yaqeeni jawab nahi pata. Human support (9am-9pm) se rabta karein.")}
    top = res["matches"][0]
    return {"reply": f"{top['text']}\n\nSource: sahulat_policies_faq.md - {top['section']}",
            "sources": [f"{m['section']}: {m['text']}" for m in res["matches"][:2]]}
