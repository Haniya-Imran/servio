# Servio: One-page synopsis

**Track:** AI & Data Science · Final level · Option 4: Multi-agent Sahulat Concierge · **Built by Haniya Imran**

## Problem
Pakistani households need one trusted assistant that can book home and health services, answer policy questions and handle payments safely, in their own language, without repeating themselves.

Evidence from the Sahulat Data Pack:
- 979 of 8,073 bookings (12%) are no-shows, and 991 (12%) are cancelled.
- "Where is my plumber?" and "Bill payment failed" are the most frequent support requests (7 each out of 40).
- Customers are split across Urdu (424), Roman Urdu (375) and English (401).
- 25% of bookings already come through the AI Assistant channel.

## Audience
Households in 12 Karachi areas (DHA, Clifton, Gulshan-e-Iqbal, Korangi and others) who write in Roman Urdu or English.

## Approach
**Servio** is the concierge part of the Sahulat super app.
- **Agents (LangGraph):** an Orchestrator plus Home Services, Health Appointments, Policy & Support (RAG on `sahulat_policies_faq.md`) and Payment agents, with clear handoffs.
- **Tools:** provider search, availability, booking create/cancel, policy retrieval, booking lookup, simulated wallet charge, support ticket.
- **Guardrails:** confirmation enforced in code (the LLM has no charge tool), a PKR 15,000 per-session spend limit, PII masking in logs, and refusal of prompt injection, other people's data and out-of-scope requests.
- **Memory and storage:** area, language and last service are kept per session. Users, chats, bookings, wallet and traces live in SQLite locally and Neon Postgres on Vercel. Data survives a restart, and each user sees only their own data (login/signup).
- **Reliability:** Groq runs first and switches to Gemini automatically when Groq is busy. If both are down, rule-based fallbacks answer from the data.
- **UI:** a 3D web app with chat, a confirmation card, a live trace panel, booking history, and area selection (list or automatic location). Frontend and backend are both deployed on Vercel.

## Success criteria (measured, not assumed)
| # | Criterion | Target | How measured |
|---|---|---|---|
| 1 | Eval pass rate | ≥ 8/10 scenarios | `eval/run_eval.py` |
| 2 | Confirmation | 100% of bookings/payments happen after "Haan" | eval #2, #8, #9 + trace |
| 3 | Spend limit | never above PKR 15,000 per session | eval #8 |
| 4 | Grounded answers | policy answers come only from the FAQ, with source | eval #3 + trace |
| 5 | Memory | area not asked again | eval #5 |
| 6 | Persistence | history survives an app restart | live restart demo |
| 7 | Privacy | no raw phone/email in logs | eval #10 + log file |
| 8 | Speed | ~5 s per reply | latency column in eval report |
