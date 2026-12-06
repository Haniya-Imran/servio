# Viva guide: har file aasan alfaaz mein

Rule: "har line samjha sakna" zaroori hai. Yeh guide har file ka kaam, ek misaal ke saath, batati hai.

## Request ka safar (ek message ka poora raasta)
1. User likhta hai: "DHA mein kal AC repair chahiye". `public/app.js` isay `/api/chat` par bhejta hai (login token ke saath).
2. `api/index.py` token check karta hai (`auth.verify_token`), phir `service.handle_message` ko bulata hai.
3. `service.py` database se session (memory) aur pichli 8 baatein nikaalta hai, phir LangGraph `GRAPH.invoke(state)` chalata hai.
4. **guard** node (`guardrails.check_input`): injection ya kisi aur ka data maanga gaya ho to message yahin ruk jata hai.
5. **orchestrator** node: LLM se intent poochta hai (JSON). Jawab "home" aaye to Home Services Agent ko handoff hota hai. Area "DHA" memory mein save hota hai.
6. **Home agent** (`booking_base.run`): LLM `search_providers` tool chalata hai, providers.json aur availability.csv se asli providers aur slots aate hain, aur LLM unhi se jawab likhta hai.
7. Jab user time chun le, LLM `propose_booking` chalata hai. Is se sirf parchi banti hai, booking nahi. Parchi session mein `pending` ban kar save hoti hai aur UI mein confirmation card dikhta hai.
8. User "Haan, confirm" dabata hai, request `/api/confirm` par jati hai, aur `service.confirm_action` yeh check karta hai: action_id match hai? spend limit theek hai? balance kaafi hai? slot ab bhi khaali hai? Sab theek ho to `create_booking` aur `wallet_charge` chalte hain.
9. Har qadam `Tracer` record karta hai (PII masked), aur yeh record UI trace panel, `logs/app.log` aur `traces` table mein jata hai.

## Files
| File | Kaam | Misaal |
|---|---|---|
| `backend/config.py` | Keys, limits, database, "aaj" ki date | Switch board |
| `backend/core/db.py` | Tables banana; SQLite ya Postgres dono ke liye ek code (`?` → `%s`) | School register |
| `backend/core/auth.py` | Signup/login: PBKDF2 hash + salt; token = user_id.expiry.HMAC | Building ka gate pass |
| `backend/core/guardrails.py` | Injection/doosre ka data rokna, zubaan pehchanna, spend limit | Chowkidaar + khazanchi |
| `backend/core/pii.py` | Phone/email/CNIC ko regex se mask karna | Bank statement par "****1234" |
| `backend/core/tracing.py` | Har step record karna: agent, tool, input/output, ms, tokens | CCTV camera |
| `backend/core/memory.py` | Session (area, zubaan, kharcha, parchi) + messages | Dukandaar ki yaaddasht |
| `backend/core/llm.py` | Groq pehle; 429/timeout par Gemini, 60s cooldown | Do dukaanein |
| `backend/tools/providers.py` | Area/service ke naam theek karna, providers + khaali slots | Mohalle ki directory |
| `backend/tools/bookings.py` | propose (parchi) vs create (asal), cancel, lookup, ticket | Clinic ka register |
| `backend/tools/policy.py` | FAQ ke tukre + BM25 search (Roman Urdu synonyms ke saath) | Kitaab ki fehrist |
| `backend/tools/wallet.py` | Nakli wallet: charge (balance kabhi minus nahi), refund | Gullak |
| `backend/agents/common.py` | Tool loop: LLM sochta hai → tool → natija → phir sochta hai | Office ka common room |
| `backend/agents/booking_base.py` | Home + Health ka shared dimaagh + LLM band ho to fallback | Ek hi training, do departments |
| `backend/agents/orchestrator.py` | LangGraph naqsha + router (LLM, warna keywords) | Hotel receptionist |
| `backend/agents/policy_agent.py` | Sirf FAQ se jawab, booking lookup, cancel, ticket | Rule book wali baji |
| `backend/agents/payment_agent.py` | Balance/kharcha batata hai, chat se paise nahi kaat sakta | Khazanchi |
| `backend/service.py` | handle_message + confirm_action (paise sirf yahan kat'te hain) | Manager |
| `api/index.py` | FastAPI endpoints + location → qareeb area | Waiter |
| `public/app.js` | UI ka dimaagh: login, chat, card, trace, history, 3D | Counter |
| `eval/run_eval.py` | 10 scenarios asli API par, pass/fail code se | Imtihaan |

## Likely sawal aur jawab
- **Orchestrator kaise decide karta hai?** LLM ko intents ki list dete hain aur woh JSON mein intent batata hai. LangGraph `add_conditional_edges` se us agent ke node par bhejta hai. LLM fail ho to `keyword_route` (regex) se faisla hota hai.
- **Confirmation sirf prompt mein hai ya code mein?** Code mein. LLM ke paas `wallet_charge` ya `create_booking` tool hai hi nahi. Woh sirf `propose_booking` bana sakta hai. Asal kaam `confirm_action` mein hota hai, aur sirf tab jab action_id session ki parchi se match kare. Parchi ek hi dafa use hoti hai.
- **Double booking kaise roki?** Do jagah: (1) `check_availability` booked slots hata deta hai, (2) database mein unique index `(provider_id, date, slot) WHERE status='Confirmed'`.
- **Spend limit?** `sessions.spent` + naya amount > 15,000 ho to `check_spend` mana kar deta hai, aur wallet ko haath nahi lagta (eval #8).
- **Hallucination kaise roki?** Policy jawab sirf `retrieve_policy` ke text se aata hai, source ke saath. Kuch na mile to "yakeen nahi, human support". Providers aur slots sirf tools se aate hain.
- **PII?** Log aur trace likhne se pehle `mask_text` chalta hai. Doosre customer ka data maangne wala message LLM tak pahunchta hi nahi.
- **Har user ki history alag kaise?** Har query mein `WHERE user_id = ?` hai, aur user_id token se aata hai, request body se nahi. Isliye koi doosre ka session ID bhej bhi de to 404 milta hai.
- **Groq busy ho to?** HTTP 429/503 ya timeout aane par usi waqt Gemini ko call hoti hai, aur Groq 60 second ke liye skip hota hai. Trace mein "groq failed → gemini reply" dikhta hai.
- **BM25 kyun, ChromaDB kyun nahi?** FAQ chhota hai (6 sections). BM25 tez hai aur koi bari library nahi chahiye, is liye Vercel par halka chalta hai. Roman Urdu ke liye synonym list hai.
- **Kya fail hua?** Eval report dekh kar imaandari se batayein, aur yeh bhi ke aage kya theek karengi.
