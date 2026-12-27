# ======================================================
#  jarvis_extra_pt2.py - extra tools for Jarvis (part 1)
#  Keep this file in the same folder as jarvis.py.
#  jarvis.py loads it and shares a few helpers with it.
# ======================================================
import json
import math
import platform
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import uuid
import webbrowser
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"
DENIED = "The user denied this request."

# Google News edition. Change gl and ceid to your country, for example KE and KE:en.
NEWS_EDITION = {"hl": "en-US", "gl": "US", "ceid": "US:en"}

# Jarvis's own private files: memory, reminders and the activity log.
DATA_DIR = Path.home() / ".jarvis"
DATA_DIR.mkdir(exist_ok=True)

CTX = {}                                  # helpers from jarvis.py, filled in by init()


def init(approve, safe_path, allowed_dir, notify, vision, home_place=""):
    """Called once by jarvis.py. Hands over the helpers and starts the reminder timer."""
    CTX.update(approve=approve, safe_path=safe_path, allowed_dir=allowed_dir,
               notify=notify, vision=vision, home_place=home_place)
    threading.Thread(target=_reminder_loop, daemon=True).start()


def need(module, pip_name):
    """Import an optional library, or explain how to install it."""
    try:
        return __import__(module)
    except ImportError:
        raise RuntimeError(f"Missing library. Run: python -m pip install {pip_name}")


def _to_int(value, default, low, high):
    try:
        return max(low, min(high, int(float(value))))
    except (TypeError, ValueError):
        return default


def _get_bytes(url, timeout=10):
    request = urllib.request.Request(url, headers={"User-Agent": "Jarvis/1.0"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def _get_json(url, timeout=10):
    return json.loads(_get_bytes(url, timeout))

# ---------- ACTIVITY LOG ----------
PRIVATE_TOOLS = {"read_clipboard", "write_clipboard", "remember", "forget", "list_memories"}
_log_lock = threading.Lock()


def log_activity(tool, args, result):
    """Add one line to the activity log. jarvis.py calls this after every tool runs."""
    try:
        if tool in PRIVATE_TOOLS:         # never store clipboard text or memories in the log
            shown_args, shown_result = "(hidden)", "(hidden)"
        else:
            shown_args = json.dumps(args, ensure_ascii=False)[:200]
            shown_result = str(result).replace("\n", " ")[:120]
        line = f"{datetime.now():%Y-%m-%d %H:%M:%S} | {tool} | {shown_args} | {shown_result}\n"
        with _log_lock, open(DATA_DIR / "activity.log", "a", encoding="utf-8") as f:
            f.write(line)
    except Exception:
        pass                              # logging must never break the agent


def show_activity(count: str = "15"):
    """Show the most recent actions Jarvis has taken, newest last."""
    path = DATA_DIR / "activity.log"
    if not path.exists():
        return "Nothing has been logged yet."
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return "\n".join(lines[-_to_int(count, 15, 1, 100):]) or "Nothing has been logged yet."

# ---------- LONG-TERM MEMORY ----------
MEMORY_FILE = DATA_DIR / "memory.json"


def _load_memory():
    try:
        return json.loads(MEMORY_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _save_memory(items):
    MEMORY_FILE.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")


def remember(fact: str):
    """Save a lasting fact about the user or their preferences, so it is remembered in future conversations."""
    fact = fact.strip()[:300]
    if not fact:
        return "Error: nothing to remember."
    items = _load_memory()
    if any(i["fact"].lower() == fact.lower() for i in items):
        return "I already knew that."
    # Approval stops a web page or file from planting false memories.
    if not CTX["approve"](f"Save this to Jarvis's long-term memory?\n\n{fact}"):
        return DENIED
    items.append({"fact": fact, "saved": f"{datetime.now():%Y-%m-%d}"})
    _save_memory(items[-200:])
    return "Saved."


def forget(text: str):
    """Delete saved memories that contain this text."""
    items = _load_memory()
    keep = [i for i in items if text.lower() not in i["fact"].lower()]
    removed = len(items) - len(keep)
    if removed == 0:
        return "I had nothing saved matching that."
    if not CTX["approve"](f"Delete {removed} saved memory item(s) containing '{text}'?"):
        return DENIED
    _save_memory(keep)
    return f"Deleted {removed} item(s)."


def list_memories():
    """List everything saved in long-term memory."""
    items = _load_memory()
    return "\n".join(f"- {i['fact']} (saved {i['saved']})" for i in items) or "Nothing saved yet."


def memory_prompt():
    """Text for the system message, so every brain knows the saved facts. Used by jarvis.py."""
    items = _load_memory()[-40:]
    if not items:
        return ""
    return "Saved facts about the user:\n" + "\n".join(f"- {i['fact']}" for i in items)

# ---------- DOCUMENTS ----------
TEXT_TYPES = {".txt", ".md", ".csv", ".json", ".log", ".py", ".html", ".xml", ".ini", ".yaml", ".yml"}


def _extract_text(path):
    """Return the text of a document. Raises an error for types we cannot read."""
    ext = path.suffix.lower()
    if ext in TEXT_TYPES:
        return path.read_text(errors="replace")
    if ext == ".pdf":
        reader = need("pypdf", "pypdf").PdfReader(str(path))
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    if ext == ".docx":
        doc = need("docx", "python-docx").Document(str(path))
        parts = [p.text for p in doc.paragraphs]
        for table in doc.tables:
            for row in table.rows:
                parts.append(" | ".join(cell.text for cell in row.cells))
        return "\n".join(parts)
    if ext == ".xlsx":
        book = need("openpyxl", "openpyxl").load_workbook(str(path), read_only=True, data_only=True)
        parts = []
        for sheet in book.worksheets:
            parts.append(f"Sheet: {sheet.title}")
            for n, row in enumerate(sheet.iter_rows(values_only=True)):
                if n >= 200:
                    parts.append("...")
                    break
                parts.append(" | ".join("" if v is None else str(v) for v in row))
        return "\n".join(parts)
    raise RuntimeError(f"I cannot read {ext} files yet.")


def read_document(filename: str):
    """Read a document from the allowed folder (pdf, docx, xlsx, csv, txt, md) and return its text."""
    path = CTX["safe_path"](filename)
    if path is None:
        return "Error: access outside the allowed folder is blocked."
    if not path.is_file():
        return "Error: file not found."
    text = _extract_text(path).strip()
    if not text:
        return "The document has no readable text. It may be a scanned image."
    note = f"\n\n[Cut off: the document has {len(text)} characters.]" if len(text) > 20000 else ""
    return text[:20000] + note

# ---------- SCREEN AND IMAGES ----------
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}


def _grab_screen():
    """Take a screenshot, save it in the allowed folder, and return its path."""
    mss = need("mss", "mss")
    folder = CTX["allowed_dir"] / "screenshots"
    folder.mkdir(exist_ok=True)
    path = folder / f"screenshot_{datetime.now():%Y%m%d_%H%M%S}.png"
    with mss.mss() as screen:
        screen.shot(output=str(path))
    return path


def take_screenshot():
    """Take a screenshot of the screen and save it in the allowed folder. Returns the file name."""
    if not CTX["approve"]("Take a screenshot of your screen and save it?"):
        return DENIED
    path = _grab_screen()
    return f"Saved {path.relative_to(CTX['allowed_dir'])}"


def look_at_screen(question: str):
    """Take a screenshot and answer a question about what is on the screen, for example what error is showing."""
    if not CTX["approve"]("Take a screenshot and send it to an online AI service to look at?\n\nIt will be uploaded to the first service that answers (Gemini, then Claude, Groq or OpenRouter)."):
        return DENIED
    path = _grab_screen()
    return CTX["vision"](path.read_bytes(), "image/png", question)


def describe_image(filename: str, question: str):
    """Look at an image file in the allowed folder (png, jpg, webp) and answer a question about it."""
    path = CTX["safe_path"](filename)
    if path is None:
        return "Error: access outside the allowed folder is blocked."
    if not path.is_file():
        return "Error: file not found."
    mime = IMAGE_TYPES.get(path.suffix.lower())
    if mime is None:
        return "Error: only png, jpg and webp images are supported."
    if path.stat().st_size > 15_000_000:
        return "Error: the image is too big (over 15 MB)."
    if not CTX["approve"](f"Send {path.name} to Gemini to look at?\n\nIt will be uploaded to Google."):
        return DENIED
    return CTX["vision"](path.read_bytes(), mime, question)

# ---------- SYSTEM INFO ----------
def system_info():
    """Report battery, CPU, memory, disk space, uptime, operating system and network address of this computer."""
    psutil = need("psutil", "psutil")
    memory = psutil.virtual_memory()
    disk = psutil.disk_usage(Path.home().anchor or "/")
    battery = psutil.sensors_battery()
    try:                                  # no data is sent: this only asks which address would be used
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(("8.8.8.8", 80))
        address = probe.getsockname()[0]
        probe.close()
    except OSError:
        address = "unknown (no network)"
    lines = [
        f"Operating system: {platform.platform()}",
        f"CPU: {psutil.cpu_percent(interval=0.5)}% busy, {psutil.cpu_count()} cores",
        f"Memory: {memory.percent}% used, {memory.available / 1e9:.1f} GB free of {memory.total / 1e9:.1f} GB",
        f"Disk: {disk.free / 1e9:.1f} GB free of {disk.total / 1e9:.1f} GB",
        f"Uptime: {(time.time() - psutil.boot_time()) / 3600:.1f} hours",
        f"Network address: {address}",
    ]
    if battery:
        state = "charging" if battery.power_plugged else "on battery"
        lines.insert(1, f"Battery: {battery.percent:.0f}%, {state}")
    else:
        lines.insert(1, "Battery: none found")
    return "\n".join(lines)

# ---------- REMINDERS AND TIMERS ----------
REMINDER_FILE = DATA_DIR / "reminders.json"
_reminder_lock = threading.Lock()


def _load_reminders():
    try:
        return json.loads(REMINDER_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _save_reminders(items):
    REMINDER_FILE.write_text(json.dumps(items), encoding="utf-8")


def _reminder_loop():
    """Runs in the background. Every 5 seconds it announces reminders that are due."""
    while True:
        time.sleep(5)
        try:
            now = time.time()
            with _reminder_lock:
                items = _load_reminders()
                due = [i for i in items if i["due"] <= now]
                if due:
                    _save_reminders([i for i in items if i["due"] > now])
            for item in due:
                late = " (it came due while Jarvis was closed)" if now - item["due"] > 120 else ""
                CTX["notify"](f"Reminder: {item['message']}{late}")
        except Exception:
            pass


def set_reminder(minutes: str, message: str):
    """Set a reminder or timer that is spoken after a number of minutes. For a clock time, work out the minutes from the current time in the system message."""
    try:
        wait = float(minutes)
    except ValueError:
        return "Error: minutes must be a number."
    if not 0 < wait <= 60 * 24 * 30:
        return "Error: minutes must be between 0 and 43200."
    due = time.time() + wait * 60
    with _reminder_lock:
        items = _load_reminders()
        items.append({"due": due, "message": message.strip()[:200] or "Time is up."})
        _save_reminders(items)
    return f"Reminder set for {datetime.fromtimestamp(due):%H:%M on %d %b}."


def list_reminders():
    """List the reminders that are waiting."""
    with _reminder_lock:
        items = _load_reminders()
    lines = [f"- {datetime.fromtimestamp(i['due']):%d %b %H:%M}: {i['message']}" for i in items]
    return "\n".join(lines) or "No reminders are waiting."


def cancel_reminder(text: str):
    """Cancel reminders whose message contains this text."""
    with _reminder_lock:
        items = _load_reminders()
        keep = [i for i in items if text.lower() not in i["message"].lower()]
        _save_reminders(keep)
    return f"Cancelled {len(items) - len(keep)} reminder(s)."

# ---------- CLIPBOARD ----------
def read_clipboard():
    """Read the text currently on the clipboard."""
    pyperclip = need("pyperclip", "pyperclip")
    if not CTX["approve"]("Let Jarvis read what is on your clipboard?"):
        return DENIED
    return pyperclip.paste()[:5000] or "(the clipboard is empty)"


def write_clipboard(text: str):
    """Put text on the clipboard so the user can paste it."""
    pyperclip = need("pyperclip", "pyperclip")
    if not CTX["approve"](f"Put this on your clipboard?\n\n{text[:300]}"):
        return DENIED
    pyperclip.copy(text)
    return "Copied to the clipboard."

# ---------- WEATHER AND NEWS ----------
WEATHER_CODES = {
    0: "clear sky", 1: "mainly clear", 2: "partly cloudy", 3: "overcast",
    45: "fog", 48: "freezing fog", 51: "light drizzle", 53: "drizzle", 55: "heavy drizzle",
    61: "light rain", 63: "rain", 65: "heavy rain", 71: "light snow", 73: "snow", 75: "heavy snow",
    80: "rain showers", 81: "heavy rain showers", 82: "violent rain showers",
    95: "thunderstorm", 96: "thunderstorm with hail", 99: "severe thunderstorm with hail",
}


def get_weather(place: str = ""):
    """Get the current weather and a 3 day forecast for a town or city, for example Nairobi."""
    place = place.strip() or CTX.get("home_place", "")
    if not place:
        return "Error: tell me which place, or set HOME_PLACE in the settings."
    geo = _get_json("https://geocoding-api.open-meteo.com/v1/search?"
                    + urllib.parse.urlencode({"name": place, "count": 1}))
    found = (geo.get("results") or [None])[0]
    if not found:
        return f"I could not find a place called {place}."
    query = urllib.parse.urlencode({
        "latitude": found["latitude"], "longitude": found["longitude"],
        "current": "temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "timezone": "auto", "forecast_days": 3,
    })
    data = _get_json("https://api.open-meteo.com/v1/forecast?" + query)
    now = data["current"]
    lines = [f"Weather in {found['name']}, {found.get('country', '')}: {now['temperature_2m']} degrees C, "
             f"{WEATHER_CODES.get(now['weather_code'], 'unknown conditions')}, "
             f"humidity {now['relative_humidity_2m']}%, wind {now['wind_speed_10m']} km/h."]
    daily = data["daily"]
    for i, day in enumerate(daily["time"]):
        lines.append(f"{day}: {WEATHER_CODES.get(daily['weather_code'][i], 'unknown')}, "
                     f"{daily['temperature_2m_min'][i]} to {daily['temperature_2m_max'][i]} degrees C, "
                     f"rain chance {daily['precipitation_probability_max'][i]}%")
    return "\n".join(lines)


def get_news(topic: str = ""):
    """Get the latest news headlines, optionally about a topic."""
    topic = topic.strip()
    if topic:
        url = "https://news.google.com/rss/search?" + urllib.parse.urlencode({"q": topic, **NEWS_EDITION})
    else:
        url = "https://feeds.bbci.co.uk/news/world/rss.xml"
    items = ET.fromstring(_get_bytes(url)).findall(".//item")[:6]
    lines = [f"- {(i.findtext('title') or '').strip()} ({(i.findtext('pubDate') or '')[:16]})" for i in items]
    return "\n".join(lines) or "No headlines found."

# ---------- FILE ORGANIZER ----------
def list_files(folder: str = ""):
    """List the files and folders inside the allowed folder, or inside one of its subfolders."""
    root = CTX["allowed_dir"].resolve()
    base = CTX["safe_path"](folder) if folder.strip() else root
    if base is None or not base.is_dir():
        return "Error: folder not found."
    lines = []
    for p in sorted(base.rglob("*")):
        relative = p.relative_to(root)
        if relative.parts[0] == "_trash":
            continue
        size = "folder" if p.is_dir() else f"{p.stat().st_size} bytes"
        lines.append(f"{relative.as_posix()}  ({size})")
        if len(lines) >= 200:
            lines.append("...more files not shown")
            break
    return "\n".join(lines) or "(empty)"


def _two_paths(source, destination):
    src, dst = CTX["safe_path"](source), CTX["safe_path"](destination)
    if src is None or dst is None:
        return None, None, "Error: access outside the allowed folder is blocked."
    if not src.exists():
        return None, None, "Error: the source does not exist."
    if dst.exists():
        return None, None, "Error: the destination already exists. Choose another name."
    return src, dst, ""


def make_folder(name: str):
    """Create a folder inside the allowed folder."""
    path = CTX["safe_path"](name)
    if path is None:
        return "Error: access outside the allowed folder is blocked."
    if not CTX["approve"](f"Create the folder {name}?"):
        return DENIED
    path.mkdir(parents=True, exist_ok=True)
    return f"Created {name}."


def move_file(source: str, destination: str):
    """Move or rename a file or folder inside the allowed folder."""
    src, dst, error = _two_paths(source, destination)
    if error:
        return error
    if not CTX["approve"](f"Move {source} to {destination}?"):
        return DENIED
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dst))
    return f"Moved {source} to {destination}."


def copy_file(source: str, destination: str):
    """Copy a file or folder inside the allowed folder."""
    src, dst, error = _two_paths(source, destination)
    if error:
        return error
    if not CTX["approve"](f"Copy {source} to {destination}?"):
        return DENIED
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(src, dst)
    else:
        shutil.copy2(src, dst)
    return f"Copied {source} to {destination}."


def delete_file(filename: str):
    """Delete a file or folder by moving it into the _trash folder, so it can be recovered."""
    path = CTX["safe_path"](filename)
    if path is None or not path.exists():
        return "Error: file not found."
    if not CTX["approve"](f"Move {filename} to the _trash folder?"):
        return DENIED
    trash = CTX["allowed_dir"] / "_trash"
    trash.mkdir(exist_ok=True)
    shutil.move(str(path), str(trash / f"{datetime.now():%Y%m%d_%H%M%S}_{path.name}"))
    return f"Moved {filename} to _trash. It can be recovered from there."

# ---------- SAFE COMMANDS ----------
HOST_PATTERN = re.compile(r"^[A-Za-z0-9.:-]{1,253}$")

# name: (takes a host?, function that builds the command). Add your own here, with care.
if IS_WINDOWS:
    COMMANDS = {
        "ping": (True, lambda h: ["ping", "-n", "4", h]),
        "nslookup": (True, lambda h: ["nslookup", h]),
        "tracert": (True, lambda h: ["tracert", "-d", "-h", "15", h]),
        "ipconfig": (False, lambda: ["ipconfig"]),
        "hostname": (False, lambda: ["hostname"]),
        "whoami": (False, lambda: ["whoami"]),
    }
else:
    COMMANDS = {
        "ping": (True, lambda h: ["ping", "-c", "4", h]),
        "ifconfig": (False, lambda: ["ifconfig"]),
        "nslookup": (True, lambda h: ["nslookup", h]),
        "traceroute": (True, lambda h: ["traceroute", "-n", "-m", "15", h]),
        "ip": (False, lambda: ["ip", "addr"]),
        "hostname": (False, lambda: ["hostname"]),
        "whoami": (False, lambda: ["whoami"]),
        "uname": (False, lambda: ["uname", "-a"]),
        "df": (False, lambda: ["df", "-h"]),
        "uptime": (False, lambda: ["uptime"]),
    }


def run_safe_command(command: str):
    """Run one allowed network or system command."""
    parts = command.strip().split()
    if not parts or parts[0].lower() not in COMMANDS:
        return "Error: that command is not on the allowed list. Allowed: " + ", ".join(COMMANDS)
    takes_host, build = COMMANDS[parts[0].lower()]
    if takes_host:
        if len(parts) != 2 or parts[1].startswith("-") or not HOST_PATTERN.match(parts[1]):
            return f"Error: use the form '{parts[0]} example.com' with a plain host name or address."
        args = build(parts[1])
    else:
        if len(parts) != 1:
            return f"Error: {parts[0]} takes no arguments."
        args = build()
    if shutil.which(args[0]) is None:
        return f"Error: {args[0]} is not installed on this computer."
    if not CTX["approve"]("Run this command?\n\n" + " ".join(args)):
        return DENIED
    flags = subprocess.CREATE_NO_WINDOW if IS_WINDOWS else 0
    try:
        result = subprocess.run(args, capture_output=True, text=True, errors="replace",
                                timeout=25, creationflags=flags)
    except subprocess.TimeoutExpired:
        return "Error: the command took too long and was stopped."
    return ((result.stdout or "") + (result.stderr or "")).strip()[:4000] or "(no output)"


run_safe_command.__doc__ = ("Run one allowed network or system command. Allowed: " + ", ".join(COMMANDS)
                            + ". Use the form 'ping example.com'.")

# ---------- SEARCH YOUR NOTES ----------
STOPWORDS = {"the", "and", "for", "are", "was", "with", "that", "this", "from", "have", "what",
             "when", "where", "which", "about", "your", "you", "how", "can", "not", "but", "all"}
_index = {"stamp": None, "chunks": []}


def _words(text):
    return [w for w in re.findall(r"[a-z0-9]{3,}", text.lower()) if w not in STOPWORDS]


def _build_index():
    """Read every document in the allowed folder into small passages. Rebuilt only when files change."""
    root = CTX["allowed_dir"].resolve()
    readable = TEXT_TYPES | {".pdf", ".docx", ".xlsx"}
    files = [p for p in root.rglob("*")
             if p.is_file() and p.relative_to(root).parts[0] not in ("_trash", "screenshots")
             and p.suffix.lower() in readable]
    stamp = tuple(sorted((str(p), p.stat().st_mtime) for p in files))
    if stamp == _index["stamp"]:
        return _index["chunks"]
    chunks = []
    for p in files:
        try:
            text = _extract_text(p)[:200000]
        except Exception:
            continue
        name, current = p.relative_to(root).as_posix(), ""
        for paragraph in re.split(r"\n\s*\n", text):
            paragraph = paragraph.strip()
            if current and len(current) + len(paragraph) > 600:
                chunks.append((name, current))
                current = ""
            current = (current + " " + paragraph).strip()
        if current:
            chunks.append((name, current))
    _index.update(stamp=stamp, chunks=chunks)
    return chunks


def search_notes(query: str):
    """Search the text of all documents in the allowed folder and return the best matching passages with their file names."""
    wanted = set(_words(query))
    if not wanted:
        return "Error: give me some words to search for."
    chunks = _build_index()
    if not chunks:
        return "There are no readable documents in the allowed folder yet."
    word_lists = [_words(text) for _, text in chunks]
    word_sets = [set(w) for w in word_lists]
    total = len(chunks)
    rarity = {w: math.log(1 + total / max(1, sum(1 for s in word_sets if w in s))) for w in wanted}
    scored = []
    for (name, text), words in zip(chunks, word_lists):
        score = sum((1 + math.log(words.count(w))) * rarity[w] for w in wanted if w in words)
        if score > 0:
            scored.append((score, name, text))
    scored.sort(reverse=True)
    best = [f"[{name}] {text[:400]}" for _, name, text in scored[:5]]
    return "\n\n".join(best) or "I found nothing matching that in your documents."

# ---------- EMAIL AND CALENDAR DRAFTS ----------
def draft_email(to: str, subject: str, body: str):
    """Open the default mail app with a draft ready to review. The user reads it and sends it themselves."""
    if not CTX["approve"](f"Open an email draft to {to}?\n\nSubject: {subject}\n\n{body[:300]}"):
        return DENIED
    url = ("mailto:" + urllib.parse.quote(to) + "?subject=" + urllib.parse.quote(subject)
           + "&body=" + urllib.parse.quote(body[:1500]))
    webbrowser.open(url)
    return "The draft is open in the mail app. The user must review it and press send."


def _ics_text(text):
    """Escape text for a calendar file."""
    backslash = chr(92)
    text = text.replace(backslash, backslash * 2)
    for char in (";", ","):
        text = text.replace(char, backslash + char)
    return text.replace(chr(10), backslash + "n")


def create_calendar_event(title: str, start: str, minutes: str = "60", details: str = ""):
    """Create a calendar file (.ics) for an event. start must look like 2026-11-25 14:30. The user opens the file to add it to their calendar."""
    try:
        begin = datetime.strptime(start.strip(), "%Y-%m-%d %H:%M")
    except ValueError:
        return "Error: start must look like 2026-11-25 14:30."
    end = begin + timedelta(minutes=_to_int(minutes, 60, 5, 1440))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Jarvis//EN", "BEGIN:VEVENT",
        f"UID:{uuid.uuid4().hex}@jarvis", f"DTSTAMP:{stamp}",
        f"DTSTART:{begin:%Y%m%dT%H%M%S}", f"DTEND:{end:%Y%m%dT%H%M%S}",
        f"SUMMARY:{_ics_text(title)}",
    ]
    if details:
        lines.append(f"DESCRIPTION:{_ics_text(details)}")
    lines += ["END:VEVENT", "END:VCALENDAR"]
    name = re.sub(r"[^A-Za-z0-9]+", "_", title)[:40].strip("_") or "event"
    folder = CTX["allowed_dir"] / "calendar"
    path = folder / f"{name}_{begin:%Y%m%d_%H%M}.ics"
    if not CTX["approve"](f"Create the calendar file {path.name}?"):
        return DENIED
    folder.mkdir(exist_ok=True)
    crlf = chr(13) + chr(10)                # calendar files need Windows line endings
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(crlf.join(lines) + crlf)
    return f"Saved calendar/{path.name}. Double-click it to add the event to your calendar."

# ---------- THE TOOL LIST ----------
# jarvis.py adds these to its own tools. Function names and docstrings are what the models see.
TOOLS = [
    list_files, make_folder, move_file, copy_file, delete_file,
    read_document, search_notes,
    remember, forget, list_memories,
    take_screenshot, look_at_screen, describe_image,
    system_info, set_reminder, list_reminders, cancel_reminder,
    read_clipboard, write_clipboard,
    get_weather, get_news,
    run_safe_command,
    draft_email, create_calendar_event,
    show_activity,
]