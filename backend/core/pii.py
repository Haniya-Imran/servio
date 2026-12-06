"""
pii.py - Zaati maloomat (PII) ko chhupana.

Misaal: jaise bank statement par card number "**** 1234" likha hota hai.
Logs aur traces mein likhne se PEHLE phone, email aur CNIC yahan se masked hote hain.
"""
import re

# 0300-1234567 / 03001234567 / +92 300 1234567
PHONE_RE = re.compile(r"(?:\+92[\s-]?|0)3\d{2}[\s-]?\d{7}")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
CNIC_RE = re.compile(r"\b\d{5}-?\d{7}-?\d\b")
CARD_RE = re.compile(r"\b(?:\d[ -]?){13,19}\b")


def mask_text(text) -> str:
    """Kisi bhi text mein se PII chhupa do."""
    if text is None:
        return ""
    s = str(text)
    s = EMAIL_RE.sub("***@***", s)
    s = CNIC_RE.sub("*****-*******-*", s)
    s = PHONE_RE.sub("03XX-XXXXXXX", s)
    s = CARD_RE.sub("****-CARD-****", s)
    return s


def mask_obj(obj):
    """Dictionary/list ke andar har text ko mask karo."""
    if isinstance(obj, dict):
        return {k: ("[hidden]" if k in ("password", "token") else mask_obj(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [mask_obj(v) for v in obj]
    if isinstance(obj, str):
        return mask_text(obj)
    return obj
