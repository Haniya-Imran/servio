"""
payment_agent.py - Payment Agent (ghar ka khazanchi jo bina puchhe paisa nahi deta).

- Chat mein: wallet balance, is session ka kharcha, spend limit, apni bookings batana.
- Paise KAATNA chat se kabhi nahi hota. Charge sirf confirm.py mein hota hai
  (user ne "Haan, confirm" dabaya + spend limit check + balance check).
"""
from backend import config
from backend.agents.common import fn, language_rule, run_tool_loop
from backend.core import db, llm
from backend.core.guardrails import say
from backend.tools import bookings as bk
from backend.tools import wallet

TOOLS = [
    fn("get_wallet_info", "User's Servio Wallet balance, this session's spending, spend limit and recent transactions.",
       {}, []),
    fn("list_my_bookings", "User's own Servio bookings.", {}, []),
]

SYSTEM = f"""You are the Payment Agent of Servio (simulated Servio Wallet; no real money).
Rules:
- Use get_wallet_info / list_my_bookings for facts. Never invent numbers.
- You can NOT charge, transfer or refund money from chat. Payments only happen when the user confirms a booking
  on the confirmation card. If the user asks to charge or pay something directly, politely explain this.
- Spend limit is PKR {config.SPEND_LIMIT_PKR:,} per chat session; it cannot be changed.
- Bill payments (electricity, gas, internet, mobile top-up) are not available in Servio yet; say so honestly.
- {{lang_rule}}"""


def payment_agent(state: dict) -> dict:
    tracer, user_id, session_id = state["tracer"], state["user_id"], state["session_id"]

    def get_wallet_info():
        sess = db.query_one("SELECT spent FROM sessions WHERE id = ? AND user_id = ?", (session_id, user_id))
        tx = db.query("SELECT amount, type, booking_id, created_at FROM wallet_tx WHERE user_id = ? "
                      "ORDER BY created_at DESC LIMIT 5", (user_id,))
        spent = sess["spent"] if sess else 0
        return {**wallet.get_balance(user_id), "session_spent_pkr": spent,
                "session_limit_pkr": config.SPEND_LIMIT_PKR,
                "session_remaining_pkr": max(config.SPEND_LIMIT_PKR - spent, 0), "recent_transactions": tx}

    def list_my_bookings():
        return {"bookings": bk.list_my_bookings(user_id)[:10]}

    agent = "Payment Agent"
    try:
        out = run_tool_loop(agent, SYSTEM.format(lang_rule=language_rule(state["lang"])), state["history"],
                            state["message"], TOOLS,
                            {"get_wallet_info": get_wallet_info, "list_my_bookings": list_my_bookings}, tracer)
        return {"reply": out["reply"]}
    except llm.LLMUnavailable as e:
        tracer.add(agent, "error", "LLM unavailable", str(e)[:200])
        info = tracer.tool(agent, get_wallet_info)
        return {"reply": say(state["lang"],
                             f"Wallet balance: PKR {info['balance_pkr']:,}. This session: PKR {info['session_spent_pkr']:,} "
                             f"spent of PKR {info['session_limit_pkr']:,}.",
                             f"Wallet balance: PKR {info['balance_pkr']:,}. Is session mein PKR {info['session_spent_pkr']:,} "
                             f"kharch hue, hadd PKR {info['session_limit_pkr']:,} hai.")}
