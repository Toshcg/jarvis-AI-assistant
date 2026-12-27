"""jarvis_os.py - the one place for new operating system specific code (Windows and Kali/Xfce)."""
import os
import socket
import sys
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"
HERE = Path(__file__).resolve().parent
_lock = None


def autostart_file():
    if sys.platform == "darwin":
        return _mac_plist()
    if IS_WINDOWS:
        return Path(os.environ["APPDATA"]) / r"Microsoft\Windows\Start Menu\Programs\Startup\jarvis.vbs"
    return Path.home() / ".config" / "autostart" / "jarvis.desktop"


def set_autostart(on):
    """Start Jarvis in the tray at login, or stop doing so. Returns the file it wrote or removed."""
    if sys.platform == "darwin":
        return _mac_autostart(on)
    path = autostart_file()
    if not on:
        path.unlink(missing_ok=True)
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    script = HERE / "jarvis.py"
    if IS_WINDOWS:
        # python.exe with a hidden window (0), so printing still works
        text = ('Set s = CreateObject("WScript.Shell")\r\n'
                f's.CurrentDirectory = "{HERE}"\r\n'
                f's.Run """{Path(sys.executable).with_name("python.exe")}"" ""{script}"" --tray", 0, False\r\n')
        path.write_text(text, encoding="utf-16")
    else:
        path.write_text("[Desktop Entry]\nType=Application\nName=Jarvis\n"
                        f'Exec="{sys.executable}" "{script}" --tray\nPath={HERE}\n', encoding="utf-8")
    return path


def single_instance(port=47653):
    """False if another Jarvis already holds the lock (two copies would both answer Telegram)."""
    global _lock
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", port))
    except OSError:
        s.close()
        return False
    _lock = s
    return True


def start_hotkey(combo, callback):
    """Call callback (in its own thread) when the global hotkey is pressed. Windows and X11."""
    import threading
    from pynput import keyboard
    listener = keyboard.GlobalHotKeys({combo: lambda: threading.Thread(target=callback, daemon=True).start()})
    listener.daemon = True
    listener.start()


def focus_window(title):
    """Bring our own window to the front so typing goes into it (Windows)."""
    if sys.platform == "darwin":
        import subprocess
        subprocess.run(["osascript", "-e", "tell application \"System Events\" to set frontmost of "
                        f"(first process whose unix id is {os.getpid()}) to true"], capture_output=True, timeout=5)
    if IS_WINDOWS:
        import ctypes
        user32 = ctypes.windll.user32
        handle = user32.FindWindowW(None, title)
        if handle:
            user32.keybd_event(0x12, 0, 0, 0)      # a tap of Alt lets Windows allow the focus change
            user32.keybd_event(0x12, 0, 2, 0)
            user32.SetForegroundWindow(handle)


# ---------- macOS ----------
def _mac_plist():
    return Path.home() / "Library" / "LaunchAgents" / "com.jarvis.assistant.plist"


def _mac_autostart(on):
    import plistlib
    path = _mac_plist()
    if not on:
        path.unlink(missing_ok=True)
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    (Path.home() / ".jarvis").mkdir(exist_ok=True)
    log = str(Path.home() / ".jarvis" / "launch.log")
    with open(path, "wb") as f:
        plistlib.dump({"Label": "com.jarvis.assistant", "RunAtLoad": True,
                       "ProgramArguments": [sys.executable, str(HERE / "jarvis.py"), "--tray"],
                       "WorkingDirectory": str(HERE), "StandardOutPath": log, "StandardErrorPath": log}, f)
    return path
