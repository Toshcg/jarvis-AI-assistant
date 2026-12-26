"""jarvis_secrets.py - keeps your API keys in the system's credential store (Windows Credential Manager, or the
Linux key store) instead of plain environment variables, hides keys from tool results and the log, and gives a
simple security check. Keep it next to jarvis.py. Needs: python -m pip install keyring"""
import os
import re
import sys
from pathlib import Path

SERVICE = "jarvis"
KEY_NAMES = ["GEMINI_API_KEY", "OPENROUTER_API_KEY", "ANTHROPIC_API_KEY", "GROQ_API_KEY", "CEREBRAS_API_KEY",
             "MISTRAL_API_KEY", "NVIDIA_API_KEY", "TELEGRAM_BOT_TOKEN"]
PATTERNS = [
    r"AIza[0-9A-Za-z_-]{30,}", r"sk-[A-Za-z0-9_-]{20,}", r"gsk_[A-Za-z0-9]{20,}", r"csk-[A-Za-z0-9]{20,}",
    r"nvapi-[A-Za-z0-9_-]{20,}", r"gh[pousr]_[A-Za-z0-9]{30,}", r"xox[abprs]-[A-Za-z0-9-]{10,}",
    r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b", r"AKIA[0-9A-Z]{16}",
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)",
]
_COMPILED = [re.compile(p) for p in PATTERNS]
RISKY_REMOTE = {"run_python", "write_file", "delete_file", "move_file", "copy_file", "run_safe_command", "browser_click",
                "browser_type", "web_request", "query_database", "serial_send", "open_app", "write_clipboard",
                "restore_version", "schedule_task", "read_clipboard", "take_screenshot", "take_photo"}
CFG = {"get": lambda name, default=None: default, "access": None}
_ORIGINAL = {"env": None}                     # the keys that were plain environment variables


def init(get_setting, access):
    CFG.update(get=get_setting, access=access)


def _keyring():
    try:
        import keyring
        return keyring
    except Exception:
        return None


def load_into_env():
    """Put keys saved in the credential store into the environment, unless the environment already has them."""
    if _ORIGINAL["env"] is None:
        _ORIGINAL["env"] = {n for n in KEY_NAMES if os.environ.get(n)}
    kr = _keyring()
    if kr is None:
        return
    for name in KEY_NAMES:
        if not os.environ.get(name):
            try:
                value = kr.get_password(SERVICE, name)
            except Exception:
                value = None
            if value:
                os.environ[name] = value


def status():
    """For the API KEYS window: which keys are saved. It never returns a key."""
    kr = _keyring()
    if kr is None:
        return {"note": "The credential store needs the keyring library: python -m pip install keyring", "keys": []}
    keys = []
    for name in KEY_NAMES:
        try:
            stored = bool(kr.get_password(SERVICE, name))
        except Exception:
            stored = False
        keys.append({"name": name, "in_store": stored, "in_env": name in (_ORIGINAL["env"] or set())})
    note = ("Keys are kept in the system credential store, not in a file. After saving, press RESTART BRAINS to use "
            "a new key (the Telegram token needs a restart). Then remove the old environment variable.")
    return {"note": note, "keys": keys}


def save(values):
    kr = _keyring()
    if kr is None:
        return {"message": "The credential store needs the keyring library: python -m pip install keyring"}
    saved = 0
    for name, value in values.items():
        value = str(value).strip()
        if name in KEY_NAMES and value:
            kr.set_password(SERVICE, name, value)
            os.environ[name] = value
            saved += 1
    return {"message": f"Saved {saved} key(s) in the credential store. Press RESTART BRAINS to use them."}


def remove(names):
    kr = _keyring()
    if kr is None:
        return {"message": "The credential store needs the keyring library."}
    removed = 0
    for name in names:
        if name in KEY_NAMES:
            try:
                kr.delete_password(SERVICE, name)
                removed += 1
            except Exception:
                pass
            if name not in (_ORIGINAL["env"] or set()):
                os.environ.pop(name, None)
    return {"message": f"Removed {removed} key(s) from the credential store."}


def redact(text):
    """Hide anything that looks like an API key or private key, and the real keys Jarvis is using."""
    for name in KEY_NAMES:
        value = os.environ.get(name)
        if value and len(value) > 12 and value in text:
            text = text.replace(value, "[hidden key]")
    for pattern in _COMPILED:
        text = pattern.sub("[hidden key]", text)
    return text


def _is_admin():
    try:
        if sys.platform == "win32":
            import ctypes
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        return os.geteuid() == 0
    except Exception:
        return False


def security_check():
    """Check Jarvis's security setup and report problems in plain words. It changes nothing."""
    get, problems, fine = CFG["get"], [], []
    if _is_admin():
        problems.append("Jarvis is running with administrator (or root) rights, so a mistake or a trick could change "
                        "anything on this computer. Run it from a standard account.")
    else:
        fine.append("Jarvis is not running with administrator rights.")
    if _keyring() is None:
        problems.append("The credential store is not set up (python -m pip install keyring), so your keys are plain "
                        "environment variables.")
    else:
        plain = sorted(_ORIGINAL["env"] or [])
        if plain:
            problems.append("These keys are plain environment variables: " + ", ".join(plain)
                            + ". Save them under API KEYS in the settings, then remove the variables.")
        else:
            fine.append("No API key is kept as a plain environment variable.")
    folder = Path(__file__).parent
    config = folder / "jarvis_config.py"
    if config.exists() and any(p.search(config.read_text(encoding="utf-8", errors="replace")) for p in _COMPILED):
        problems.append("jarvis_config.py contains something that looks like a key or a password. Move it to the "
                        "credential store.")
    risky = sorted(set(get("REMOTE_TOOLS", [])) & RISKY_REMOTE)
    if risky:
        problems.append("Telegram and scheduled tasks can use powerful tools: " + ", ".join(risky)
                        + ". Remove them from REMOTE_TOOLS.")
    else:
        fine.append("Telegram and scheduled tasks only use the short safe tool list.")
    if get("TELEGRAM_ENABLED", False) and not get("TELEGRAM_ALLOWED", []):
        problems.append("The Telegram bot is on, but no user id is on the allowed list yet.")
    for entry in (CFG["access"].entries() if CFG["access"] else []):
        if entry.get("fixed"):
            continue
        path = Path(entry["path"])
        if (len(path.parts) <= 1 or path == Path.home()) and entry.get("mode") == "write":
            problems.append(f"{path} is open for reading and writing. Give write access only to a small folder.")
    if (folder / ".git").exists():
        ignore = folder / ".gitignore"
        if not ignore.exists() or "jarvis_config.py" not in ignore.read_text(encoding="utf-8", errors="replace"):
            problems.append("This folder is a Git repository, but .gitignore does not list jarvis_config.py. It could "
                            "be published by mistake.")
        else:
            fine.append("The Git repository ignores jarvis_config.py.")
    text = "SECURITY CHECK\n\n"
    text += ("Problems:\n- " + "\n- ".join(problems) + "\n\n") if problems else "No problems found.\n\n"
    return text + ("Looks fine:\n- " + "\n- ".join(fine) if fine else "")


TOOLS = [security_check]