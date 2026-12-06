"""
policy.py - FAQ se jawab dhoondna (RAG ka "R" = Retrieval).

Misaal: kitaab ki fehrist (index). Sawal aaya -> FAQ ke tukron mein se sab se
milta julta tukra nikala -> Policy Agent SIRF usi text se jawab deta hai.

Tareeqa: FAQ ko har bullet point ke tukre mein toda (section ke naam ke saath),
phir BM25 scoring (search engines wala purana, mazboot formula) se ranking.
Halka hai, koi bari library nahi chahiye, is liye Vercel par bhi tez chalta hai.
Roman Urdu alfaaz ko English mein badalte hain (paise wapas -> refund).
"""
import math
import re
from collections import Counter
from functools import lru_cache

from backend import config

# Roman Urdu / aam alfaaz -> FAQ ke English alfaaz
SYNONYMS = {
    "wapas": "refund", "wapsi": "refund", "paise": "refund payment", "paisay": "refund payment",
    "refund": "refund", "na": "not", "nahi": "not", "nhi": "not", "aaye": "arrive", "aaya": "arrive",
    "aya": "arrive", "aye": "arrive", "aata": "arrive", "late": "arrive", "noshow": "show",
    "cancel": "cancellation cancel", "mansookh": "cancellation", "reschedule": "reschedule",
    "badalna": "reschedule", "time": "slot", "fee": "fee", "jurmana": "fee",
    "price": "price pricing quote", "qeemat": "price quote", "zyada": "above charging",
    "overcharged": "charging above quote report", "overcharge": "charging above quote report",
    "kat": "deducted", "kate": "deducted", "katay": "deducted", "fail": "failed", "failed": "failed",
    "jazzcash": "jazzcash", "easypaisa": "easypaisa", "card": "card", "cash": "cash",
    "female": "female", "aurat": "female", "khatoon": "female", "lady": "female",
    "verified": "verified", "safe": "safety verified", "hifazat": "safety",
    "support": "support human", "insaan": "human", "timing": "hours", "ghante": "hours",
    "adhoora": "incomplete", "incomplete": "incomplete", "plumber": "provider", "electrician": "provider",
}

STOP = {"the", "a", "an", "is", "are", "to", "of", "and", "or", "for", "if", "in", "on", "my", "i", "me",
        "ka", "ki", "ke", "hai", "hain", "mein", "main", "kya", "ko", "se", "to", "agar", "milega", "do"}


def _tokens(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP]


@lru_cache(maxsize=1)
def load_chunks() -> list[dict]:
    """FAQ -> [{section, text}] (har bullet ek tukra)."""
    text = (config.DATA_DIR / "sahulat_policies_faq.md").read_text(encoding="utf-8")
    chunks, section = [], "General"
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("## "):
            section = line[3:].strip()
        elif line.startswith("- "):
            chunks.append({"section": section, "text": line[2:].strip()})
    for c in chunks:
        c["tokens"] = _tokens(c["section"] + " " + c["text"])
    return chunks


def _expand(question: str) -> list[str]:
    out = []
    for w in _tokens(question):
        out.append(w)
        if w in SYNONYMS:
            out.extend(SYNONYMS[w].split())
    return out


def retrieve_policy(question: str, top_k: int = 3) -> dict:
    """Sawal ke liye FAQ ke sab se behtar tukre (score ke saath)."""
    chunks = load_chunks()
    q = _expand(question)
    n = len(chunks)
    avg_len = sum(len(c["tokens"]) for c in chunks) / n
    df = Counter(t for c in chunks for t in set(c["tokens"]))
    k1, b = 1.5, 0.75
    scored = []
    for c in chunks:
        tf = Counter(c["tokens"])
        score = 0.0
        for t in q:
            if t not in tf:
                continue
            idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
            score += idf * tf[t] * (k1 + 1) / (tf[t] + k1 * (1 - b + b * len(c["tokens"]) / avg_len))
        scored.append((score, c))
    scored.sort(key=lambda x: x[0], reverse=True)
    hits = [{"section": c["section"], "text": c["text"], "score": round(s, 2)}
            for s, c in scored[:top_k] if s > 0.5]
    return {"source": "sahulat_policies_faq.md", "matches": hits,
            "found": bool(hits)}
