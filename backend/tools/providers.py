"""
providers.py - Provider dhoondna aur khaali slots dekhna.

Misaal: mohalle ki directory. "DHA mein AC wala chahiye" -> directory se DHA ke
verified AC walay, rating ke hisaab se upar se neeche, aur un ke khaali time.

Data: providers.json (180 providers) + provider_availability.csv (6-12 Dec slots).
Jo slot Servio mein book ho jaye, woh database se check ho kar "band" ho jata hai.
"""
import csv
import json
import re
from datetime import date, datetime, timedelta
from functools import lru_cache

from backend import config
from backend.core import db

AREAS = ["Clifton", "DHA", "FB Area", "Gulistan-e-Johar", "Gulshan-e-Iqbal", "Korangi", "Lyari",
         "Malir", "Nazimabad", "North Nazimabad", "PECHS", "Saddar"]

# Log area ko alag alag tareeqe se likhte hain: sab ko ek sahi naam par lana
AREA_ALIASES = {
    "north nazimabad": "North Nazimabad", "n nazimabad": "North Nazimabad", "n. nazimabad": "North Nazimabad",
    "gulshan e iqbal": "Gulshan-e-Iqbal", "gulshan-e-iqbal": "Gulshan-e-Iqbal", "gulshan": "Gulshan-e-Iqbal",
    "gulistan e johar": "Gulistan-e-Johar", "gulistan-e-johar": "Gulistan-e-Johar", "johar": "Gulistan-e-Johar",
    "fb area": "FB Area", "federal b area": "FB Area", "f.b area": "FB Area", "fb": "FB Area",
    "defence": "DHA", "dha": "DHA", "clifton": "Clifton", "korangi": "Korangi", "lyari": "Lyari",
    "malir": "Malir", "nazimabad": "Nazimabad", "pechs": "PECHS", "saddar": "Saddar", "sadar": "Saddar",
}

# Service ke aam naam (English + Roman Urdu) -> service_id
SERVICE_ALIASES = {
    "S001": ["ac repair", "ac service", "ac", "a.c", "air conditioner", "aircon"],
    "S002": ["electrician", "bijli wala", "bijli", "wiring", "electric"],
    "S003": ["plumber", "plumbing", "nalka", "pipe", "leak"],
    "S004": ["deep cleaning", "cleaning", "safai", "cleaner"],
    "S005": ["carpenter", "barhai", "furniture repair", "wood"],
    "S006": ["pest control", "pest", "keeray", "keere", "termite", "cockroach"],
    "S007": ["gp consultation", "gp", "doctor", "general physician", "consultation", "checkup", "check-up"],
    "S008": ["lab test at home", "lab test", "blood test", "test at home", "lab"],
    "S009": ["physiotherapy session", "physiotherapy", "physio"],
    "S010": ["dental check-up", "dental", "dentist", "daant", "teeth"],
    "S015": ["home tutor (math)", "math tutor", "maths tutor", "tutor", "home tutor"],
    "S016": ["quran tutor", "quran teacher", "qari", "quran"],
    "S017": ["coding class", "coding", "programming"],
}

SLOT_TIMES = ["09:00", "11:00", "13:00", "15:00", "17:00", "19:00"]


@lru_cache(maxsize=1)
def load_providers() -> list[dict]:
    with open(config.DATA_DIR / "providers.json", encoding="utf-8") as f:
        rows = json.load(f)
    for p in rows:
        p["areas"] = [a.strip() for a in p["areas_served"].split(";") if a.strip()]
    return rows


@lru_cache(maxsize=1)
def load_services() -> dict:
    with open(config.DATA_DIR / "services.csv", encoding="utf-8") as f:
        return {r["service_id"]: {**r, "min_price_pkr": int(r["min_price_pkr"]),
                                  "max_price_pkr": int(r["max_price_pkr"])} for r in csv.DictReader(f)}


@lru_cache(maxsize=1)
def load_availability() -> dict:
    """{(provider_id, date): [slots]}"""
    slots: dict = {}
    with open(config.DATA_DIR / "provider_availability.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            slots.setdefault((r["provider_id"], r["date"]), []).append(r["slot"])
    for k in slots:
        slots[k].sort()
    return slots


def provider_by_id(provider_id: str):
    pid = (provider_id or "").strip().upper()
    return next((p for p in load_providers() if p["provider_id"] == pid), None)


@lru_cache(maxsize=1)
def load_localities() -> list[dict]:
    """Karachi ke 270+ mohallay/blocks, har ek apne service area se juda (jaise Tariq Road -> PECHS)."""
    with open(config.DATA_DIR / "localities.json", encoding="utf-8") as f:
        return json.load(f)


def normalize_area(text: str):
    """'gulshan e iqbal', ' DHA ', 'Tariq Road' -> service area ka sahi naam. Na mile to None."""
    low = re.sub(r"\s+", " ", (text or "").lower().replace("-", " ")).strip()
    for loc in sorted(load_localities(), key=lambda l: len(l["name"]), reverse=True):   # lamba naam pehle
        name = re.sub(r"\s+", " ", loc["name"].lower().replace("-", " "))
        name = re.sub(r"\s*\(.*?\)", "", name).strip()
        if len(name) >= 4 and re.search(rf"\b{re.escape(name)}\b", low):
            return loc["area"]
    for alias in sorted(AREA_ALIASES, key=len, reverse=True):   # lamba naam pehle (north nazimabad > nazimabad)
        if re.search(rf"\b{re.escape(alias.replace('-', ' '))}\b", low):
            return AREA_ALIASES[alias]
    return None


def normalize_service(text: str):
    """'ac repair', 'plumber', 'doctor' -> service_id. Na mile to None."""
    low = (text or "").lower().strip()
    if low.upper() in load_services():
        return low.upper()
    best, best_len = None, 0
    for sid, names in SERVICE_ALIASES.items():
        for n in names:
            if re.search(rf"\b{re.escape(n)}\b", low) and len(n) > best_len:
                best, best_len = sid, len(n)
    return best


def parse_date(text: str):
    """'kal', 'tomorrow', '2026-12-09', '9 Dec' -> date. Samajh na aaye to None."""
    t = (text or "").strip().lower()
    base = config.today()
    if not t:
        return None
    if t in ("today", "aaj", "aj"):
        return base
    if t in ("tomorrow", "kal", "kl"):
        return base + timedelta(days=1)
    if t in ("day after tomorrow", "parson", "parsoon", "parso"):
        return base + timedelta(days=2)
    try:
        return date.fromisoformat(t[:10])
    except ValueError:
        pass
    for fmt in ("%d %b %Y", "%d %B %Y", "%b %d %Y", "%B %d %Y", "%d %b", "%d %B", "%b %d", "%B %d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            d = datetime.strptime(t.replace(",", ""), fmt)
            if "%Y" not in fmt:
                d = d.replace(year=base.year)
            return d.date()
        except ValueError:
            continue
    return None


def booked_slots(provider_id: str, day: str) -> set:
    rows = db.query("SELECT slot FROM bookings WHERE provider_id = ? AND date = ? AND status = 'Confirmed'",
                    (provider_id, day))
    return {r["slot"] for r in rows}


def _free_slots(provider_id: str, day: date) -> list[str]:
    slots = load_availability().get((provider_id, day.isoformat()), [])
    taken = booked_slots(provider_id, day.isoformat())
    free = [s for s in slots if s not in taken]
    if day == config.today():  # aaj ke guzre hue slots mat dikhao (1 ghanta pehle tak)
        now = datetime.now(config.PK_TZ)
        free = [s for s in free if int(s[:2]) > now.hour]
    return free


# ======================= TOOLS (agents yeh call karte hain) =======================

def search_providers(service: str, area: str, date: str = "", limit: int = 3) -> dict:
    """Area + service ke verified providers, rating ke order mein (top 3). date do to khaali slots bhi."""
    sid = normalize_service(service)
    if not sid:
        return {"error": f"Could not understand the service '{service}'.",
                "available_services": [s["service_name"] for s in load_services().values()
                                       if s["category"] in ("Home Services", "Health", "Education")]}
    canon_area = normalize_area(area)
    if not canon_area:
        return {"error": f"Area '{area}' is not in our service areas.", "areas": AREAS}

    day = None
    if date:
        day = parse_date(date)
        if not day:
            return {"error": f"Could not understand the date '{date}'. Format: 2026-12-09"}
        problem = date_problem(day)
        if problem:
            return {"error": problem}

    matches = [p for p in load_providers() if p["service_id"] == sid and canon_area in p["areas"]]
    verified = [p for p in matches if p["verified"]]
    pool = verified or matches   # verified na hon to baqi bhi, magar saaf likh kar
    pool = sorted(pool, key=lambda p: p["rating_avg"], reverse=True)

    results = []
    for p in pool:
        item = {
            "provider_id": p["provider_id"], "name": p["provider_name"], "rating": p["rating_avg"],
            "years_experience": p["years_experience"], "verified": p["verified"],
        }
        if day:
            item["free_slots"] = _free_slots(p["provider_id"], day)
            if not item["free_slots"]:
                continue
        results.append(item)
        if len(results) >= limit:
            break

    svc = load_services()[sid]
    return {
        "service_id": sid, "service": svc["service_name"], "category": svc["category"],
        "area": canon_area, "date": day.isoformat() if day else None,
        "price_range_pkr": f"{svc['min_price_pkr']:,} - {svc['max_price_pkr']:,}",
        "booking_fee_pkr": svc["min_price_pkr"],
        "only_unverified_available": bool(matches) and not verified,
        "providers": results,
        "note": "" if results else "No free provider found for this day/area. Try another day.",
    }


def check_availability(provider_id: str, date: str) -> dict:
    """Ek provider ke kisi din ke khaali slots."""
    p = provider_by_id(provider_id)
    if not p:
        return {"error": f"Provider {provider_id} not found."}
    day = parse_date(date)
    if not day:
        return {"error": f"Could not understand the date '{date}'."}
    problem = date_problem(day)
    if problem:
        return {"error": problem}
    return {"provider_id": p["provider_id"], "name": p["provider_name"], "date": day.isoformat(),
            "free_slots": _free_slots(p["provider_id"], day)}


def date_problem(day: date):
    """Purani date ya data ke bahar wali date par saaf message."""
    if day < config.today():
        return f"{day.isoformat()} has already passed. Choose today ({config.today().isoformat()}) or a later date."
    days = sorted({d for (_, d) in load_availability()})
    if day.isoformat() > days[-1]:
        return f"Slots are only available from {days[0]} to {days[-1]}."
    return None
