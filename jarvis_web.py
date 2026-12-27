"""jarvis_web.py - the HTML window for Jarvis, built with pywebview. No web server is used:
the page calls Python directly, and Python pushes updates into the page.
Keep it next to jarvis.py and jarvis_hud.html. Install with: python -m pip install pywebview"""
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import webview

HTML = Path(__file__).with_name("jarvis_hud.html")
PREFS = Path.home() / ".jarvis" / "ui.json"
ACCENTS = ("BLUE", "GREEN", "AMBER", "PURPLE", "RED")


class Api:
    """Everything the page can call."""

    def __init__(self, app):
        self._app = app

    def send(self, text):
        self._app.on_send(str(text))

    def talk(self):
        self._app.on_talk()

    def keys_status(self):                     # says which keys exist, never what they are
        import os
        import jarvis_secrets
        return {name: bool(os.environ.get(name)) for name in jarvis_secrets.KEY_NAMES}

    def keys_save(self, values):
        import jarvis_secrets
        try:
            result = jarvis_secrets.save(dict(values))
        except Exception as error:
            return {"message": f"Could not save ({type(error).__name__})."}
        result["message"] = result["message"].replace("Press RESTART BRAINS", "Quit and restart Jarvis")
        return result

    def hush(self):
        import jarvis_speech
        jarvis_speech.CFG["speaker"].hush()

    def stop(self):
        self._app.on_stop()

    def restart(self):
        self._app.on_restart()

    def new_chat(self):
        self._app.on_new_chat()

    def learn(self):
        self._app.on_learn()

    def toggle(self, key, value):
        if key in ("speak", "local_only", "think", "wake"):
            self._app.runtime[key] = bool(value)

    def save_ui(self, theme, accent):
        self._app._save_prefs(theme, accent)

    def chats(self):
        return self._app.chat_list()

    def open_chat(self, chat_id):
        self._app.on_open_chat(chat_id)

    def delete_chat(self, chat_id):
        self._app.on_delete_chat(chat_id)

    def answer(self, ident, ok):
        self._app._resolve(ident, bool(ok))

    def answer_items(self, ident, items):
        self._app._resolve(ident, list(items))

    def access_state(self):
        a = self._app.access
        return {"entries": a.entries(), "excluded": a.excluded(), "paused": a.paused(), "drives": a.drives()}

    def access_pick(self, kind):
        return self._app._pick(kind)

    def access_add(self, paths):
        return {"blocked": [p for p in paths if not self._app.access.add(p, "read")]}

    def access_mode(self, path, mode):
        self._app.access.set_mode(path, "write" if mode == "write" else "read")

    def access_remove(self, path):
        self._app.access.remove(path)

    def access_exclude_pick(self):
        for path in self._app._pick("folder"):
            self._app.access.exclude(path)
        return True

    def access_unexclude(self, path):
        self._app.access.unexclude(path)

    def access_pause(self, value):
        self._app.access.set_paused(bool(value))

    def settings_get(self):
        return self._app.settings_get()

    def settings_set(self, changes):
        return self._app.settings_set(dict(changes))

    def open_config(self):
        path = Path(__file__).with_name("jarvis_config.py")
        if not path.exists():
            path.write_text("# jarvis_config.py - your personal settings. Never share this file.\n", encoding="utf-8")
        if sys.platform == "win32":
            os.startfile(str(path))
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])


class App:
    def __init__(self, name, brain_state, runtime, access, sounds=True, timing=None, labels=None,
                 user_label="USER", monitor=None, theme="dark", accent="BLUE"):
        self.name_ = name
        self.brain_state = brain_state          # status of each brain, filled in by jarvis.py
        self.runtime = runtime                  # the switches: speak, local_only, think
        self.access = access
        self.sounds = sounds
        self.timing = timing if timing is not None else {}
        self.labels = labels or {}
        self.user_label = user_label
        self.monitor = monitor                  # live system numbers (jarvis_monitor.py)
        self.theme, self.accent_name = self._load_prefs(theme, accent)
        self.flags = {"listening": False, "thinking": False, "speaking": False}
        self.level = 0.0                        # microphone loudness, set by the listening code
        self.window = None
        self._ready = threading.Event()
        self._lock = threading.Lock()
        self._queue = []                        # page calls made before the page finished loading
        self._pending = {}
        self._next = 1
        self.settings_get = lambda: {"groups": []}   # jarvis.py plugs in the settings panel functions
        self.settings_set = lambda changes: {"message": "Settings are not available."}
        self.usage = lambda: {}                   # jarvis.py plugs in the brain usage counter
        self._log, self._log_lock = [], threading.Lock()
        self.install_log_tap()
        # jarvis.py plugs its functions into these:
        self.on_send = self.on_stop = self.on_talk = self.on_restart = self.on_new_chat = lambda *args: None
        self.on_learn = self.on_open_chat = self.on_delete_chat = lambda *args: None
        self.chat_list = lambda: []

    # ---------- SETTINGS THE PAGE REMEMBERS ----------
    @staticmethod
    def _load_prefs(theme, accent):
        try:
            data = json.loads(PREFS.read_text(encoding="utf-8"))
            theme = data.get("theme", theme)
            accent = data.get("accent", accent)
        except (OSError, ValueError):
            pass
        return (theme.lower() if theme.lower() in ("dark", "light") else "dark",
                accent.upper() if accent.upper() in ACCENTS else "BLUE")

    def _save_prefs(self, theme, accent):
        self.theme = str(theme).lower() if str(theme).lower() in ("dark", "light") else "dark"
        self.accent_name = str(accent).upper() if str(accent).upper() in ACCENTS else "BLUE"
        try:
            PREFS.parent.mkdir(exist_ok=True)
            PREFS.write_text(json.dumps({"theme": self.theme, "accent": self.accent_name}), encoding="utf-8")
        except OSError:
            pass

    # ---------- TALKING TO THE PAGE (safe to call from any thread) ----------
    def _eval(self, code):
        try:
            self.window.evaluate_js(code)
        except Exception:
            pass

    def _js(self, code):
        with self._lock:
            if not self._ready.is_set() or self.hidden:
                self._queue.append(code)
                return
        self._eval(code)

    def add_message(self, kind, text, brain=None, seconds=None):
        """kind: user, jarvis, error, note or tool."""
        self._js("hud.message(%s,%s,%s,%s,%s)" % tuple(json.dumps(v) for v in (
            kind, text, brain, seconds, time.strftime("%H:%M"))))

    def set_flag(self, name, value):
        self.flags[name] = value                # the page sees it in the next update

    def load_messages(self, messages):
        self._js("hud.load(" + json.dumps(messages) + ")")

    def clear_chat(self):
        self._js("hud.clear()")

    def stream_text(self, piece):
        """Show a few more words of the answer while it is still being written."""
        self._js("hud.stream(%s)" % json.dumps(piece))

    def stream_end(self, final=False):
        self._js("hud.streamEnd(%s)" % ("true" if final else "false"))

    def install_log_tap(self):
        """Copy everything the program prints, and every error, into the HUD. It shows behind the sphere."""
        app = self

        class Tap:
            def __init__(self, stream):
                self.stream, self.partial = stream, ""

            def write(self, text):
                try:
                    self.stream.write(text)
                except Exception:
                    pass
                *lines, self.partial = (self.partial + text).split("\n")
                for line in lines:
                    app._add_log(line)
                return len(text)

            def flush(self):
                try:
                    self.stream.flush()
                except Exception:
                    pass

            def __getattr__(self, name):
                return getattr(self.stream, name)

        sys.stdout, sys.stderr = Tap(sys.stdout), Tap(sys.stderr)

    def _add_log(self, line):
        line = line.rstrip()
        if not line:
            return
        low = line.lower()
        level = ("e" if any(w in low for w in ("error", "traceback", "exception", "failed"))
                 else "w" if ("warning" in low or "limit" in low) else "i")
        with self._log_lock:
            self._log.append([level, line[:220]])
            del self._log[:-200]

    def _take_log(self):
        """The lines printed since the last update, for the page."""
        with self._log_lock:
            lines, self._log = self._log[-30:], []
        return lines

    def _ask(self, call, default):
        """Show a pop-up in the page and wait for the answer."""
        with self._lock:
            ident = self._next
            self._next += 1
        box = {"event": threading.Event(), "value": default}
        self._pending[ident] = box
        if self.hidden:
            self.show()                          # never leave a question waiting unseen
        self._js(call.replace("@ID@", str(ident)))
        box["event"].wait()
        self._pending.pop(ident, None)
        return box["value"]

    def _resolve(self, ident, value):
        box = self._pending.get(int(ident))
        if box:
            box["value"] = value
            box["event"].set()

    def approve(self, question, title="Jarvis needs your OK", detail=""):
        """Allow or Deny, shown in the page. detail is long text, such as code, kept behind a Show button."""
        return self._ask("hud.approval(@ID@,%s,%s,%s)" % (json.dumps(question), json.dumps(title), json.dumps(detail)), False)

    def choose_items(self, title, items):
        """Tick boxes in the page. Returns the items that were ticked."""
        return self._ask("hud.choose(@ID@,%s,%s)" % (json.dumps(title), json.dumps(list(items))), [])

    def _pick(self, kind):
        dialog = getattr(webview, "FileDialog", None)          # the name differs between pywebview versions
        if dialog is not None:
            mode = dialog.FOLDER if kind == "folder" else dialog.OPEN
        else:
            mode = webview.FOLDER_DIALOG if kind == "folder" else webview.OPEN_DIALOG
        result = self.window.create_file_dialog(mode, allow_multiple=(kind != "folder"))
        return [str(p) for p in (result or [])]

    # ---------- RUNNING THE WINDOW ----------
    def _on_loaded(self):
        if getattr(self, "start_hidden", False):
            self.start_hidden = False
            self.window.hide()
        config = {"name": self.name_, "user": self.user_label, "theme": self.theme, "accent": self.accent_name,
                  "labels": self.labels, "titles": getattr(self, "titles", {}), "sounds": bool(self.sounds),
                  "runtime": {k: bool(v) for k, v in self.runtime.items()}}
        self._eval("hud.config(" + json.dumps(config) + ")")
        with self._lock:
            waiting, self._queue = self._queue, []
            self._ready.set()
        for code in waiting:
            self._eval(code)
        threading.Thread(target=self._tick_loop, daemon=True).start()

    def _on_closed(self):
        for box in list(self._pending.values()):
            box["event"].set()                  # nobody is left to answer

    def _tick_loop(self):
        """Four times a second, send the page the live numbers."""
        while True:
            time.sleep(0.25)
            if self.hidden:
                self._take_log()
                continue
            try:
                payload = {"stats": self.monitor.snapshot() if self.monitor else {},
                           "engines": dict(self.brain_state),
                           "timing": {k: v for k, v in self.timing.items() if v},
                           "flags": {**self.flags, "wake": bool(self.runtime.get("wake"))}, "level": round(self.level, 3),
                           "usage": self.usage(), "log": self._take_log()}
                self.level *= 0.7
                self._eval("hud.update(" + json.dumps(payload) + ")")
            except Exception:
                pass

    hidden = quitting = False
    tray = None

    def show(self):
        if self.window:
            self.window.show()
        self.hidden = False
        threading.Thread(target=self._flush_hidden, daemon=True).start()

    def _flush_hidden(self):
        """Send the HUD what arrived while it was hidden."""
        with self._lock:
            if not self._ready.is_set():
                return
            waiting = list(self._queue)
            self._queue.clear()
        for code in waiting:
            self._eval(code)

    def quit(self):
        self.quitting = True
        if self.tray:
            self.tray.stop()
        self.window.destroy()

    def _on_closing(self):
        """With a tray icon, closing the window only hides it."""
        if self.tray and not self.quitting:
            self.hidden = True
            threading.Timer(0.1, self.window.hide).start()
            return False

    def mainloop(self, tray=False, start_hidden=False):
        if not HTML.exists():
            raise SystemExit("jarvis_hud.html is missing. Save it next to jarvis.py.")
        options = dict(html=HTML.read_text(encoding="utf-8"), js_api=Api(self), width=1360, height=900,
                       min_size=(1100, 760), background_color="#03141a")
        try:
            self.window = webview.create_window(self.name_, text_select=True, **options)
        except TypeError:                       # an older pywebview without text_select
            self.window = webview.create_window(self.name_, **options)
        if tray:
            try:
                import jarvis_tray
                self.tray = jarvis_tray.start(self, self.name_)
                if start_hidden:
                    self.hidden = True
                    self.start_hidden = True
            except Exception as e:              # no pystray or no tray: keep the normal window
                print(f"Tray not available: {e}")
        self.window.events.closing += self._on_closing
        self.window.events.loaded += self._on_loaded
        self.window.events.closed += self._on_closed
        if self.tray:
            try:
                import jarvis_quickbar
                jarvis_quickbar.install(self)
            except Exception as e:
                print(f"Quick bar not available: {e}")
        webview.start()