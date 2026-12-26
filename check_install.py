"""check_install.py - checks that the Jarvis files are in place, that none has a syntax error (a common result of
copying code by hand), and that the libraries Jarvis needs are installed.

Run it in the Jarvis folder:   python check_install.py
Add --syntax-only to skip the library check (this is what the GitHub check uses)."""
import importlib
import sys
from pathlib import Path

HERE = Path(__file__).parent
CORE = ["jarvis.py", "jarvis_web.py", "jarvis_hud.html", "jarvis_access.py", "jarvis_extra_pt2.py", "jarvis_monitor.py",
        "jarvis_memory.py", "jarvis_tools_b.py", "jarvis_plugins.py", "jarvis_background.py", "jarvis_senses.py",
        "jarvis_speech.py", "jarvis_usage.py", "jarvis_settings.py", "jarvis_brains.py", "jarvis_semantic.py",
        "jarvis_secrets.py"]
OPTIONAL = ["jarvis_ui.py", "jarvis_dialogs.py", "jarvis_telegram.py", "brains_check.py"]
HTML_IDS = ["radar", "termlog", "out", "cmd", "modal", "engines"]
LIBRARIES = {"google.genai": "google-genai", "openai": "openai", "ollama": "ollama", "playwright": "playwright",
             "ddgs": "ddgs", "whisper": "openai-whisper", "sounddevice": "sounddevice", "numpy": "numpy",
             "psutil": "psutil", "pypdf": "pypdf", "docx": "python-docx", "openpyxl": "openpyxl",
             "pyperclip": "pyperclip", "mss": "mss", "webview": "pywebview", "keyring": "keyring"}
EXTRAS = {"customtkinter": "customtkinter (classic window)", "anthropic": "anthropic (Claude brain)",
          "sentence_transformers": "sentence-transformers (search by meaning)", "serial": "pyserial (serial devices)",
          "cv2": "opencv-python (webcam)"}


def importable(name):
    try:
        importlib.import_module(name)
        return True
    except Exception:
        return False


def main():
    syntax_only = "--syntax-only" in sys.argv
    problems = 0
    print("FILES")
    for name in CORE + OPTIONAL:
        path = HERE / name
        required = name in CORE
        if not path.exists():
            print(f"  {'MISSING' if required else 'not there'}  {name}" + ("" if required else " (optional)"))
            problems += 1 if required else 0
            continue
        if name.endswith(".py"):
            try:
                compile(path.read_text(encoding="utf-8", errors="replace") + "\n", name, "exec")
                print(f"  ok       {name}")
            except SyntaxError as error:
                print(f"  SYNTAX   {name}: line {error.lineno}: {error.msg}")
                problems += 1
        else:
            text = path.read_text(encoding="utf-8", errors="replace")
            missing = [i for i in HTML_IDS if f"id='{i}'" not in text and f'id="{i}"' not in text]
            if missing:
                print(f"  CHECK    {name}: these ids were not found: {', '.join(missing)}")
                problems += 1
            else:
                print(f"  ok       {name}")
    if not syntax_only:
        print("\nLIBRARIES")
        for module, package in LIBRARIES.items():
            if importable(module):
                print(f"  ok       {package}")
            else:
                print(f"  MISSING  {package}   (python -m pip install {package})")
                problems += 1
        for module, label in EXTRAS.items():
            print(f"  {'ok      ' if importable(module) else 'optional'}  {label}")
    print("\n" + ("Everything looks fine." if not problems else f"{problems} problem(s) found. Fix them and run this again."))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
