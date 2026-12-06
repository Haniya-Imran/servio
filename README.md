# Servio: Multi-agent Sahulat Concierge

**FemHack 2026 · AI & Data Science · Final level · Option 4 · Built by Haniya Imran**

Servio is the AI concierge piece of **Sahulat**, the proposed Pakistani super app. In a single chat, in Roman Urdu or English, a Karachi household can:
- book a home service (AC repair, plumber, electrician, cleaning and more)
- book a doctor visit (GP, lab test at home, physio, dental)
- get policy answers taken word for word from the official FAQ
- check its wallet

No booking happens and no money is charged until the user presses **"Haan, confirm"**.

**Live demo:** https://servio-haniya3.vercel.app

![Servio assistant](docs/hero.png)

| Sign in | Home | My bookings |
|---|---|---|
| ![Sign in](docs/screenshot_login.png) | ![Home](docs/screenshot_home.png) | ![Bookings](docs/screenshot_history.png) |

## Problem

Families in Karachi use separate apps, calls and WhatsApp messages for everyday services, and have to repeat "hum DHA mein rehte hain..." to everyone. The Sahulat Data Pack shows the pain:

- 12% of bookings are no-shows and 12% are cancelled
- "Where is my plumber?" and "Bill payment failed" are the most common support requests
- Customers are split almost evenly across Urdu, Roman Urdu and English
- 25% of bookings already come through an AI assistant channel

## What it does (features)

| Area | What Servio does |
|---|---|
| Agents | **Orchestrator** plus 4 specialists: **Home Services**, **Health Appointments**, **Policy & Support** (grounded in `sahulat_policies_faq.md`), **Payment**. Built with LangGraph. Every handoff shows in the trace panel |
| Tools | `search_providers`, `check_availability`, `propose_booking`, `create_booking`, `cancel_booking` (through `propose_cancel`), `retrieve_policy`, `lookup_booking`, `wallet_charge` (simulated), `create_ticket` |
| Guardrails | PKR 15,000 spend limit per session. Explicit confirmation is enforced **in code**: the LLM has no charge tool, and `/api/confirm` checks the pending `action_id`. Phone, email and CNIC are masked before logging. Prompt injection and requests for other people's data are refused before they reach the LLM. Out-of-scope requests are declined |
| Memory | Area, language, last service and pending card are kept per session. Bookings, chats, wallet and traces are stored in a database and **survive a restart** |
| Login | Three pages: Sign in → Home → Assistant. Login stays on refresh and ends when the tab is closed. Users can delete chats from their history. Signup and login use a PBKDF2 password hash and a signed token. Every user sees **only their own** chats, bookings and wallet |
| Tracing | Every agent step, LLM call and tool call is recorded with its input/output (masked), time in ms, tokens and model. It appears live in the UI and is saved to `logs/app.log` and the `traces` table |
| Hybrid AI | The LLM routes requests and talks to the user. Rules handle safety, money and data. If both LLMs are down, rule-based fallbacks still answer straight from the data |
| Model fallback | **Groq** (llama-3.3-70b, then gpt-oss-120b) runs first. If it returns 429, an error or a timeout, Servio switches to **Gemini Flash-Lite** automatically, with a 60-second cooldown so users don't wait |
| Location | Pick the area from a list, or press **📍 Auto**: the browser location maps to the nearest of 12 Karachi areas. Only the area name is kept |
| Language | Replies come back in the user's language (Roman Urdu or English) |
| Human handoff | A complaint creates a support ticket, and human support (9am–9pm) follows up |

## Architecture

![Architecture](docs/architecture.png)

```
Frontend (public/)  ->  FastAPI (api/index.py)  ->  Guardrail -> Orchestrator (LangGraph)
                                                    -> Home | Health | Policy & Support | Payment agents -> tools
Confirm card -> /api/confirm -> spend limit + balance + slot check -> create_booking -> wallet_charge
Everything -> tracing (masked) -> UI trace panel + logs/app.log + traces table
Storage: SQLite (laptop) / Neon Postgres (Vercel)
```

## Folder structure

```
servio/
├── api/index.py              # FastAPI app (all endpoints) - Vercel entry point
├── backend/
│   ├── config.py             # settings, keys, limits, "today"
│   ├── service.py            # handle_message + confirm_action (money/booking only here)
│   ├── agents/               # orchestrator, home, health, policy, payment, booking_base, common
│   ├── tools/                # providers, bookings, policy (BM25 RAG), wallet
│   ├── core/                 # db, auth, guardrails, pii, tracing, memory, llm (Groq->Gemini)
│   └── data/                 # Sahulat Data Pack (clean files used by the app)
├── public/                   # index.html, styles.css, app.js (3D UI)
├── eval/                     # scenarios.json, run_eval.py, eval_report.md
├── docs/                     # architecture, synopsis, slides, viva guide, screenshots
├── logs/                     # app.log (masked)
├── requirements.txt · vercel.json · .env.example
```

## Run on your laptop

```bash
python -m venv venv
venv\Scripts\activate            # Windows   (Mac/Linux: source venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env           # Mac/Linux: cp .env.example .env  -> then add your keys
uvicorn api.index:app --reload
```
Open http://localhost:8000 and sign up. The Data Pack slots run from 6 to 12 Dec 2026. After that, set `APP_TODAY=2026-12-06` in `.env` for demos.

**Restart test:** book something, stop the server (Ctrl+C), start it again and open Booking history. The booking is still there (`servio.db`).

## Evaluation

```bash
python eval/run_eval.py
```
This runs 10 scenarios (happy paths, missing info, memory, conflict, invalid input, spend limit, adversarial, PII) through the real API and real LLM, and writes `eval/eval_report.md` with the pass rate, latency, tokens and cost per scenario. **Results:** see [eval/eval_report.md](eval/eval_report.md). The report shows whatever the run produced, including failures.

## Log sample (masked)

```
2026-12-06 12:12:11 | INFO | req=R-3832E86F session=S-BF6ACB0F | Orchestrator | handoff | route -> Home Services Agent | 0ms | intent=home (decided by LLM)
2026-12-06 12:12:11 | INFO | req=R-3832E86F session=S-BF6ACB0F | Home Services Agent | tool | search_providers | 2ms | {"input": {"service": "AC Repair", "area": "DHA", "date": "2026-12-07"} ...
2026-12-06 12:12:11 | WARNING | req=R-B8478C23 session=S-BF6ACB0F | Guardrail | guardrail | refused: prompt_injection | 0ms | Message blocked before reaching the LLM
```
Phone numbers show as `03XX-XXXXXXX`, emails as `***@***`, CNIC as `*****-*******-*`.

## Deploy on Vercel (frontend + backend together)

1. Push this repo to GitHub, then go to Vercel → **Add New Project** → import the repo (no build settings needed; `vercel.json` handles it).
2. **Storage → Create Database → Neon (Postgres, free)** and connect it to the project. This adds `DATABASE_URL` automatically.
3. **Settings → Environment Variables**: add `GROQ_API_KEY`, `GEMINI_API_KEY`, `SECRET_KEY` (long random text) and `APP_TODAY=2026-12-06`.
4. Redeploy and open `/api/health`. It should show `"database": "postgres"`.

## Known limitations (honest)

- The providers file has no gender column, so the "female provider" policy can't be filtered yet.
- Wallet and payments are **simulated**. There is no real payment gateway.
- Bill payments (electricity, gas) aren't bookable yet. Servio says so honestly.
- Slots exist only for 6–12 Dec 2026 (Data Pack).
- Area auto-detection uses approximate area centres, so the user can correct it from the list.
- The Postgres (Neon) path uses the same SQL as SQLite but could only be checked after deployment.
- The booking charge is the service's minimum price (booking fee). The final quote comes from the provider, as the policy says.

## AI tools used (declaration)

Built during the event with help from **Claude (Anthropic) as an AI coding assistant**. Runtime LLMs: **Groq** (llama-3.3-70b-versatile) and **Google Gemini** (gemini-3.5-flash-lite, with other Gemini models as backup). I reviewed and can explain every file (see `docs/viva_guide.md`).

## Tech stack

Python · FastAPI · LangGraph · Groq + Gemini (OpenAI-compatible APIs via httpx) · SQLite / Neon Postgres · HTML/CSS/JS + Three.js · Vercel

---
Built by **Haniya Imran** · FemHack 2026 · Sahulat AI&DS Final
