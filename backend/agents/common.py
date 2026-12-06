"""
common.py - Sab agents ki mushtarka (shared) cheezein.

Misaal: office ka common room. Har agent (Home, Health, Policy, Payment) ko
LLM se baat karne ka ek hi tareeqa chahiye: "socho -> tool chalao -> natija dekho
-> phir socho" (ise tool loop kehte hain). Woh loop yahan ek dafa likha hai.
"""
import json
from datetime import timedelta

from backend import config
from backend.core import llm
from backend.tools import providers as prov

LANG_NAMES = {"english": "English", "roman_urdu": "Roman Urdu (Urdu written in English letters)",
              "urdu": "Roman Urdu (Urdu written in English letters)"}


def fn(name: str, description: str, properties: dict, required: list) -> dict:
    """Tool ka 'form' jo LLM ko bataya jata hai (OpenAI tool format)."""
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties, "required": required}}}


def date_context() -> str:
    t = config.today()
    days = sorted({d for (_, d) in prov.load_availability()})
    lines = [f"Today is {t.isoformat()} ({t.strftime('%A')}). Tomorrow (kal) is {(t + timedelta(days=1)).isoformat()}.",
             f"Bookable slot dates: {days[0]} to {days[-1]}. Slot times: 09:00, 11:00, 13:00, 15:00, 17:00, 19:00.",
             "Time words: subah/morning = 09:00 or 11:00, dopahar/afternoon = 13:00 or 15:00, "
             "shaam/evening = 17:00 or 19:00, raat/night = 19:00. '11 baje' = 11:00, '3 baje' = 15:00, '1 baje' = 13:00."]
    return "\n".join(lines)


def language_rule(lang: str) -> str:
    return (f"Reply in {LANG_NAMES.get(lang, 'English')}, the same language the user is writing in. "
            "Keep replies short, warm and clear (max ~120 words). Use simple bullet points for lists.")


def history_messages(history: list) -> list:
    """Database ki pichli baatein LLM ke format mein."""
    return [{"role": h["role"], "content": h["content"]} for h in history if h["role"] in ("user", "assistant")]


def run_tool_loop(agent: str, system: str, history: list, user_msg: str, tools: list,
                  executors: dict, tracer, max_steps: int = 5) -> dict:
    """
    LLM ko tools ke saath chalao jab tak woh final jawab na de de.
    executors = {"tool_name": python_function}. Har tool call trace hoti hai.
    Wapas: {"reply": text, "tool_results": [(name, args, result), ...]}
    """
    messages = [{"role": "system", "content": system}, *history_messages(history),
                {"role": "user", "content": user_msg}]
    results = []
    for _ in range(max_steps):
        resp = llm.chat(messages, tools=tools, tracer=tracer, agent=agent)
        if not resp["tool_calls"]:
            return {"reply": resp["content"].strip(), "tool_results": results}
        messages.append({"role": "assistant", "content": resp["content"] or "",
                         "tool_calls": resp["tool_calls"]})
        for tc in resp["tool_calls"]:
            name = tc["function"]["name"]
            try:
                args = json.loads(tc["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            func = executors.get(name)
            if not func:
                result = {"error": f"Unknown tool {name}"}
            else:
                try:
                    result = tracer.tool(agent, func, **args)
                except TypeError as e:   # LLM ne ghalat arguments diye
                    result = {"error": f"Wrong arguments: {e}"}
                    tracer.add(agent, "error", name, result["error"])
            results.append((name, args, result))
            messages.append({"role": "tool", "tool_call_id": tc.get("id", name), "name": name,
                             "content": json.dumps(result, ensure_ascii=False, default=str)})
    # Bahut zyada qadam ho gaye: aakhri dafa bina tools ke jawab maango
    resp = llm.chat(messages, tools=tools, tool_choice="none", tracer=tracer, agent=agent)
    return {"reply": resp["content"].strip(), "tool_results": results}
