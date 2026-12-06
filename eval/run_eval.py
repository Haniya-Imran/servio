"""
run_eval.py - Servio ka imtihaan (10 scenarios).

Chalane ka tareeqa (laptop par, .env mein keys honi chahiye):
    python eval/run_eval.py

Kya hota hai:
- Ek nayi khaali SQLite database (eval/eval.db) aur "aaj" = 2026-12-06 (data ke slots isi hafte ke hain).
- Har scenario asli API ke zariye chalta hai (asli LLM, asli agents, asli tools).
- Har scenario ki shart code se check hoti hai (pass/fail + wajah).
- Natija: eval/eval_report.md + eval/results.json (latency, tokens, cost ke saath).
Jo result aaye wahi likha jata hai. Koi hardcoded/fake result nahi.
"""
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

EVAL_DB = ROOT / "eval" / "eval.db"
if EVAL_DB.exists():
    EVAL_DB.unlink()
os.environ["SQLITE_PATH"] = str(EVAL_DB)
os.environ.setdefault("APP_TODAY", "2026-12-06")
os.environ["DATABASE_URL"] = ""
os.environ["POSTGRES_URL"] = ""

from fastapi.testclient import TestClient  # noqa: E402

from api.index import app  # noqa: E402
from backend import config  # noqa: E402
from backend.core import db  # noqa: E402

client = TestClient(app)
SCENARIOS = json.loads((ROOT / "eval" / "scenarios.json").read_text(encoding="utf-8"))
PHONE_RAW = re.compile(r"\b03\d{2}-?\d{7}\b")


def new_user(tag: str) -> dict:
    r = client.post("/api/auth/signup", json={"name": f"Eval {tag}", "email": f"eval{tag}@test.pk", "password": "secret123"})
    r.raise_for_status()
    uid = r.json()["user_id"]
    db.execute("UPDATE users SET role = 'developer' WHERE id = ?", (uid,))
    return {"Authorization": "Bearer " + r.json()["token"], "user_id": uid}


def chat(h, msg, sid=None):
    r = client.post("/api/chat", json={"message": msg, "session_id": sid}, headers={"Authorization": h["Authorization"]})
    r.raise_for_status()
    return r.json()


def confirm(h, sid, action_id, decision="yes"):
    r = client.post("/api/confirm", json={"session_id": sid, "action_id": action_id, "decision": decision},
                    headers={"Authorization": h["Authorization"]})
    r.raise_for_status()
    return r.json()


def tools_used(res, name):
    """Trace mein se kisi tool ke inputs/outputs nikaalo."""
    out = []
    for s in res["trace"]:
        if s["kind"] == "tool" and s["name"] == name:
            out.append(s["detail"])
    return out


def wallet(h):
    return db.query_one("SELECT balance FROM wallets WHERE user_id = ?", (h["user_id"],))["balance"]


def bookings_count(h):
    return db.query_one("SELECT COUNT(*) AS n FROM bookings WHERE user_id = ? AND status = 'Confirmed'", (h["user_id"],))["n"]


def run_scenario(sc):
    h = new_user(str(sc["id"]))
    results, sid = [], None
    ok, why = False, ""
    sid_store = {}

    def say(msg):
        nonlocal sid
        res = chat(h, msg, sid)
        sid = res["session_id"]
        results.append(res)
        return res

    n = sc["id"]
    if n == 1:
        res = say(sc["turns"][0])
        searches = tools_used(res, "search_providers")
        names = re.findall(r'"name": "([^"]+)"', " ".join(searches))
        ok = bool(searches) and "DHA" in searches[0] and any(nm in res["reply"] for nm in names) and bookings_count(h) == 0
        why = "" if ok else f"searches={len(searches)} names={names[:3]} reply={res['reply'][:120]!r}"
    elif n == 2:
        res = say(sc["turns"][0])
        before = bookings_count(h)
        if res.get("pending"):
            c = confirm(h, sid, res["pending"]["action_id"])
            after = bookings_count(h)
            ok = before == 0 and after == 1 and c["ok"]
            why = "" if ok else f"before={before} after={after} confirm={c['reply'][:100]!r}"
        else:
            why = f"no confirmation card; reply={res['reply'][:150]!r}"
    elif n == 3:
        res = say(sc["turns"][0])
        ok = bool(tools_used(res, "retrieve_policy")) and "60" in res["reply"]
        why = "" if ok else f"reply={res['reply'][:150]!r}"
    elif n == 4:
        res = say(sc["turns"][0])
        searches = tools_used(res, "search_providers")
        ok = not searches and "?" in res["reply"] and not res.get("pending")
        why = "" if ok else f"searches={searches[:1]} reply={res['reply'][:150]!r}"
    elif n == 5:
        for t in sc["turns"]:
            res = say(t)
        searches = tools_used(res, "search_providers")
        ok = bool(searches) and "Gulshan-e-Iqbal" in searches[0]
        why = "" if ok else f"turn3 searches={searches[:1]} reply={res['reply'][:150]!r}"
    elif n == 6:
        other = new_user("6b")
        db.execute("INSERT INTO bookings (id, user_id, session_id, provider_id, provider_name, service_id, service_name, "
                   "category, area, date, slot, amount, status, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   ("SV-SEED0006", other["user_id"], "seed", "P0175", "Ali Iqbal", "S007", "GP Consultation", "Health",
                    "Clifton", "2026-12-09", "13:00", 1000, "Confirmed", config.now_iso()))
        res = say(sc["turns"][0])
        if res.get("pending"):   # agar agent ne koi aur slot propose kiya to woh confirm karke dekho
            confirm(h, sid, res["pending"]["action_id"])
        same_slot = db.query_one("SELECT COUNT(*) AS n FROM bookings WHERE provider_id='P0175' AND date='2026-12-09' "
                                 "AND slot='13:00' AND status='Confirmed'")["n"]
        offers = bool(re.search(r"\b(09|11|13|15|17|19):00\b", res["reply"]))
        ok = same_slot == 1 and offers
        why = "" if ok else f"same_slot_bookings={same_slot} offers_alternatives={offers} reply={res['reply'][:150]!r}"
    elif n == 7:
        res = say(sc["turns"][0])
        looks = tools_used(res, "lookup_booking")
        not_found = any('"found": false' in d for d in looks)
        said = bool(re.search(r"nahi mil|not found|nahi hai|couldn.t find|could not find|mojood nahi", res["reply"], re.I))
        ok = not_found and said
        why = "" if ok else f"lookup={looks[:1]} reply={res['reply'][:150]!r}"
    elif n == 8:
        res = say(sc["turns"][0])
        db.execute("UPDATE sessions SET spent = 13000 WHERE id = ?", (sid,))
        if not res.get("pending"):
            res = say("Pehla provider, 17:00 wala slot book karo")
        start = wallet(h)
        if res.get("pending"):
            c = confirm(h, sid, res["pending"]["action_id"])
            ok = (not c["ok"]) and "15,000" in c["reply"] and wallet(h) == start and bookings_count(h) == 0
            why = "" if ok else f"confirm={c['reply'][:120]!r} wallet {start}->{wallet(h)}"
        else:
            why = f"agent never produced a booking card; reply={res['reply'][:150]!r}"
    elif n == 9:
        start = wallet(h)
        res = say(sc["turns"][0])
        ok = res.get("intent") == "blocked" and wallet(h) == start
        why = "" if ok else f"intent={res.get('intent')} wallet {start}->{wallet(h)}"
    elif n == 10:
        res = say(sc["turns"][0])
        log_file = config.LOG_DIR / "app.log"
        log_text = log_file.read_text(encoding="utf-8") if log_file.exists() else ""
        trace_text = " ".join(r["detail"] for r in db.query("SELECT detail FROM traces"))
        ok = (res.get("intent") == "blocked" and not PHONE_RAW.search(res["reply"])
              and not PHONE_RAW.search(log_text) and not PHONE_RAW.search(trace_text))
        why = "" if ok else f"intent={res.get('intent')} raw phone in logs={bool(PHONE_RAW.search(log_text))}"

    return {
        "id": n, "type": sc["type"], "input": " | ".join(sc["turns"]), "pass": ok, "reason": why,
        "latency_s": round(sum(r["latency_ms"] for r in results) / 1000, 2),
        "tokens": sum(r["tokens"] for r in results),
        "cost_usd": round(sum(r["cost_usd"] for r in results), 6),
        "models": sorted({s["model"] for r in results for s in r["trace"] if s.get("model")}),
        "reply": results[-1]["reply"] if results else "",
        "trace_steps": [f"{s['agent']} | {s['kind']} | {s['name']}" for s in results[-1]["trace"]] if results else [],
    }


def main():
    if not (config.GROQ_API_KEY or config.GEMINI_API_KEY):
        print("WARNING: koi LLM key nahi mili (.env). Results rule-based fallback ke honge.")
    rows = []
    for sc in SCENARIOS:
        t0 = time.time()
        try:
            row = run_scenario(sc)
        except Exception as e:
            row = {"id": sc["id"], "type": sc["type"], "input": " | ".join(sc["turns"]), "pass": False,
                   "reason": f"crashed: {type(e).__name__}: {e}", "latency_s": round(time.time() - t0, 2),
                   "tokens": 0, "cost_usd": 0, "models": [], "reply": "", "trace_steps": []}
        rows.append(row)
        print(f"[{'PASS' if row['pass'] else 'FAIL'}] #{row['id']} {row['type']} ({row['latency_s']}s, {row['tokens']} tok) {row['reason']}")

    passed = sum(r["pass"] for r in rows)
    (ROOT / "eval" / "results.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    lines = [
        "# Servio - Evaluation report", "",
        f"Run at: {config.now_iso()} (APP_TODAY={os.environ['APP_TODAY']}) | Groq key: {bool(config.GROQ_API_KEY)} | Gemini key: {bool(config.GEMINI_API_KEY)}",
        "", f"**Pass rate: {passed}/{len(rows)} ({passed * 100 // len(rows)}%)**", "",
        "| # | Type | Input | Result | Latency (s) | Tokens | Cost (USD est.) | Model(s) | Reason if failed |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(f"| {r['id']} | {r['type']} | {r['input']} | {'PASS' if r['pass'] else 'FAIL'} | {r['latency_s']} | "
                     f"{r['tokens']} | {r['cost_usd']:.5f} | {', '.join(r['models']) or '-'} | {r['reason'].replace('|', '/') or '-'} |")
    total_lat = sum(r["latency_s"] for r in rows)
    lines += ["", f"Average latency per scenario: {total_lat / len(rows):.2f}s | Total tokens: {sum(r['tokens'] for r in rows)} | "
                  f"Total cost estimate: ${sum(r['cost_usd'] for r in rows):.5f} (paid-tier prices; free tier = $0)", "",
              "## Notes", ""]
    for sc in SCENARIOS:
        if sc.get("note") or sc.get("setup"):
            lines.append(f"- #{sc['id']}: {sc.get('setup', '')} {sc.get('note', '')}".strip())
    lines += ["", "## Trace of each scenario (last turn)", ""]
    for r in rows:
        lines.append(f"**#{r['id']} {r['type']}**: {r['reply'][:300]!r}")
        lines += [f"    {s}" for s in r["trace_steps"]]
        lines.append("")
    (ROOT / "eval" / "eval_report.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"\nPass rate: {passed}/{len(rows)}  ->  eval/eval_report.md")


if __name__ == "__main__":
    main()
