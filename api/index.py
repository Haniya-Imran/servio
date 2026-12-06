"""
api/index.py - FastAPI backend (Vercel isi file ko chalata hai).

Misaal: restaurant ka waiter. Frontend (customer) order deta hai -> waiter (API)
kitchen (agents) tak le jata hai -> khana (jawab) wapas laata hai.

Endpoints:
  POST /api/auth/signup, /api/auth/login, GET /api/auth/me
  POST /api/chat            (message -> agents -> reply + trace + confirmation card)
  POST /api/confirm         (Haan / Nahi)
  GET  /api/sessions, /api/sessions/{id}, POST /api/sessions
  GET  /api/dashboard       (history tab: bookings, wallet, tickets)
  GET  /api/areas, /api/health
Har endpoint (auth ke ilawa) ko login token chahiye.
"""
import json
import queue
import re
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # taake "backend" package mil jaye

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from backend import config
from backend.core import auth, db, memory
from backend.core.tracing import logger
from backend.tools import providers as prov
from backend import service

app = FastAPI(title="Servio API", version="1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

_db_ready = False


def ensure_db():
    global _db_ready
    if not _db_ready:
        db.init_db()
        _db_ready = True


@app.middleware("http")
async def db_middleware(request: Request, call_next):
    ensure_db()
    return await call_next(request)


@app.exception_handler(Exception)
async def unexpected(request: Request, exc: Exception):
    logger.exception("unhandled error on %s", request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Something went wrong on the server. Please try again."})


# ---------------- Request shapes (input validation) ----------------
class SignupIn(BaseModel):
    name: str = Field(..., max_length=60)
    email: str = Field(..., max_length=120)
    password: str = Field(..., max_length=100)


class LoginIn(BaseModel):
    email: str = Field(..., max_length=120)
    password: str = Field(..., max_length=100)


class ChatIn(BaseModel):
    message: str = Field(..., max_length=2000)
    session_id: str | None = None
    area: str | None = None


class ConfirmIn(BaseModel):
    session_id: str
    action_id: str
    decision: str  # "yes" / "no"


class DevIn(BaseModel):
    code: str = Field(default="", max_length=100)
    enable: bool = True


def is_dev(user: dict) -> bool:
    return (user.get("role") or "user") == "developer"


def hide_trace(out: dict, user: dict) -> dict:
    """Aam users ko agent activity (trace) nahi bheji jati; sirf developer view walon ko."""
    if not is_dev(user):
        out = {k: v for k, v in out.items() if k != "trace"}
    return out


class LocateIn(BaseModel):
    lat: float
    lng: float
    label: str | None = Field(default=None, max_length=300)   # browser se mila mohallay ka naam


def current_user(authorization: str = Header(default="")) -> dict:
    token = authorization.removeprefix("Bearer ").strip()
    try:
        return auth.verify_token(token)
    except auth.AuthError as e:
        raise HTTPException(status_code=401, detail=str(e))


# ---------------- Auth ----------------
@app.post("/api/auth/signup")
def signup(body: SignupIn):
    try:
        return auth.signup(body.name, body.email, body.password)
    except auth.AuthError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/auth/login")
def login(body: LoginIn):
    try:
        return auth.login(body.email, body.password)
    except auth.AuthError as e:
        raise HTTPException(status_code=401, detail=str(e))


@app.get("/api/auth/me")
def me(user=Depends(current_user)):
    return {"user_id": user["id"], "name": user["name"], "role": user.get("role") or "user"}


@app.post("/api/dev")
def developer_view(body: DevIn, user=Depends(current_user)):
    try:
        return {"role": auth.set_developer(user["id"], body.code, body.enable)}
    except auth.AuthError as e:
        raise HTTPException(status_code=403, detail=str(e))


# ---------------- Chat ----------------
@app.post("/api/chat")
def chat(body: ChatIn, user=Depends(current_user)):
    return hide_trace(service.handle_message(user, body.session_id, body.message, body.area), user)


FRIENDLY = {
    "search_providers": "Finding verified providers near you...",
    "check_availability": "Checking free time slots...",
    "propose_booking": "Preparing your booking for confirmation...",
    "retrieve_policy": "Reading Servio's policy...",
    "lookup_booking": "Looking up your booking...",
    "propose_cancel": "Preparing your cancellation...",
    "create_ticket": "Creating a support ticket...",
    "get_wallet_info": "Checking your wallet...",
    "list_my_bookings": "Getting your bookings...",
}


def friendly_status(step: dict) -> str | None:
    """Aam user ke liye seedha sa status (technical trace nahi)."""
    if step["kind"] == "tool":
        return FRIENDLY.get(step["name"], "Working on it...")
    if step["kind"] == "handoff" and "->" in step["name"]:
        target = step["name"].split("->")[-1].strip()
        return None if target == "Orchestrator" else f"Connecting you to the {target}..."
    if step["kind"] == "llm":
        return "Thinking..."
    if step["kind"] == "guardrail" and step["name"].startswith("refused"):
        return "Checking safety rules..."
    return None


def sse(event: str, data) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


@app.post("/api/chat/stream")
def chat_stream(body: ChatIn, user=Depends(current_user)):
    """Streaming jawab: pehle live status (agents kya kar rahe hain), phir jawab lafz ba lafz."""
    events: queue.Queue = queue.Queue()
    result: dict = {}
    dev = is_dev(user)

    def work():
        try:
            result["out"] = service.handle_message(user, body.session_id, body.message, body.area,
                                                   listener=lambda step: events.put(("step", step)))
        except Exception as e:   # aakhri hifazat
            logger.exception("stream failed")
            result["error"] = str(e)
        events.put(("end", None))

    threading.Thread(target=work, daemon=True).start()

    def generate():
        last = None
        while True:
            kind, step = events.get()
            if kind == "end":
                break
            text = friendly_status(step)
            if text and text != last:
                last = text
                yield sse("status", {"text": text})
            if dev:
                yield sse("trace", step)
        out = result.get("out")
        if not out:
            yield sse("error", {"message": "Something went wrong. Please try again."})
            return
        yield sse("start", {"session_id": out["session_id"]})
        for piece in re.findall(r"\S+\s*", out["reply"]):   # lafz ba lafz
            yield sse("token", {"t": piece})
            time.sleep(0.018)
        meta = {k: v for k, v in out.items() if k not in ("reply", "trace")}
        yield sse("done", meta)

    return StreamingResponse(generate(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/confirm")
def confirm(body: ConfirmIn, user=Depends(current_user)):
    if body.decision not in ("yes", "no"):
        raise HTTPException(status_code=400, detail="decision must be 'yes' or 'no'")
    return hide_trace(service.confirm_action(user, body.session_id, body.action_id, body.decision), user)


@app.get("/api/sessions")
def sessions(user=Depends(current_user)):
    return {"sessions": memory.list_sessions(user["id"])}


@app.post("/api/sessions")
def new_session(user=Depends(current_user)):
    return memory.create_session(user["id"])


@app.get("/api/sessions/{session_id}")
def session_detail(session_id: str, user=Depends(current_user)):
    s = memory.get_session(user["id"], session_id)
    if not s:
        raise HTTPException(status_code=404, detail="Chat not found")
    return {"session": {k: s[k] for k in ("id", "title", "area", "spent")},
            "pending": memory.get_pending(s),
            "messages": memory.all_messages(user["id"], session_id),
            "traces": [] if not is_dev(user) else db.query("SELECT request_id, step, agent, kind, name, detail, ms, tokens, model FROM traces "
                               "WHERE session_id = ? AND user_id = ? ORDER BY created_at DESC, step LIMIT 60",
                               (session_id, user["id"]))}


@app.delete("/api/sessions/{session_id}")
def delete_session(session_id: str, user=Depends(current_user)):
    if not memory.delete_session(user["id"], session_id):
        raise HTTPException(status_code=404, detail="Chat not found")
    return {"ok": True}


@app.get("/api/dashboard")
def dashboard(user=Depends(current_user)):
    return service.dashboard(user)


# ---------------- Location ----------------
# Har area ka andaazan markaz (center). Automatic location -> sab se qareeb area.
AREA_CENTERS = {
    "Clifton": (24.8138, 67.0300), "DHA": (24.7980, 67.0650), "FB Area": (24.9360, 67.0750),
    "Gulistan-e-Johar": (24.9180, 67.1300), "Gulshan-e-Iqbal": (24.9210, 67.0930),
    "Korangi": (24.8320, 67.1300), "Lyari": (24.8650, 66.9950), "Malir": (24.8930, 67.2000),
    "Nazimabad": (24.9120, 67.0300), "North Nazimabad": (24.9420, 67.0440), "PECHS": (24.8710, 67.0640),
    "Saddar": (24.8560, 67.0270),
}


@app.get("/api/areas")
def areas():
    """12 service areas + 270+ mohallay (search ke liye), har mohalla apne service area se juda."""
    return {"areas": prov.AREAS, "localities": prov.load_localities()}


@app.post("/api/locate")
def locate(body: LocateIn, user=Depends(current_user)):
    """Browser ki location -> qareeb tareen area. Exact location save NAHI hoti."""
    import math

    def km(a, b):
        dlat, dlng = math.radians(b[0] - a[0]), math.radians(b[1] - a[1])
        h = math.sin(dlat / 2) ** 2 + math.cos(math.radians(a[0])) * math.cos(math.radians(b[0])) * math.sin(dlng / 2) ** 2
        return 6371 * 2 * math.asin(math.sqrt(h))

    here = (body.lat, body.lng)
    name, dist = min(((n, km(here, c)) for n, c in AREA_CENTERS.items()), key=lambda x: x[1])
    if dist > 25:
        return {"area": None, "message": "You seem to be outside our Karachi service areas. Please pick your area from the list."}
    # Mohallay ka naam (jaise "Block 13-D, Gulshan-e-Iqbal") se service area mile to woh, warna qareeb tareen
    by_label = prov.normalize_area(body.label or "")
    return {"area": by_label or name, "matched_by": "place name" if by_label else "nearest area"}


@app.get("/api/health")
def health():
    return {"ok": True, "database": "postgres" if db.USE_POSTGRES else "sqlite",
            "groq_key": bool(config.GROQ_API_KEY), "gemini_key": bool(config.GEMINI_API_KEY),
            "today": config.today().isoformat()}


# ---------------- Frontend (laptop par; Vercel par static files khud serve hoti hain) ----------------
FRONTEND = Path(__file__).resolve().parent.parent / "public"


@app.get("/")
def home():
    return FileResponse(FRONTEND / "index.html")


@app.get("/{filename}")
def static_file(filename: str):
    path = (FRONTEND / filename).resolve()
    if path.parent != FRONTEND.resolve() or not path.is_file():
        raise HTTPException(status_code=404)
    return FileResponse(path)
