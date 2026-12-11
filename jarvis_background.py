"""jarvis_background.py - things Jarvis does by itself: scheduled tasks, alerts and folder watching.
Keep it next to jarvis.py. Scheduled tasks run with the short remote tool list and never show pop-ups."""
import json
import re
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

DATA = Path.home() / ".jarvis"
TASKS_FILE = DATA / "tasks.json"
WATCH_FILE = DATA / "watches.json"
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
DENIED = "The user denied this request."
CTX = {"approve": None, "access": None, "notify": lambda text, phone=False: print(text), "run_prompt": None,
       "summarise": None, "online": None, "state": {}, "snapshot": dict, "settings": {}}
_lock = threading.RLock()
_RUNS = {"day": "", "count": 0}
_SEEN, _PENDING, _LAST, _FLAGS = {}, {}, {}, {}


def init(approve, access, notify, run_prompt, summarise, online, state, snapshot, settings):
    CTX.update(approve=approve, access=access, notify=notify, run_prompt=run_prompt, summarise=summarise,
               online=online, state=state, snapshot=snapshot, settings=settings)
    DATA.mkdir(exist_ok=True)


def _load(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _save(path, data):
    DATA.mkdir(exist_ok=True)
    path.write_text(json.dumps(data, indent=1), encoding="utf-8")


# ---------- UNDERSTANDING TIMES ----------
def _clock(text):
    """Find a time of day such as 8:30, 8am, 5 pm or 'at 8' in the text. Returns (hour, minute) or None."""
    m = (re.search(r"(\d{1,2}):(\d{2})\s*(am|pm)?", text) or re.search(r"(\d{1,2})()\s*(am|pm)", text)
         or re.search(r"\bat\s+(\d{1,2})()\s*(am|pm)?", text))
    if not m:
        return None
    hour, minute, ampm = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").lower()
    if ampm == "pm" and hour < 12:
        hour += 12
    if ampm == "am" and hour == 12:
        hour = 0
    return (hour, minute) if hour < 24 and minute < 60 else None


def _next_time(sched, after):
    """The next moment after 'after' that matches a daily or weekly schedule."""
    hour, minute = (int(x) for x in sched["time"].split(":"))
    for add in range(9):
        candidate = (after + timedelta(days=add)).replace(hour=hour, minute=minute, second=0, microsecond=0)
        if candidate > after and (not sched.get("days") or candidate.weekday() in sched["days"]):
            return candidate
    return after + timedelta(days=1)


def parse_when(text, now):
    """Understand phrases like 'in 30 minutes', 'every 2 hours', 'every day at 8:30', 'every monday at 7am',
    'tomorrow at 9' or 'on 2026-12-24 at 09:00'. Returns a schedule dict, or None."""
    t = text.lower().strip()
    m = re.search(r"\bin\s+(\d+)\s*(minute|min|hour|hr|day)s?\b", t)
    if m:
        n, unit = int(m.group(1)), m.group(2)
        delta = timedelta(minutes=n) if unit.startswith("min") else timedelta(hours=n) if unit in ("hour", "hr") else timedelta(days=n)
        return {"kind": "once", "next": (now + delta).isoformat(timespec="seconds")}
    m = re.search(r"\bevery\s+(\d+)\s*(minute|min|hour|hr)s?\b", t)
    if m:
        minutes = int(m.group(1)) * (1 if m.group(2).startswith("min") else 60)
        if minutes < 5:
            return None
        return {"kind": "interval", "minutes": minutes, "next": (now + timedelta(minutes=minutes)).isoformat(timespec="seconds")}
    at = _clock(t)
    if at is None:
        return None
    days = [i for i, d in enumerate(DAYS) if d in t]
    if "weekday" in t:
        days = [0, 1, 2, 3, 4]
    elif "weekend" in t:
        days = [5, 6]
    if "every" in t or "daily" in t:
        sched = {"kind": "weekly" if days else "daily", "time": f"{at[0]:02d}:{at[1]:02d}", "days": days}
        sched["next"] = _next_time(sched, now).isoformat(timespec="seconds")
        return sched
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    date = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", t)
    if date:
        day = datetime(int(date.group(1)), int(date.group(2)), int(date.group(3)))
    elif "tomorrow" in t:
        day = midnight + timedelta(days=1)
    elif days:
        day = next(midnight + timedelta(days=k) for k in range(8)
                   if (midnight + timedelta(days=k)).weekday() in days and midnight + timedelta(days=k, hours=at[0], minutes=at[1]) > now)
    else:
        day = midnight
    when = day.replace(hour=at[0], minute=at[1])
    if when <= now and not date and not days and "today" not in t:
        when += timedelta(days=1)
    return {"kind": "once", "next": when.isoformat(timespec="seconds")} if when > now else None


def _advance(task, now):
    if task["kind"] == "interval":
        return now + timedelta(minutes=task["minutes"])
    return _next_time(task, now)


# ---------- SCHEDULED TASKS ----------
def schedule_task(title: str, when: str, prompt: str):
    """Schedule something for Jarvis to do by itself later or on repeat, such as a morning briefing. when is plain English, for example 'every day at 8:00', 'every monday at 7:30', 'in 2 hours' or 'tomorrow at 9am'. prompt is what Jarvis should do when the time comes. Scheduled tasks can only search the web, check weather and news and read system info."""
    sched = parse_when(when, datetime.now())
    if sched is None:
        return "Error: I could not understand that time. Try 'every day at 8:00', 'in 2 hours' or 'tomorrow at 9am'."
    with _lock:
        tasks = _load(TASKS_FILE)
    if len(tasks) >= 20:
        return "Error: there are already 20 scheduled tasks. Cancel one first."
    question = (f"Schedule this task?\n\nTitle: {title}\nWhen: {when} (first run {sched['next'].replace('T', ' ')})\n\n"
                f"What Jarvis will do:\n{prompt}\n\nIt runs by itself while Jarvis is open, with web search, weather, "
                "news and system info only. Each run uses AI requests.")
    if not CTX["approve"](question):
        return DENIED
    with _lock:
        tasks = _load(TASKS_FILE)
        number = max([t["id"] for t in tasks] + [0]) + 1
        tasks.append({"id": number, "title": title[:60], "when": when[:80], "prompt": prompt[:600], **sched})
        _save(TASKS_FILE, tasks)
    return f"Scheduled task {number}. First run: {sched['next'].replace('T', ' ')}."


def list_tasks():
    """List the scheduled tasks with their next run time."""
    with _lock:
        rows = [f"{t['id']}. {t['title']} - {t['when']} - next: {t['next'].replace('T', ' ')}" for t in _load(TASKS_FILE)]
    return "\n".join(rows) or "There are no scheduled tasks."


def cancel_task(task_id: str):
    """Cancel a scheduled task by its number from list_tasks."""
    with _lock:
        tasks = _load(TASKS_FILE)
        left = [t for t in tasks if str(t["id"]) != task_id.strip()]
        if len(left) == len(tasks):
            return "Error: there is no task with that number."
        _save(TASKS_FILE, left)
    return "The task was cancelled."


def _run_task(task):
    settings = CTX["settings"]
    today = datetime.now().strftime("%Y-%m-%d")
    if _RUNS["day"] != today:
        _RUNS.update(day=today, count=0)
    if _RUNS["count"] >= settings.get("max_runs", 20):
        CTX["notify"](f"Task '{task['title']}' was skipped: the daily limit of task runs was reached.", False)
        return
    _RUNS["count"] += 1
    try:
        text = CTX["run_prompt"](task["prompt"])
    except Exception as error:
        text = f"The task failed: {error}"
    CTX["notify"](f"Task '{task['title']}':\n{text}", settings.get("tasks_phone", True))


def _tick_tasks():
    if not CTX["settings"].get("tasks", True):
        return
    now, due = datetime.now(), []
    with _lock:
        keep, changed = [], False
        for task in _load(TASKS_FILE):
            when = datetime.fromisoformat(task["next"])
            if when > now:
                keep.append(task)
                continue
            changed = True
            if (now - when).total_seconds() > 7200:
                CTX["notify"](f"Missed task '{task['title']}' (it was due {task['next'].replace('T', ' ')}).", False)
            else:
                due.append(dict(task))
            if task["kind"] != "once":
                task["next"] = _advance(task, now).isoformat(timespec="seconds")
                keep.append(task)
        if changed:
            _save(TASKS_FILE, keep)
    for task in due:
        threading.Thread(target=_run_task, args=(task,), daemon=True).start()


# ---------- FOLDER WATCHING ----------
def _scan(base):
    """Files up to 3 levels deep (at most 2000) as {relative path: (modified time, size)}."""
    found = {}

    def walk(folder, depth):
        try:
            entries = list(folder.iterdir())
        except OSError:
            return
        for entry in entries:
            if len(found) >= 2000:
                return
            name = entry.name
            if name.startswith((".", "~$")) or name.lower().endswith((".tmp", ".crdownload", ".part")):
                continue
            try:
                if entry.is_dir():
                    if depth < 3:
                        walk(entry, depth + 1)
                else:
                    info = entry.stat()
                    found[str(entry.relative_to(base))] = (info.st_mtime, info.st_size)
            except OSError:
                continue

    walk(base, 0)
    return found


def watch_folder(folder: str, summarise: str = "no"):
    """Tell the user when new files appear in a folder the user allowed. If summarise is yes, short summaries of new text, PDF and Word files are also given (this sends their content to the online AI unless Local only is on)."""
    path, why = CTX["access"].check(folder)
    if path is None or not path.is_dir():
        return "Error: " + (why or "that is not a folder.")
    want = summarise.strip().lower() == "yes"
    question = (f"Watch this folder?\n\n{path}\n\nJarvis will tell you when files appear or change there."
                + ("\n\nSummaries send the text of new files to the online AI unless Local only is on." if want else ""))
    if not CTX["approve"](question):
        return DENIED
    with _lock:
        watches = [w for w in _load(WATCH_FILE) if w["folder"] != str(path)]
        watches.append({"folder": str(path), "summarise": want})
        _save(WATCH_FILE, watches)
    _SEEN.pop(str(path), None)
    return f"Now watching {path}."


def list_watches():
    """List the folders Jarvis is watching."""
    rows = [f"{w['folder']}" + (" (with summaries)" if w.get("summarise") else "") for w in _load(WATCH_FILE)]
    return "\n".join(rows) or "No folders are being watched."


def stop_watching(folder: str):
    """Stop watching a folder."""
    wanted = folder.strip().lower()
    with _lock:
        watches = _load(WATCH_FILE)
        left = [w for w in watches if wanted not in (w["folder"].lower(), Path(w["folder"]).name.lower())]
        if len(left) == len(watches):
            return "Error: that folder is not being watched."
        _save(WATCH_FILE, left)
    return "Stopped watching."


def _announce_file(watch, full, name):
    text = f"New or changed file in {Path(watch['folder']).name}: {name}"
    if watch.get("summarise") and full.suffix.lower() in (".txt", ".md", ".pdf", ".docx", ".csv", ".xlsx"):
        try:
            summary = CTX["summarise"](full)
        except Exception:
            summary = ""
        if summary:
            text += "\nSummary: " + summary
    CTX["notify"](text, False)


def _tick_watches():
    for watch in _load(WATCH_FILE):
        folder = watch["folder"]
        path, _why = CTX["access"].check(folder)
        if path is None or not path.is_dir():
            continue                          # no longer allowed, or paused
        now = _scan(path)
        seen = _SEEN.get(folder)
        if seen is None:
            _SEEN[folder] = now               # the first scan only records what is already there
            continue
        pending = _PENDING.setdefault(folder, {})
        for name, info in now.items():
            if seen.get(name) == info:
                continue
            if pending.get(name) == info:     # unchanged on two scans in a row: it has finished writing
                seen[name] = info
                pending.pop(name, None)
                _announce_file(watch, path / name, name)
            else:
                pending[name] = info
        for name in [n for n in pending if n not in now]:
            pending.pop(name)


# ---------- ALERTS ----------
def _alert(key, text, cooldown=1800):
    if time.time() - _LAST.get(key, 0) < cooldown:
        return
    _LAST[key] = time.time()
    CTX["notify"]("ALERT: " + text, CTX["settings"].get("alerts_phone", False))


def _tick_alerts(tick):
    if not CTX["settings"].get("alerts", True):
        return
    d = CTX["snapshot"]() or {}
    history = d.get("history") or []
    if len(history) >= 40 and sum(history[-40:]) / 40 > 95:
        _alert("cpu", "The CPU has been above 95 percent for a while.")
    if d.get("mem_percent", 0) > 93:
        _alert("mem", f"Memory is {d['mem_percent']:.0f} percent full.")
    if d.get("disk_percent", 0) > 92:
        _alert("disk", f"The disk {d.get('disk_label', '')} is {d['disk_percent']:.0f} percent full.")
    try:
        import psutil
        battery = psutil.sensors_battery()
        if battery and not battery.power_plugged and battery.percent <= 20:
            _alert("battery", f"Battery is at {battery.percent:.0f} percent and not charging.",
                   900 if battery.percent <= 10 else 1800)
    except Exception:
        pass
    if tick % 2 == 0:
        up = CTX["online"]()
        if _FLAGS.get("online") is not None and up != _FLAGS["online"]:
            CTX["notify"]("ALERT: The internet connection is back." if up else "ALERT: The internet connection was lost.", False)
        _FLAGS["online"] = up
    gemini = CTX["state"].get("gemini")
    if gemini == "limit" and _FLAGS.get("gemini") != "limit":
        CTX["notify"]("ALERT: Gemini reached its free usage limit. Jarvis will use the other brains.", False)
    if gemini == "ok" and _FLAGS.get("gemini") == "limit":
        CTX["notify"]("Gemini is working again.", False)
    _FLAGS["gemini"] = gemini


def start():
    """Run the checks every 15 seconds in the background."""
    def loop():
        tick = 0
        while True:
            time.sleep(15)
            tick += 1
            for step in (_tick_tasks, lambda: _tick_alerts(tick), _tick_watches):
                try:
                    step()
                except Exception as error:
                    print("Background check failed:", error)

    threading.Thread(target=loop, daemon=True).start()


TOOLS = [schedule_task, list_tasks, cancel_task, watch_folder, list_watches, stop_watching]