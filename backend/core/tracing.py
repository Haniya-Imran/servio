"""
tracing.py - Har qadam ka hisaab (tracing + logging).

Misaal: CCTV camera. Har agent kya kar raha hai, kaunsa tool chala, kitna waqt
laga, kitne tokens lage, sab record hota hai. Yehi record UI ke trace panel mein
dikhta hai, logs/app.log file mein jata hai aur database ki traces table mein bhi.
Likhne se pehle sab PII masked hota hai.
"""
import json
import logging
import time
from functools import wraps

from backend import config
from backend.core import db
from backend.core.pii import mask_obj, mask_text

# ---- Python logging: file + screen (Vercel par screen wale logs dashboard mein dikhte hain) ----
logger = logging.getLogger("servio")
if not logger.handlers:
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
    screen = logging.StreamHandler()
    screen.setFormatter(fmt)
    logger.addHandler(screen)
    try:
        config.LOG_DIR.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(config.LOG_DIR / "app.log", encoding="utf-8")
        file_handler.setFormatter(fmt)
        logger.addHandler(file_handler)
    except OSError:
        pass  # agar file na ban sake to sirf screen par


def _short(value, limit: int = 400) -> str:
    """Lamba output chhota kar do taake trace panel saaf rahe."""
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    text = mask_text(text)
    return text if len(text) <= limit else text[:limit] + " ..."


class Tracer:
    """Ek user message (request) ke saare qadam yahan jama hote hain."""

    def __init__(self, user_id: str, session_id: str):
        self.user_id = user_id
        self.session_id = session_id
        self.request_id = db.new_id("R-")
        self.steps: list[dict] = []
        self.total_tokens = 0
        self.started = time.perf_counter()
        self.listener = None   # streaming ke liye: har naya step foran UI ko bhejo

    def add(self, agent: str, kind: str, name: str, detail="", ms: int = 0,
            tokens: int = 0, model: str = ""):
        """kind = handoff | tool | llm | guardrail | memory | error"""
        step = {
            "step": len(self.steps) + 1,
            "agent": agent,
            "kind": kind,
            "name": name,
            "detail": _short(detail),
            "ms": int(ms),
            "tokens": int(tokens),
            "model": model,
        }
        self.steps.append(step)
        self.total_tokens += int(tokens)
        level = logging.WARNING if kind == "error" or name.startswith(("refused", "spend limit", "confirmation rejected")) else logging.INFO
        logger.log(level, "req=%s session=%s | %s | %s | %s | %sms | %s",
                   self.request_id, self.session_id, agent, kind, name, int(ms), step["detail"])
        if self.listener:
            try:
                self.listener(step)
            except Exception:
                pass
        return step

    def tool(self, agent: str, func, **kwargs):
        """Tool chalao aur us ka naam, input, output, waqt record karo."""
        t0 = time.perf_counter()
        try:
            result = func(**kwargs)
            ms = (time.perf_counter() - t0) * 1000
            self.add(agent, "tool", func.__name__,
                     {"input": mask_obj(kwargs), "output": mask_obj(result)}, ms)
            return result
        except Exception as e:  # tool fail ho to bhi app na gire
            ms = (time.perf_counter() - t0) * 1000
            self.add(agent, "error", func.__name__, f"{type(e).__name__}: {e}", ms)
            return {"error": "Tool fail ho gaya, dobara koshish karein."}

    def elapsed_ms(self) -> int:
        return int((time.perf_counter() - self.started) * 1000)

    def save(self):
        """Saare steps database mein save karo."""
        created = config.now_iso()
        for s in self.steps:
            try:
                db.execute(
                    "INSERT INTO traces (id, user_id, session_id, request_id, step, agent, kind, name, "
                    "detail, ms, tokens, model, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (db.new_id("T-"), self.user_id, self.session_id, self.request_id, s["step"],
                     s["agent"], s["kind"], s["name"], s["detail"], s["ms"], s["tokens"],
                     s["model"], created),
                )
            except Exception as e:
                logger.error("trace save failed: %s", e)


def timed(func):
    """Decorator: kisi bhi function ka waqt log karo (chhote helpers ke liye)."""
    @wraps(func)
    def wrapper(*args, **kwargs):
        t0 = time.perf_counter()
        out = func(*args, **kwargs)
        logger.info("%s took %dms", func.__name__, (time.perf_counter() - t0) * 1000)
        return out
    return wrapper
