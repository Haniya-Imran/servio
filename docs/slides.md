# Servio: 8 slides (content)

## 1. Title
**Servio**: your Sahulat concierge
Multi-agent AI that books home and health services in Roman Urdu or English
FemHack 2026 · AI&DS Final · Option 4 · **Built by Haniya Imran**

## 2. Problem
- 12% of bookings are no-shows and 12% are cancelled (8,073 bookings)
- The same support questions keep coming back: "Where is my plumber?", "Bill payment failed"
- 3 languages: Urdu 424 · Roman Urdu 375 · English 401 customers
- 25% of bookings already come through an AI assistant, so the demand is real

## 3. Solution
One chat with 5 agents:
- Orchestrator (receptionist) routes each message to Home Services, Health Appointments, Policy & Support or Payment
- Login, so every user sees only their own history
- Area from a list or 📍 automatic location
- Groq runs first and Gemini takes over automatically when Groq is busy

## 4. Architecture
(docs/architecture.png)
Frontend → FastAPI → Guardrail → Orchestrator (LangGraph) → agents → tools → confirm executor → SQLite/Neon + traces

## 5. AI component
- **Agents and tools:** 4 specialists, 9 tools, clear handoffs
- **Guardrails in code:** the LLM has no charge tool; `/api/confirm` checks the action ID, the PKR 15,000 limit, the balance and the slot
- **RAG:** BM25 search over the FAQ; answers come with a source or say "not sure"
- **Memory:** area, language and last service per session, plus DB history
- **Hybrid:** the LLM understands and replies; rules protect money, safety and data, with a fallback when the LLM is down

## 6. Evaluation
- 10 scenarios: happy paths, missing info, memory, conflict, invalid input, spend limit, injection, PII
- **Pass rate: X/10** (from eval/eval_report.md)
- Latency, tokens and cost per scenario (table)
- Failures are reported honestly, with the reason

## 7. Demo screenshots
Chat + confirmation card · live trace panel · booking history after restart · masked log

## 8. Limitations and what's next
- No gender in provider data, so the female-provider request can't be filtered yet
- Simulated wallet, so a real gateway is next (Raast / JazzCash)
- WhatsApp channel, Urdu-script voice input, bill payments
- Real provider availability API
