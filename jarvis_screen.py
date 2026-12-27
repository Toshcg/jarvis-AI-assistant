"""jarvis_screen.py - phase 3: the window you were using. Needs: python -m pip install mss
Linux also needs xdotool: sudo apt install xdotool"""
import ctypes
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

if sys.platform == "win32":
    import ctypes.wintypes

DENIED = "The user denied this request."
IS_WINDOWS = sys.platform == "win32"
CTX = {"approve": None, "vision": None, "allowed_dir": None, "own": ("Jarvis",)}
_last = {"id": None, "title": ""}          # the last window that was not Jarvis's own
_lock = threading.Lock()


def init(approve, vision, allowed_dir, own_titles=None):
    CTX.update(approve=approve, vision=vision, allowed_dir=Path(allowed_dir))
    if own_titles:
        CTX["own"] = tuple(t for t in own_titles if t)
    threading.Thread(target=_watch, daemon=True).start()


# ---------- reading windows ----------

def _windows_front():
    """(handle, title) of the focused window, or None."""
    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    length = user32.GetWindowTextLengthW(hwnd)
    buffer = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buffer, length + 1)
    return hwnd, buffer.value


def _windows_geometry(hwnd):
    rect = ctypes.wintypes.RECT()
    if not ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    width, height = rect.right - rect.left, rect.bottom - rect.top
    return (rect.left, rect.top, width, height) if width > 0 and height > 0 else None


def _xdotool(*args):
    try:
        return subprocess.run(["xdotool", *args], capture_output=True, text=True, timeout=5).stdout.strip()
    except FileNotFoundError:
        raise RuntimeError("xdotool is missing. Run: sudo apt install xdotool")
    except subprocess.TimeoutExpired:
        return ""


def _linux_front():
    win = _xdotool("getactivewindow")
    return (win, _xdotool("getwindowname", win)) if win else None


def _linux_geometry(win):
    fields = dict(line.split("=", 1) for line in _xdotool("getwindowgeometry", "--shell", win).splitlines() if "=" in line)
    width, height = int(fields.get("WIDTH", 0)), int(fields.get("HEIGHT", 0))
    return (int(fields.get("X", 0)), int(fields.get("Y", 0)), width, height) if width > 0 and height > 0 else None


MAC_SCRIPT = """tell application "System Events"
set p to first process whose frontmost is true
set w to front window of p
set {x, y} to position of w
set {wd, ht} to size of w
return (name of p) & linefeed & (name of w) & linefeed & x & "," & y & "," & wd & "," & ht
end tell"""


def _mac_front():
    """(geometry, title). Needs Accessibility permission for the Terminal or Python."""
    done = subprocess.run(["osascript", "-e", MAC_SCRIPT], capture_output=True, text=True, timeout=5)
    parts = done.stdout.rstrip("\n").split("\n")
    if len(parts) != 3:
        return None
    app, window, numbers = parts
    geometry = tuple(int(float(n)) for n in numbers.split(","))
    return geometry, window if _is_own(window) else f"{app}: {window}"


def _front():
    if sys.platform == "darwin":
        return _mac_front()
    return _windows_front() if IS_WINDOWS else _linux_front()


def _is_own(title):
    return any(title.startswith(name) for name in CTX["own"])


def _watch():
    """Remember the last window that is not Jarvis's own, so the quick bar does not hide what you were looking at."""
    while True:
        try:
            found = _front()
            if found and not _is_own(found[1]):
                with _lock:
                    _last.update(id=found[0], title=found[1])
        except Exception:
            pass
        time.sleep(0.5 if IS_WINDOWS else 1.0)


def _target():
    """(title, left, top, width, height) of the window the user was on, or None."""
    with _lock:
        win, title = _last["id"], _last["title"]
    if win is None:
        return None
    if sys.platform == "darwin":
        geometry = win                          # a Mac entry already holds the position and size
    else:
        geometry = _windows_geometry(win) if IS_WINDOWS else _linux_geometry(win)
    return (title, *geometry) if geometry else None


# ---------- tools ----------

def get_active_window():
    """Tell which window or app the user was last using, by its title. Use when the user asks what they are working on."""
    with _lock:
        title = _last["title"]
    if not title:
        return "No window has been seen yet. Click on the window you want, then ask again."
    return f"The last window you used is: {title}"


def look_at_active_window(question: str):
    """Capture only the window the user was last using (not the whole screen) and answer a question about it, for example explain this error. The picture is sent to Google, after you allow it."""
    if not CTX["approve"]("Capture the window you were using and send it to an online AI service to look at?\n\nIt will be uploaded to the first service that answers (Gemini, then Claude, Groq or OpenRouter)."):
        return DENIED
    try:
        found = _target()
    except RuntimeError as error:
        return f"Error: {error}"
    if not found:
        return "Error: no window to capture. Click on the window you want, then ask again."
    title, left, top, width, height = found
    try:
        import mss
        import mss.tools
    except ImportError:
        return "Error: missing library. Run: python -m pip install mss"
    with mss.mss() as screen:
        shot = screen.grab({"left": left, "top": top, "width": width, "height": height})
        png = mss.tools.to_png(shot.rgb, shot.size)
    folder = CTX["allowed_dir"] / "screenshots"
    folder.mkdir(exist_ok=True)
    (folder / f"window_{datetime.now():%Y%m%d_%H%M%S}.png").write_bytes(png)
    return CTX["vision"](png, "image/png", f"The window is titled '{title}'. {question}")


TOOLS = [get_active_window, look_at_active_window]
