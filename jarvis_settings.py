"""jarvis_settings.py - the settings you can change from the HUD settings panel. Changes are saved in
.jarvis/settings.json and win over jarvis_config.py. Keep it next to jarvis.py."""
import json
from pathlib import Path

FILE = Path.home() / ".jarvis" / "settings.json"
LEVELS = ["minimal", "low", "medium", "high"]
# Each field is (key, label, kind, options, live, help). live means the change works at once.
GROUPS = [
    ("IDENTITY", [
        ("ADDRESS", "How Jarvis greets you", "text", None, False, "For example sir"),
        ("USER_LABEL", "Name in the header", "text", None, False, ""),
        ("CALL_REPLY", "Reply when you say its name", "text", None, True, ""),
        ("CALL_NAMES", "Names it answers to", "list", None, True, "Separate with commas"),
        ("UI_ENGINE", "Window type", "choice", ["html", "classic"], False, "html is the HUD"),
    ]),
    ("BRAINS", [
        ("GEMINI_MODELS", "Gemini models, in order", "list", None, True, "Separate with commas"),
        ("GEMINI_THINKING", "Normal thinking level", "choice", LEVELS, True, "low is fast"),
        ("THINK_HARDER_LEVEL", "Think harder level", "choice", LEVELS, True, ""),
        ("OPENROUTER_MODEL", "OpenRouter model", "text", None, True, ""),
        ("LOCAL_MODEL", "Local model", "text", None, True, "As named in Ollama"),
        ("LOCAL_MODEL_MODE", "When the online brains fail", "choice", ["ask", "auto", "never"], True, "ask shows a pop-up"),
        ("GEMINI_DAILY_LIMIT", "Free Gemini requests per model per day", "int", None, False, ""),
        ("BRAIN_ORDER", "Brain order", "list", None, True, "anthropic, gemini, groq, cerebras, mistral, nvidia, openrouter"),
        ("ANTHROPIC_ENABLED", "Use Anthropic when a key is set", "bool", None, True, ""),
        ("ANTHROPIC_MODEL", "Anthropic model", "text", None, True, "For example claude-sonnet-5-5"),
        ("ANTHROPIC_DAILY_TOKEN_LIMIT", "Anthropic tokens per day", "int", None, True, "Your own cap, to protect your credit"),
        ("GROQ_MODEL", "Groq model", "text", None, True, "Check names with brains_check.py"),
        ("CEREBRAS_MODEL", "Cerebras model", "text", None, True, ""),
        ("MISTRAL_MODEL", "Mistral model", "text", None, True, ""),
        ("NVIDIA_MODEL", "NVIDIA model", "text", None, True, ""),
        ("MAX_ROUNDS", "Most tool steps per request", "int", None, True, ""),
        ("AUTO_RESTART", "Restart brains when all fail", "bool", None, True, "Never for usage limits"),
        ("NEW_INPUT_MODE", "New input while working", "choice", ["merge", "wait"], True, "merge uses an extra request"),
    ]),
    ("VOICE AND TEXT", [
        ("PIPER_EXE", "Piper program path", "text", None, False, ""),
        ("PIPER_VOICE", "Piper voice file path", "text", None, False, ""),
        ("PIPER_SPEED", "Piper speed", "float", None, False, "Below 1 is faster"),
        ("SPEAK_MAX_CHARS", "Most characters read aloud", "int", None, True, ""),
        ("STREAM_REPLIES", "Speak while Gemini is writing", "bool", None, True, ""),
        ("STREAM_TEXT", "Show text while Gemini is writing", "bool", None, True, ""),
        ("WAKE_WORD", "Wake word on at start", "bool", None, False, ""),
    ]),
    ("MEMORY", [
        ("AUTO_SUMMARISE", "Summarise chats automatically", "bool", None, True, "Uses an AI request"),
        ("RECENT_CHATS_IN_PROMPT", "Past chats Jarvis sees", "int", None, True, "0 turns it off"),
        ("MAX_HISTORY", "Chat length before summarising", "int", None, True, ""),
        ("KEEP_RECENT", "Recent messages kept in full", "int", None, True, ""),
    ]),
    ("SAFETY", [
        ("CONFIRM_ONLINE_AFTER_FILE_READS", "Ask before web lookups after reading files", "bool", None, True, ""),
        ("WEB_REQUEST_ALLOW", "Sites for web requests without approval", "list", None, False, "Separate with commas"),
        ("BROWSER_ALLOW", "Sites the live browser may open freely", "list", None, False, "Separate with commas"),
        ("CODE_TIMEOUT", "Seconds a script may run", "int", None, False, ""),
    ]),
    ("AUTOMATION AND TELEGRAM", [
        ("PLUGINS_ENABLED", "Load plugins", "bool", None, False, ""),
        ("ALERTS_ENABLED", "Alerts", "bool", None, False, ""),
        ("ALERTS_TO_PHONE", "Send alerts to your phone", "bool", None, False, ""),
        ("TASKS_ENABLED", "Run scheduled tasks", "bool", None, False, ""),
        ("TASKS_TO_PHONE", "Send task results to your phone", "bool", None, False, ""),
        ("MAX_TASK_RUNS_PER_DAY", "Most task runs per day", "int", None, False, ""),
        ("TELEGRAM_ENABLED", "Telegram bot on", "bool", None, False, "Allowed users are set in jarvis_config.py"),
        ("TELEGRAM_MAX_PER_HOUR", "Telegram messages per hour", "int", None, False, ""),
    ]),
    ("QUICK BAR", [
        ("QUICKBAR_OPACITY", "Quick bar opacity", "float", None, True, "0.3 see-through, 1.0 solid"),
    ]),
]


def _known():
    return {field[0]: field for _name, fields in GROUPS for field in fields}


def _read():
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _convert(kind, options, raw):
    """Turn a value from the panel (or the file) into the right type. Raises ValueError if it is not valid."""
    if kind == "bool":
        return bool(raw)
    if kind == "int":
        return max(0, min(100000000, int(float(raw))))
    if kind == "float":
        return max(0.1, min(5.0, float(raw)))
    if kind == "choice":
        if raw not in options:
            raise ValueError(raw)
        return raw
    if kind == "list":
        parts = raw if isinstance(raw, list) else str(raw).split(",")
        return [str(p).strip() for p in parts if str(p).strip()]
    return str(raw).strip()[:300]


def apply(g):
    """Load the saved settings into jarvis.py's settings (g is its globals)."""
    known = _known()
    for key, raw in _read().items():
        if key in known:
            try:
                g[key] = _convert(known[key][2], known[key][3], raw)
            except (ValueError, TypeError):
                pass


DEFAULTS = {"QUICKBAR_OPACITY": 0.92}   # shown in the panel until you change it


def view(g):
    """The settings and their current values, for the panel."""
    groups = []
    for name, fields in GROUPS:
        rows = []
        for key, label, kind, options, live, help_text in fields:
            value = g.get(key, DEFAULTS.get(key))
            if kind == "list":
                value = ", ".join(str(v) for v in (value or []))
            rows.append({"key": key, "label": label, "type": kind, "options": options, "value": value,
                         "live": live, "help": help_text})
        groups.append({"name": name, "fields": rows})
    return {"groups": groups}


def save(changes, g):
    """Check the changes from the panel, save them, and apply the ones that can work at once."""
    known, stored, restart = _known(), {}, []
    for key, raw in changes.items():
        if key not in known:
            continue
        _key, label, kind, options, live, _help = known[key]
        try:
            value = _convert(kind, options, raw)
        except (ValueError, TypeError):
            continue
        stored[key] = value
        if live:
            g[key] = value
        else:
            restart.append(label)
    if stored:
        data = _read()
        data.update(stored)
        try:
            FILE.parent.mkdir(exist_ok=True)
            FILE.write_text(json.dumps(data, indent=1), encoding="utf-8")
        except OSError as error:
            return {"message": f"Could not save the settings ({error})."}
    message = f"Saved {len(stored)} setting(s)."
    if restart:
        message += " These need a restart: " + ", ".join(restart) + "."
    return {"message": message}