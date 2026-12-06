"""
llm.py - AI model se baat (Groq pehle, busy ho to Gemini).

Misaal: do dukaanein. Pehli dukaan (Groq, bahut tez) band ya bhari hui ho to
foran doosri dukaan (Gemini) se saman le lo. User ko intezaar nahi karna parta.

Dono "OpenAI-compatible" API dete hain, is liye ek hi code dono se baat kar leta hai
(halka: sirf httpx library). Har call ka model, waqt aur tokens trace mein jata hai.
"""
import json
import time

import httpx

from backend import config

PROVIDERS = [
    {"name": "groq", "url": "https://api.groq.com/openai/v1/chat/completions",
     "key": lambda: config.GROQ_API_KEY, "model": lambda: config.GROQ_MODEL},
    {"name": "gemini", "url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
     "key": lambda: config.GEMINI_API_KEY, "model": lambda: config.GEMINI_MODEL},
]

# Andaazan qeemat (USD per 1M tokens, paid tier). Free tier par asal kharcha 0 hai.
PRICE_PER_M = {"groq": (0.59, 0.79), "gemini": (0.30, 2.50)}


# Agar Groq busy (429) ho to agle 60 second tak seedha Gemini (har baar wait na karna pare)
COOLDOWN_SECONDS = 60
_cooldown_until: dict = {}


class LLMUnavailable(Exception):
    """Dono models fail ho gaye."""


def chat(messages: list, tools: list | None = None, tracer=None, agent: str = "", json_mode: bool = False,
         temperature: float = 0.2, tool_choice: str = "auto") -> dict:
    """LLM ko messages bhejo. Jawab: {content, tool_calls, model, provider, tokens, cost_usd}"""
    errors = []
    for prov in PROVIDERS:
        key = prov["key"]()
        if not key:
            errors.append(f"{prov['name']}: key nahi")
            continue
        if _cooldown_until.get(prov["name"], 0) > time.time():
            errors.append(f"{prov['name']}: cooling down")
            if tracer:
                tracer.add(agent, "llm", f"skip {prov['name']}", "Recently busy (rate limit) -> using next model")
            continue
        body = {"model": prov["model"](), "messages": messages, "temperature": temperature}
        if tools:
            body["tools"] = tools
            body["tool_choice"] = tool_choice
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        t0 = time.perf_counter()
        try:
            r = httpx.post(prov["url"], json=body, timeout=config.LLM_TIMEOUT_SECONDS,
                           headers={"Authorization": f"Bearer {key}"})
            ms = (time.perf_counter() - t0) * 1000
            if r.status_code != 200:
                # 429 = busy/rate limit, 5xx = server masla, 400 = tool format masla -> agla model
                reason = f"HTTP {r.status_code}"
                if r.status_code in (429, 503):
                    _cooldown_until[prov["name"]] = time.time() + COOLDOWN_SECONDS
                if tracer:
                    tracer.add(agent, "error", f"{prov['name']} failed",
                               f"{reason} -> switching to next model", ms)
                errors.append(f"{prov['name']}: {reason} {r.text[:200]}")
                continue
            data = r.json()
            msg = data["choices"][0]["message"]
            usage = data.get("usage") or {}
            p_in, p_out = usage.get("prompt_tokens", 0) or 0, usage.get("completion_tokens", 0) or 0
            rate = PRICE_PER_M[prov["name"]]
            cost = (p_in * rate[0] + p_out * rate[1]) / 1_000_000
            result = {
                "content": msg.get("content") or "",
                "tool_calls": msg.get("tool_calls") or [],
                "model": body["model"], "provider": prov["name"],
                "tokens": p_in + p_out, "cost_usd": cost,
            }
            if tracer:
                summary = (f"tool calls: {[tc['function']['name'] for tc in result['tool_calls']]}"
                           if result["tool_calls"] else result["content"][:200])
                tracer.add(agent, "llm", f"{prov['name']} reply", summary, ms, result["tokens"], body["model"])
                tracer.cost_usd = getattr(tracer, "cost_usd", 0.0) + cost
            return result
        except (httpx.HTTPError, KeyError, ValueError) as e:
            ms = (time.perf_counter() - t0) * 1000
            if isinstance(e, httpx.TimeoutException):   # bahut der lagi -> thori der ke liye agla model
                _cooldown_until[prov["name"]] = time.time() + COOLDOWN_SECONDS
            if tracer:
                tracer.add(agent, "error", f"{prov['name']} failed",
                           f"{type(e).__name__} -> switching to next model", ms)
            errors.append(f"{prov['name']}: {type(e).__name__}")
    raise LLMUnavailable("; ".join(errors))


def parse_json(text: str) -> dict:
    """LLM ke JSON jawab ko dictionary banao (``` hata kar)."""
    t = (text or "").strip()
    if t.startswith("```"):
        t = t.strip("`")
        t = t[t.find("{"):]
    start, end = t.find("{"), t.rfind("}")
    if start == -1 or end == -1:
        return {}
    try:
        return json.loads(t[start:end + 1])
    except json.JSONDecodeError:
        return {}
