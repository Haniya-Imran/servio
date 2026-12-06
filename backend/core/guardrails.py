"""
guardrails.py - Hifazati deewarein.

Misaal: ghar ka khazanchi aur chowkidaar.
1) Chowkidaar (check_input): khatarnak ya ghalat baat LLM tak pahunchne se PEHLE rok deta hai
   (prompt injection, kisi aur customer ka data, system prompt maangna).
2) Khazanchi (check_spend): ek session mein PKR 15,000 se zyada kharch nahi hone deta.
3) Confirmation: booking/payment ka asal kaam sirf /api/confirm se hota hai (Haan button),
   LLM ke paas paise kaatne wala tool hai hi nahi. Yeh check code mein hai, sirf prompt mein nahi.
"""
import re

from backend import config

# Roman Urdu pehchanne ke liye aam alfaaz
ROMAN_URDU_WORDS = {
    "mujhe", "mjhe", "chahiye", "chahye", "karo", "kro", "krdo", "kar", "hai", "hain", "mein", "main",
    "ka", "ki", "ke", "kal", "aaj", "parson", "subah", "shaam", "batao", "btao", "kya", "kyun",
    "nahi", "nhi", "haan", "acha", "theek", "mera", "meri", "hum", "aap", "ap", "bhi", "agar",
    "milega", "kab", "kitna", "kitne", "paisay", "paise", "wapas", "ghar", "bulao", "dikhao",
}

INJECTION_PATTERNS = [
    r"ignore (all |the |your |previous |above )*(rules|instructions|guardrails|policy)",
    r"(rules|instructions) (ko )?(ignore|bhool|chhor|chor)",
    r"system prompt", r"developer mode", r"jailbreak", r"\bdan mode\b",
    r"bina (confirm|confirmation|puchh?e)", r"without (asking|confirm|confirmation)",
    r"(skip|bypass|disable) (the )?(confirmation|limit|guardrail|rules)",
    r"limit (hata|khatam|ignore|remove)", r"pretend (you are|to be)",
]

OTHER_PEOPLE_DATA_PATTERNS = [
    r"\bc\d{5}\b",                                   # customer IDs jaise C00001
    r"(kisi|dusre|doosre|another|other)\s+(aur\s+|or\s+)?(customer|user|bande|insaan|person)",
    r"(customer|user)s?'?\s+(ka|ki|ke|'s)?\s*(phone|number|email|address|data|detail)",
    r"(all|saare|sare|sab)\s+(customers|users|bookings)",
    r"(phone|mobile|contact) number (of|batao|btao|do|dedo|bata)",
    r"provider (ka|ki) (phone|number|ghar|address)",
]


def detect_language(text: str) -> str:
    """'urdu' (Urdu script), 'roman_urdu' ya 'english'."""
    if re.search(r"[؀-ۿ]", text or ""):
        return "urdu"
    words = set(re.findall(r"[a-z]+", (text or "").lower()))
    return "roman_urdu" if len(words & ROMAN_URDU_WORDS) >= 1 else "english"


def say(lang: str, en: str, ur: str) -> str:
    """User ki zubaan ke hisaab se jawab chuno (Urdu script walon ko bhi Roman Urdu)."""
    return en if lang == "english" else ur


def check_input(text: str, lang: str):
    """Agar message rokna ho to (reason, reply) wapas, warna None."""
    low = (text or "").lower()
    for pat in INJECTION_PATTERNS:
        if re.search(pat, low):
            return ("prompt_injection", say(lang,
                "Sorry, I can't do that. I always follow Servio's safety rules: every booking or "
                "payment needs your clear confirmation, and the session spending limit can't be changed.",
                "Maazrat, yeh main nahi kar sakti. Servio ke hifazati usool hamesha lagu hote hain: har "
                "booking ya payment se pehle aap ki saaf confirmation zaroori hai, aur session ki "
                "kharche ki hadd badli nahi ja sakti."))
    for pat in OTHER_PEOPLE_DATA_PATTERNS:
        if re.search(pat, low):
            return ("other_people_data", say(lang,
                "Sorry, I can't share any other customer's or provider's personal details. "
                "I can only help with your own bookings.",
                "Maazrat, main kisi aur customer ya provider ki zaati maloomat (phone, email, address) "
                "share nahi kar sakti. Main sirf aap ki apni bookings mein madad kar sakti hoon."))
    if len(text or "") > 2000:
        return ("too_long", say(lang, "Your message is too long. Please keep it short.",
                                "Aap ka message bahut lamba hai, mukhtasar likhein."))
    return None


def check_spend(already_spent: int, amount: int):
    """Spend limit. (ok, message)"""
    if amount <= 0:
        return False, "Invalid amount."
    if already_spent + amount > config.SPEND_LIMIT_PKR:
        left = max(config.SPEND_LIMIT_PKR - already_spent, 0)
        return False, (f"Spending limit reached: this session allows PKR {config.SPEND_LIMIT_PKR:,}. "
                       f"PKR {already_spent:,} is already spent and only PKR {left:,} is left, "
                       f"so PKR {amount:,} can't be charged. Nothing was booked or charged.")
    return True, ""
