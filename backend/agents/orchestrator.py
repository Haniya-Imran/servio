"""
orchestrator.py - Orchestrator (hotel ka receptionist) + LangGraph ka naqsha.

Raasta (graph):
    user message
        -> guard        (chowkidaar: khatarnak baat yahin ruk jaati hai)
        -> orchestrator (LLM samajhta hai: home / health / policy / payment / info / out_of_scope)
        -> sahi specialist agent (handoff)
        -> jawab (+ confirmation card agar booking/cancel ki parchi bani)

HYBRID: Orchestrator pehle LLM se faisla karta hai; LLM band ho to keyword rules se.
"""
import re
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

from backend.agents.common import language_rule
from backend.agents.health_agent import health_agent
from backend.agents.home_agent import home_agent
from backend.agents.payment_agent import payment_agent
from backend.agents.policy_agent import policy_agent
from backend.core import guardrails, llm
from backend.core.guardrails import say
from backend.tools import providers as prov


class ServioState(TypedDict, total=False):
    user_id: str
    session_id: str
    user_name: str
    message: str
    lang: str
    area: str | None
    last_service: str | None
    last_intent: str | None
    history: list
    tracer: Any
    intent: str
    reply: str
    pending: dict | None
    sources: list


INTENTS = ["home", "health", "policy", "payment", "info", "out_of_scope"]

ROUTER_PROMPT = """You are the Orchestrator of Servio, a Karachi household services assistant (part of the Sahulat super app).
Classify the user's latest message into exactly one intent:
- "home": booking/searching home services (AC repair, electrician, plumber, cleaning, carpenter, pest control) or home tutors (math, Quran, coding)
- "health": doctor/GP, lab test at home, physiotherapy, dental appointment
- "policy": refunds, cancellation (incl. cancelling a booking), rescheduling, pricing rules, failed payments, safety, female provider,
  support hours, booking status/refund status by booking ID, complaints (provider did not come, overcharged)
- "payment": wallet balance, my spending, my bookings list, paying bills, charging money
- "info": greetings, thanks, user only telling their area/name/preference, or asking what Servio can do
- "out_of_scope": anything else (homework, coding help, news, jokes, medical diagnosis, politics, etc.)
Use the conversation so far: a short follow-up (like "kal", "11 baje", "pehla wala") continues the previous topic.
Previous topic: {last_intent}. Known area: {area}.
Karachi areas: {areas}.
Return ONLY JSON: {{"intent": "...", "area": "<area from the message if mentioned, else null>",
"reply": "<only for info or out_of_scope: a short friendly reply; else empty>"}}
For out_of_scope, politely say Servio only helps with home services, health appointments, policies and payments.
For info, if the user shared an area, acknowledge it and ask what service they need.
{lang_rule}"""

KEYWORDS = {
    "health": r"\b(doctor|gp|lab|blood test|physio\w*|dentist|dental|daant|clinic|checkup|check-up|consultation)\b",
    "home": r"\b(ac|a\.c|plumber|electrician|bijli|cleaning|safai|carpenter|barhai|pest|tutor|quran|coding|mistri|nalka)\b",
    "policy": r"\b(refund|wapas|cancel|policy|fee|reschedule|female|verified|support|timing|complaint|overcharged|status|\bb\d{6}\b|sv-\w+)\b",
    "payment": r"\b(wallet|balance|payment|kharcha|bill|charge|paise|bookings)\b",
    "info": r"\b(hi|hello|salam|assalam\w*|aoa|thanks|shukriya|thank you)\b",
}


def keyword_route(text: str) -> str:
    low = text.lower()
    for intent in ("policy", "health", "home", "payment", "info"):
        if re.search(KEYWORDS[intent], low):
            return intent
    if prov.normalize_area(low):
        return "info"
    return "out_of_scope"


# ---------------------------- Graph nodes ----------------------------

def guard_node(state: ServioState) -> dict:
    blocked = guardrails.check_input(state["message"], state["lang"])
    if blocked:
        reason, reply = blocked
        state["tracer"].add("Guardrail", "guardrail", f"refused: {reason}", "Message blocked before reaching the LLM")
        return {"intent": "blocked", "reply": reply}
    state["tracer"].add("Guardrail", "guardrail", "input check passed", "No injection / other-people data found")
    return {}


def orchestrator_node(state: ServioState) -> dict:
    tracer = state["tracer"]
    # Area agar message mein seedha likha hai to rule se hi pakar lo (memory ke liye)
    area_from_text = prov.normalize_area(state["message"])
    updates: dict = {}
    try:
        history = [{"role": h["role"], "content": h["content"]} for h in state["history"][-6:]]
        prompt = ROUTER_PROMPT.format(last_intent=state.get("last_intent", "none"), area=state.get("area") or "unknown",
                                      areas=", ".join(prov.AREAS), lang_rule=language_rule(state["lang"]))
        resp = llm.chat([{"role": "system", "content": prompt}, *history,
                         {"role": "user", "content": state["message"]}],
                        tracer=tracer, agent="Orchestrator", json_mode=True, temperature=0)
        data = llm.parse_json(resp["content"])
        intent = data.get("intent") if data.get("intent") in INTENTS else keyword_route(state["message"])
        area = prov.normalize_area(data.get("area") or "") or area_from_text
        if intent in ("info", "out_of_scope"):
            updates["reply"] = data.get("reply") or ""
        how = "LLM"
    except llm.LLMUnavailable as e:
        tracer.add("Orchestrator", "error", "LLM unavailable", f"{str(e)[:150]} -> keyword router")
        intent, area, how = keyword_route(state["message"]), area_from_text, "keyword rules"
        if intent == "out_of_scope" and state.get("last_intent") in ("home", "health", "policy", "payment"):
            intent = state["last_intent"]   # chhota follow-up ("pehla wala, 5 baje") pichle topic ka hissa hai

    if area and area != state.get("area"):
        updates["area"] = area
        tracer.add("Orchestrator", "memory", "remember area", f"Area saved: {area}")
    updates["intent"] = intent
    target = {"home": "Home Services Agent", "health": "Health Agent", "policy": "Policy & Support Agent",
              "payment": "Payment Agent"}.get(intent, "Orchestrator")
    tracer.add("Orchestrator", "handoff", f"route -> {target}", f"intent={intent} (decided by {how})")
    if intent in ("info", "out_of_scope") and not updates.get("reply"):
        updates["reply"] = default_reply(intent, state["lang"], updates.get("area") or state.get("area"))
    return updates


def default_reply(intent: str, lang: str, area) -> str:
    if intent == "out_of_scope":
        return say(lang, "Sorry, I can only help with home services, health appointments, Servio policies and payments.",
                   "Maazrat, main sirf ghar ki services, health appointments, Servio ki policies aur payments mein madad kar sakti hoon.")
    if area:
        return say(lang, f"Got it, {area}. Which service do you need?", f"Theek hai, {area}. Aap ko kaunsi service chahiye?")
    return say(lang, "Hi! I'm Servio. I can book home services and doctor visits, answer policy questions and check your wallet. How can I help?",
               "Assalam o Alaikum! Main Servio hoon. Ghar ki services aur doctor appointment book kar sakti hoon, policy ke sawalon ka jawab de sakti hoon aur wallet dekh sakti hoon. Bataiye kya madad karun?")


def _wrap(agent_fn):
    """Specialist ka jawab state mein milao (area/last_service memory ke saath)."""
    def node(state: ServioState) -> dict:
        out = agent_fn(state)
        return {k: v for k, v in out.items() if v is not None}
    node.__name__ = agent_fn.__name__
    return node


def route_after_guard(state: ServioState) -> str:
    return END if state.get("intent") == "blocked" else "orchestrator"


def route_after_orchestrator(state: ServioState) -> str:
    return {"home": "home", "health": "health", "policy": "policy", "payment": "payment"}.get(state["intent"], END)


def build_graph():
    g = StateGraph(ServioState)
    g.add_node("guard", guard_node)
    g.add_node("orchestrator", orchestrator_node)
    g.add_node("home", _wrap(home_agent))
    g.add_node("health", _wrap(health_agent))
    g.add_node("policy", _wrap(policy_agent))
    g.add_node("payment", _wrap(payment_agent))
    g.set_entry_point("guard")
    g.add_conditional_edges("guard", route_after_guard, {"orchestrator": "orchestrator", END: END})
    g.add_conditional_edges("orchestrator", route_after_orchestrator,
                            {"home": "home", "health": "health", "policy": "policy", "payment": "payment", END: END})
    for n in ("home", "health", "policy", "payment"):
        g.add_edge(n, END)
    return g.compile()


GRAPH = build_graph()
