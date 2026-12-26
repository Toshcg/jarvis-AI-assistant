"""jarvis_usage.py - counts the AI requests made today for each brain and model, learns the daily limit from
quota errors, and keeps the last error of each brain. Keep it next to jarvis.py."""
import json
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

FILE = Path.home() / ".jarvis" / "usage.json"
_lock = threading.Lock()
CFG = {"models": lambda: [], "blocked": lambda name: False, "limit": 20}
LAST_ERROR = {}
_data = {"day": "", "counts": {}, "limits": {}, "tokens": {}}


def _today():
    """The current time in Pacific time, because Gemini's daily quota resets at midnight there."""
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("America/Los_Angeles"))
    except Exception:
        return datetime.now(timezone(timedelta(hours=-8)))


def _roll():
    day = _today().strftime("%Y-%m-%d")
    if _data["day"] != day:
        _data["day"], _data["counts"], _data["tokens"] = day, {}, {}


def _save():
    try:
        FILE.parent.mkdir(exist_ok=True)
        FILE.write_text(json.dumps(_data), encoding="utf-8")
    except OSError:
        pass


def init(models, blocked, default_limit):
    """models: a function giving the Gemini model names. blocked: a function telling if a model hit its limit."""
    CFG.update(models=models, blocked=blocked, limit=int(default_limit))
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    with _lock:
        _data.update(day=data.get("day", ""), counts=data.get("counts", {}), limits=data.get("limits", {}),
                     tokens=data.get("tokens", {}))
        _roll()


def count(key):
    """Add one request for a brain or model, for example 'gemini:gemini-3.8-flash' or 'openrouter'."""
    with _lock:
        _roll()
        _data["counts"][key] = _data["counts"].get(key, 0) + 1
        _save()


def add_tokens(key, tokens_in, tokens_out):
    """Add the tokens a brain used today, so a daily cap can protect your credit."""
    with _lock:
        _roll()
        entry = _data["tokens"].setdefault(key, {"in": 0, "out": 0})
        entry["in"] += int(tokens_in or 0)
        entry["out"] += int(tokens_out or 0)
        _save()


def tokens_today(key):
    with _lock:
        _roll()
        entry = _data["tokens"].get(key, {"in": 0, "out": 0})
        return entry["in"] + entry["out"]


def learn_limit(key, error_text):
    """A daily quota error names the real limit, for example quotaValue 20. Remember it."""
    found = re.search(r"quotaValue\W+(\d+)", error_text)
    if found:
        with _lock:
            _data["limits"][key] = int(found.group(1))
            _save()


def note_error(brain, text):
    LAST_ERROR[brain] = f"{time.strftime('%H:%M')}  {text}"


def snapshot():
    """Everything the usage panel needs."""
    with _lock:
        _roll()
        counts, limits = dict(_data["counts"]), dict(_data["limits"])
        tokens = {k: dict(v) for k, v in _data["tokens"].items()}
    now = _today()
    midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    minutes = int((midnight - now).total_seconds() // 60)
    models = []
    for name in CFG["models"]():
        key = "gemini:" + name
        models.append({"name": name, "used": counts.get(key, 0), "limit": limits.get(key, CFG["limit"]),
                       "blocked": bool(CFG["blocked"](name))})
    return {"models": models, "counts": counts, "tokens": tokens,
            "openrouter": counts.get("openrouter", 0), "local": counts.get("local", 0),
            "resets": f"{minutes // 60}h {minutes % 60}m", "errors": dict(LAST_ERROR)}