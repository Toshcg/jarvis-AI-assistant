"""jarvis_access.py - decides which disks, folders and files Jarvis may use, and holds
the file tools that follow those rules. Keep it in the same folder as jarvis.py."""
import fnmatch
import json
import os
import re
import shutil
import string
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"
DENIED = "The user denied this request."
DATA_DIR = Path.home() / ".jarvis"
DATA_DIR.mkdir(exist_ok=True)
CONFIG = DATA_DIR / "access.json"          # your access list. Jarvis can never open this folder.
AGENT_DIR = Path.home() / "agent_files"    # always allowed, read and write
AGENT_DIR.mkdir(exist_ok=True)

CTX = {}                                   # helpers from jarvis.py, filled in by init()
_lock = threading.RLock()
_state = {"entries": [], "excluded": [], "paused": False}

# ---------- ALWAYS BLOCKED, EVEN IF YOU GRANT A WHOLE DISK ----------
ROOT_BLOCKED = ({"windows", "program files", "program files (x86)", "programdata", "$recycle.bin",
                 "system volume information", "recovery"} if IS_WINDOWS
                else {"etc", "proc", "sys", "dev", "root", "boot", "run", "var"})
BLOCKED_PARTS = {".ssh", ".gnupg", ".aws", ".azure", ".kube", ".docker", ".jarvis", "appdata",
                 "agent_whatsapp_profile"}
if sys.platform == "darwin":                    # keychains, mail and app data, and the system folders
    BLOCKED_PARTS |= {"library", "keychains"}
    ROOT_BLOCKED |= {"system", "library", "private", "bin", "sbin", "usr"}
BLOCKED_SUFFIXES = {".kdbx", ".pem", ".pfx", ".p12", ".key", ".ppk", ".jks", ".keystore", ".ovpn"}
BLOCKED_NAMES = {"ntuser.dat", "sam", "wallet.dat", ".env", "jarvis_config.py", ".git-credentials",
                 ".netrc", "shadow", "gshadow"}
KEY_PREFIXES = ("id_rsa", "id_dsa", "id_ecdsa", "id_ed25519")
TEXT_TYPES = {".txt", ".md", ".csv", ".json", ".log", ".py", ".html", ".xml", ".ini", ".yaml", ".yml",
              ".js", ".ts", ".c", ".h", ".cpp", ".java", ".sh", ".ps1", ".bat", ".sql", ".cfg", ".conf", ".toml"}


def _norm(path):
    return os.path.normcase(os.path.abspath(str(path)))


def _inside(path, root):
    a, b = _norm(path), _norm(root)
    try:
        return os.path.commonpath([a, b]) == b
    except ValueError:                      # different drives
        return False


def is_blocked(path):
    """True for system folders and credential files, which are never available."""
    p = Path(path)
    name = p.name.lower()
    parts = [x.lower() for x in p.parts]
    if name in BLOCKED_NAMES or name.startswith(KEY_PREFIXES) or p.suffix.lower() in BLOCKED_SUFFIXES:
        return True
    if any(x in BLOCKED_PARTS for x in parts):
        return True
    return len(parts) > 1 and parts[1] in ROOT_BLOCKED     # parts[0] is the drive or the root

# ---------- THE ACCESS LIST ----------
def load():
    with _lock:
        try:
            data = json.loads(CONFIG.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        _state["entries"] = [e for e in data.get("entries", []) if isinstance(e, dict) and e.get("path")]
        _state["excluded"] = [str(x) for x in data.get("excluded", [])]
        _state["paused"] = bool(data.get("paused", False))


def save():
    with _lock:
        CONFIG.write_text(json.dumps(_state, indent=1), encoding="utf-8")


def init(approve):
    """Called once by jarvis.py."""
    CTX["approve"] = approve
    load()


def entries():
    with _lock:
        return [{"path": str(AGENT_DIR), "mode": "write", "fixed": True}] + [dict(e) for e in _state["entries"]]


def excluded():
    with _lock:
        return list(_state["excluded"])


def paused():
    return _state["paused"]


def set_paused(value):
    with _lock:
        _state["paused"] = bool(value)
        save()


def add(path, mode="read"):
    """Grant a disk, folder or file. Returns False if the place is blocked."""
    p = Path(path).resolve()
    if is_blocked(p):
        return False
    with _lock:
        for e in _state["entries"]:
            if _norm(e["path"]) == _norm(p):
                e["mode"] = mode
                save()
                return True
        _state["entries"].append({"path": str(p), "mode": mode})
        save()
    return True


def remove(path):
    with _lock:
        _state["entries"] = [e for e in _state["entries"] if _norm(e["path"]) != _norm(path)]
        save()


def set_mode(path, mode):
    with _lock:
        for e in _state["entries"]:
            if _norm(e["path"]) == _norm(path):
                e["mode"] = mode
        save()


def exclude(path):
    with _lock:
        if str(Path(path).resolve()) not in _state["excluded"]:
            _state["excluded"].append(str(Path(path).resolve()))
        save()


def unexclude(path):
    with _lock:
        _state["excluded"] = [x for x in _state["excluded"] if _norm(x) != _norm(path)]
        save()


def drives():
    """The disks on this computer."""
    if IS_WINDOWS:
        return [f"{c}:/" for c in string.ascii_uppercase if os.path.exists(f"{c}:/")]
    try:
        import psutil
        return sorted({p.mountpoint for p in psutil.disk_partitions(all=False)})
    except Exception:
        return ["/"]


def _best_entry(path):
    """The most specific granted place that contains this path."""
    candidates = entries()[:1] if _state["paused"] else entries()
    best = None
    for e in candidates:
        if _inside(path, e["path"]) and (best is None or len(_norm(e["path"])) > len(_norm(best["path"]))):
            best = e
    return best


def _is_excluded(path):
    return any(_inside(path, x) for x in _state["excluded"])


def check(name, write=False):
    """Return (path, "") if Jarvis may use it, or (None, reason). Short names live in agent_files."""
    text = os.path.expanduser(str(name).strip().strip('"'))
    if re.fullmatch(r"[A-Za-z]:", text):
        text += "/"
    try:
        path = Path(text)
        if not path.is_absolute():
            path = AGENT_DIR / path
        path = path.resolve()
    except (OSError, ValueError, RuntimeError):
        return None, "That path is not valid."
    if is_blocked(path):
        return None, "That location is blocked. System folders and credential files are never available."
    entry = _best_entry(path)
    if entry is None:
        if _state["paused"]:
            return None, "File access is paused. Only agent_files works."
        return None, "That location is not on the access list. Use list_access to see what is allowed."
    if _is_excluded(path):
        return None, "That location is excluded."
    if write:
        if entry["mode"] != "write":
            return None, "That location is read-only."
        if path.name.lower().startswith("jarvis") and path.suffix.lower() == ".py":
            return None, "Jarvis's own program files cannot be changed by Jarvis."
    return path, ""


def resolve(name, write=False):
    """Same as check, but returns only the path (or None). jarvis_extra_pt2.py uses this."""
    return check(name, write)[0]


def in_agent_dir(path):
    """True if the path is inside the agent_files folder."""
    return _inside(path, AGENT_DIR)


def summary():
    """One short text for the system message, so the model knows where it may look."""
    if _state["paused"]:
        return "File access is paused. Only the agent_files folder works."
    places = ", ".join(f"{e['path']} ({'read and write' if e['mode'] == 'write' else 'read-only'})"
                       for e in entries())
    return ("You may use these places: " + places + ". Use full paths such as D:/folder/file.txt for places "
            "outside agent_files. System folders and credential files are always blocked.")

# ---------- TOOLS ----------
def _approve(question):
    return CTX["approve"](question)


def _walk(base, deadline):
    """Walk a folder tree, skipping blocked and excluded places, and stop at the deadline."""
    stack = [str(base)]
    while stack and time.time() < deadline:
        folder = stack.pop()
        try:
            children = list(os.scandir(folder))
        except OSError:
            continue
        for child in children:
            p = Path(child.path)
            if is_blocked(p) or _is_excluded(p) or p.name in ("_jarvis_trash", "_trash"):
                continue
            try:
                if child.is_dir(follow_symlinks=False):
                    stack.append(child.path)
            except OSError:
                pass
            yield p


def list_access():
    """Show which disks, folders and files Jarvis may use, and whether each is read-only."""
    lines = ["File access is PAUSED. Only agent_files works."] if _state["paused"] else []
    lines += [f"- {e['path']} ({'read and write' if e['mode'] == 'write' else 'read-only'})" for e in entries()]
    lines += [f"- excluded: {x}" for x in _state["excluded"]]
    lines.append("System folders and credential files are always blocked.")
    return "\n".join(lines)


def list_files(folder: str = ""):
    """List the files and folders inside a folder Jarvis may use. With no folder it lists agent_files. Use a full path for other disks, for example D:/Projects."""
    path, why = check(folder.strip() or str(AGENT_DIR))
    if path is None:
        return "Error: " + why
    if not path.is_dir():
        return "Error: that is not a folder."
    rows = []
    try:
        children = sorted(path.iterdir(), key=lambda c: (not c.is_dir(), c.name.lower()))
    except OSError as error:
        return f"Error: {error}"
    for child in children:
        if is_blocked(child) or _is_excluded(child) or child.name in ("_jarvis_trash", "_trash"):
            continue
        try:
            size = "folder" if child.is_dir() else f"{child.stat().st_size} bytes"
        except OSError:
            continue
        rows.append(f"{child.name}  ({size})")
        if len(rows) >= 200:
            rows.append("...more not shown")
            break
    return "\n".join(rows) or "(empty)"


def find_files(pattern: str, folder: str = ""):
    """Find files and folders by name under a folder Jarvis may use. The pattern can be part of a name or a wildcard such as *.pdf. Give a full path to search another disk."""
    base, why = check(folder.strip() or str(AGENT_DIR))
    if base is None:
        return "Error: " + why
    pat = pattern.strip().lower()
    if not pat:
        return "Error: give me part of a file name."
    wildcard = any(c in pat for c in "*?[")
    deadline = time.time() + 10
    hits = []
    for p in _walk(base, deadline):
        name = p.name.lower()
        if (fnmatch.fnmatch(name, pat) if wildcard else pat in name):
            hits.append(str(p))
            if len(hits) >= 100:
                break
    note = "\n(Stopped after 10 seconds. Give a smaller folder.)" if time.time() >= deadline else ""
    return ("\n".join(hits) + note) if hits else "Nothing found." + note


def search_in_files(query: str, folder: str = ""):
    """Search inside text files (txt, md, py, csv, json, logs and similar) under a folder Jarvis may use, and return matching lines with file names. Give a full path to search another disk."""
    base, why = check(folder.strip() or str(AGENT_DIR))
    if base is None:
        return "Error: " + why
    needle = query.strip().lower()
    if not needle:
        return "Error: give me some text to look for."
    deadline = time.time() + 12
    hits = []
    sources = [base] if base.is_file() else _walk(base, deadline)
    for p in sources:
        if p.suffix.lower() not in TEXT_TYPES:
            continue
        try:
            if not p.is_file() or p.stat().st_size > 2_000_000:
                continue
            with open(p, encoding="utf-8", errors="ignore") as f:
                for number, line in enumerate(f, 1):
                    if needle in line.lower():
                        hits.append(f"{p}:{number}: {line.strip()[:160]}")
                        if len(hits) >= 20:
                            break
        except OSError:
            continue
        if len(hits) >= 20:
            break
    note = "\n(Stopped after 12 seconds. Give a smaller folder.)" if time.time() >= deadline else ""
    return ("\n".join(hits) + note) if hits else "No matches." + note


def read_file(filename: str):
    """Read a text file Jarvis may use. Give a full path for files outside agent_files."""
    path, why = check(filename)
    if path is None:
        return "Error: " + why
    if not path.is_file():
        return "Error: file not found."
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read(20001)
    return text[:20000] + ("\n\n[Cut off at 20000 characters.]" if len(text) > 20000 else "")


def write_file(filename: str, content: str):
    """Write text to a file in a place where Jarvis has write access. Overwrites if it exists."""
    path, why = check(filename, write=True)
    if path is None:
        return "Error: " + why
    if not _approve(f"Write this file?\n\n{path}\n\n{content[:500]}"):
        return DENIED
    path.parent.mkdir(parents=True, exist_ok=True)
    save_version(path)                    # keep the old copy first
    path.write_text(content, encoding="utf-8")
    return f"Wrote {len(content)} characters to {path}."


def make_folder(name: str):
    """Create a folder in a place where Jarvis has write access."""
    path, why = check(name, write=True)
    if path is None:
        return "Error: " + why
    if not _approve(f"Create this folder?\n\n{path}"):
        return DENIED
    path.mkdir(parents=True, exist_ok=True)
    return f"Created {path}."


def _two(source, destination, write_source):
    src, why = check(source, write=write_source)
    if src is None:
        return None, None, "Error: " + why
    dst, why = check(destination, write=True)
    if dst is None:
        return None, None, "Error: " + why
    if not src.exists():
        return None, None, "Error: the source does not exist."
    if dst.exists():
        return None, None, "Error: the destination already exists. Choose another name."
    return src, dst, ""


def move_file(source: str, destination: str):
    """Move or rename a file or folder. Both places need write access."""
    src, dst, error = _two(source, destination, True)
    if error:
        return error
    if not _approve(f"Move this?\n\nFrom: {src}\nTo: {dst}"):
        return DENIED
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dst))
    return f"Moved to {dst}."


def copy_file(source: str, destination: str):
    """Copy a file or folder. The source can be anywhere Jarvis may read, and the destination needs write access."""
    src, dst, error = _two(source, destination, False)
    if error:
        return error
    if not _approve(f"Copy this?\n\nFrom: {src}\nTo: {dst}"):
        return DENIED
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(src, dst)
    else:
        shutil.copy2(src, dst)
    return f"Copied to {dst}."


def delete_file(filename: str):
    """Delete a file or folder by moving it into a _jarvis_trash folder next to it, so it can be recovered."""
    path, why = check(filename, write=True)
    if path is None:
        return "Error: " + why
    if not path.exists():
        return "Error: not found."
    entry = _best_entry(path)
    base = Path(entry["path"])
    base = base if base.is_dir() else base.parent
    if not _approve(f"Move this to a _jarvis_trash folder?\n\n{path}"):
        return DENIED
    trash = base / "_jarvis_trash"
    trash.mkdir(exist_ok=True)
    shutil.move(str(path), str(trash / f"{datetime.now():%Y%m%d_%H%M%S}_{path.name}"))
    return f"Moved to {trash}. It can be recovered from there."


HISTORY = DATA_DIR / "history"               # earlier copies of files Jarvis overwrote
KEEP_VERSIONS = 10


def _key(path):
    import hashlib
    return hashlib.sha1(_norm(path).encode("utf-8")).hexdigest()[:16]


def save_version(path):
    """Keep a copy of a file before it is overwritten. Keeps the latest 10 copies."""
    try:
        if not path.is_file() or path.stat().st_size > 5_000_000:
            return
        folder = HISTORY / _key(path)
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, folder / f"{datetime.now():%Y%m%d_%H%M%S}__{path.name}")
        for old in sorted(folder.iterdir())[:-KEEP_VERSIONS]:
            old.unlink(missing_ok=True)
    except OSError:
        pass


def _versions(path):
    folder = HISTORY / _key(path)
    return sorted(folder.iterdir()) if folder.is_dir() else []


def _pick(path, version):
    found = _versions(path)
    if not found:
        return None
    if version in ("", "latest"):
        return found[-1]
    for p in found:
        if p.name.startswith(version):
            return p
    return None


def list_versions(filename: str):
    """List the earlier versions Jarvis saved of a file before overwriting or restoring it."""
    path, why = check(filename)
    if path is None:
        return "Error: " + why
    rows = [f"{p.name.split('__')[0]}  ({p.stat().st_size} bytes)" for p in _versions(path)]
    return "\n".join(rows) or "No earlier versions are saved for that file."


def show_changes(filename: str, version: str = "latest"):
    """Show what changed between a saved earlier version of a file and the file as it is now."""
    import difflib
    path, why = check(filename)
    if path is None:
        return "Error: " + why
    old = _pick(path, version)
    if old is None or not path.is_file():
        return "Error: no such saved version, or the file does not exist."
    a = old.read_text(encoding="utf-8", errors="replace").splitlines()
    b = path.read_text(encoding="utf-8", errors="replace").splitlines()
    diff = "\n".join(difflib.unified_diff(a, b, "earlier version", "now", lineterm=""))
    return diff[:4000] or "The file is identical to that version."


def restore_version(filename: str, version: str = "latest"):
    """Put a saved earlier version of a file back. The current file is saved first, so this can be undone."""
    path, why = check(filename, write=True)
    if path is None:
        return "Error: " + why
    old = _pick(path, version)
    if old is None:
        return "Error: no such saved version."
    if not _approve(f"Restore this earlier version?\n\n{path}\n\nVersion from {old.name.split('__')[0]}"):
        return DENIED
    data = old.read_bytes()
    save_version(path)
    path.write_bytes(data)
    return f"Restored the version from {old.name.split('__')[0]}."


TOOLS = [list_access, list_files, find_files, search_in_files, read_file, write_file,
         list_versions, show_changes, restore_version,
         make_folder, move_file, copy_file, delete_file]