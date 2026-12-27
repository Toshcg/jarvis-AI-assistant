"""jarvis_speech.py - how Jarvis speaks. Replies are cut into sentences, so speech starts after the first one
instead of after the whole reply. Piper stays running with its voice loaded, the next sentence is made while
the current one plays, and Gemini answers can be spoken while they are still being written.
Keep it next to jarvis.py."""
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"
CFG = {"get": lambda name, default=None: default, "ui": {"app": None}, "speaker": None}
STREAM = {"streamer": None}                   # speaks the answer that is being written right now
_PIPER = {"engine": None, "failed": 0}
_PIPER_LOCK = threading.Lock()


def init(get_setting, ui):
    """jarvis.py passes a function that reads its settings, and its UI dictionary."""
    CFG["get"], CFG["ui"] = get_setting, ui


def _s(name, default=None):
    value = CFG["get"](name, default)
    return default if value is None else value


def clean_for_speech(text):
    """Remove marks that sound odd when read aloud: links, markdown symbols and code ticks."""
    text = re.sub(r"https?://\S+", "a link", text)
    text = re.sub(r"[*_`#>|~]+", " ", text)
    return " ".join(text.split())


def shorten_for_speech(text):
    """Clean a reply for speaking, and cut a long one at a sentence end so the rest stays on screen."""
    text = clean_for_speech(text)
    limit = int(_s("SPEAK_MAX_CHARS", 600))
    if len(text) <= limit:
        return text
    cut = max(text.rfind(mark + " ", 0, limit) for mark in (".", "!", "?"))
    return text[:cut + 1 if cut > 100 else limit] + " The rest is on the screen."


def split_sentences(text, max_len=220):
    """Cut text into sentence-sized pieces, so speech can start after the first one."""
    out, current = [], ""
    for piece in re.split(r"(?<=[.!?])\s+", " ".join(text.split())):
        while len(piece) > max_len:               # a very long sentence: cut it at a comma or a space
            cut = max(piece.rfind(", ", 0, max_len), piece.rfind(" ", 0, max_len))
            cut = cut if cut > 40 else max_len
            out.append((current + " " + piece[:cut]).strip())
            current, piece = "", piece[cut:].lstrip(", ")
        current = (current + " " + piece).strip()
        if len(current) >= 40:
            out.append(current)
            current = ""
    if current:
        out.append(current)
    return out


def piper_ready():
    exe, voice = _s("PIPER_EXE", ""), _s("PIPER_VOICE", "")
    return bool(exe and voice and Path(exe).is_file() and Path(voice).is_file())


class PiperEngine:
    """One Piper process that stays running, so the voice is loaded only once. Each sentence is sent as a line
    of JSON and comes back as a finished .wav file at a path we choose."""

    def __init__(self, exe, voice, speed):
        import atexit
        self.folder = Path(tempfile.gettempdir()) / f"jarvis_tts_{os.getpid()}"
        self.folder.mkdir(exist_ok=True)
        command = [str(exe), "--model", str(voice), "--json-input", "--output_dir", str(self.folder)]
        if speed and abs(speed - 1.0) > 0.01:
            command += ["--length_scale", str(speed)]
        flags = subprocess.CREATE_NO_WINDOW if IS_WINDOWS else 0
        self.proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     text=True, encoding="utf-8", cwd=str(Path(exe).parent), creationflags=flags)
        self.lock = threading.Lock()
        self.count = 0
        self.speed = speed
        atexit.register(self.close)

    def alive(self):
        return self.proc.poll() is None

    def make(self, text, timeout=60):
        """Turn one sentence into a .wav file and return its path, or None if Piper failed."""
        with self.lock:
            if not self.alive():
                return None
            self.count += 1
            path = self.folder / f"s{self.count}.wav"
            started = time.time()
            try:
                self.proc.stdin.write(json.dumps({"text": " ".join(text.split()), "output_file": str(path)}) + "\n")
                self.proc.stdin.flush()
            except OSError:
                self.close()
                return None
            last = -1
            while time.time() - started < timeout:
                if not self.alive():
                    return None
                size = path.stat().st_size if path.exists() else 0
                if size > 44 and size == last:    # the file has stopped growing: it is finished
                    break
                last = size
                time.sleep(0.05)
            else:
                self.close()
                return None
        if time.time() - started > 3:
            print(f"Piper needed {time.time() - started:.1f} s for {len(text)} characters.")
        return path

    def close(self):
        try:
            self.proc.kill()
        except OSError:
            pass
        shutil.rmtree(self.folder, ignore_errors=True)


def piper_engine():
    """The running Piper helper, started on first use. None if Piper is not set up or keeps failing."""
    with _PIPER_LOCK:
        if not piper_ready() or _PIPER["failed"] >= 2:
            return None
        engine = _PIPER["engine"]
        if engine is not None and engine.speed != float(_s("PIPER_SPEED", 1.0)):
            with engine.lock:                      # let the sentence being made finish first
                engine.close()
            engine = None
        if engine is None or not engine.alive():
            try:
                engine = _PIPER["engine"] = PiperEngine(Path(_s("PIPER_EXE")), Path(_s("PIPER_VOICE")),
                                                        float(_s("PIPER_SPEED", 1.0)))
            except OSError as error:
                print("Piper could not start:", error)
                _PIPER["failed"] += 1
                return None
        return engine


def warm_voice():
    """Start Piper in the background, so the first spoken sentence does not wait for the voice to load."""
    engine = piper_engine()
    if engine:
        path = engine.make("Ready.", timeout=120)
        if path:
            Path(path).unlink(missing_ok=True)
        else:
            _PIPER["failed"] += 1


class SentenceStreamer:
    """Receives an answer a few words at a time and speaks each sentence as soon as it is complete."""

    def __init__(self):
        self.buffer, self.hold = "", ""
        self.spoke = False
        self.dead = False                         # set when the answer was dropped or has been finished
        self.skipped = False
        self.count = 0                            # characters spoken so far

    def cancel(self):
        self.dead = True

    def _emit(self, text):
        text = clean_for_speech(text)
        if self.dead or not text:
            return
        if self.count >= int(_s("SPEAK_MAX_CHARS", 600)):
            self.skipped = True
            return
        self.count += len(text)
        self.spoke = True
        CFG["speaker"].say(text)

    def feed(self, piece):
        if self.dead:
            return
        *done, self.buffer = re.split(r"(?<=[.!?])\s+", self.buffer + piece)
        for sentence in done:
            self.hold = (self.hold + " " + sentence).strip()
            if len(self.hold) >= (40 if self.spoke else 25):
                self._emit(self.hold)
                self.hold = ""

    def finish(self):
        """The answer is complete: speak what is left."""
        if self.dead:
            return
        self._emit(self.hold + " " + self.buffer)
        if self.skipped:
            CFG["speaker"].say("The rest is on the screen.")
        self.hold = self.buffer = ""
        self.dead = True


class Speaker:
    """Speaks in the background so Jarvis stays responsive. stop() cuts it off at once."""

    def __init__(self):
        self.q = queue.Queue()                    # sentences waiting to be spoken, as (generation, text)
        self.proc = None
        self.stop_flag = threading.Event()
        self.generation = 0                       # changes on stop(), so older sentences are dropped
        self.item_generation = 0
        self.ahead = {}                           # sentences already made into sound while the one before plays
        self.ahead_lock = threading.Lock()
        CFG["speaker"] = self
        threading.Thread(target=self._loop, daemon=True).start()

    muted = False

    def hush(self):
        """Stop talking, and keep quiet for the rest of the answer being written."""
        self.stop()
        self.muted = True

    def say(self, text):
        app = CFG["ui"]["app"]
        bar_open = getattr(app, "bar_is_open", None)
        if getattr(app, "hidden", False) or (bar_open and bar_open()):
            return                      # quick bar or tray: text only
        app = CFG["ui"]["app"]
        if self.muted and app and app.flags.get("thinking"):
            return
        self.muted = False
        self.stop_flag.clear()
        text = shorten_for_speech(text)
        parts = split_sentences(text) if piper_ready() else [text]
        for part in parts:
            if part:
                self.q.put((self.generation, part))

    def stop(self):
        self.stop_flag.set()
        self.generation += 1
        self._purge_audio()
        try:
            while True:
                self.q.get_nowait()
        except queue.Empty:
            pass
        proc = self.proc
        if proc is not None and proc.poll() is None:
            try:
                proc.kill()
            except OSError:
                pass
        app = CFG["ui"]["app"]
        if app:
            app.set_flag("speaking", False)

    def _loop(self):
        while True:
            generation, text = self.q.get()
            if generation != self.generation or self.stop_flag.is_set():
                continue
            self.item_generation = generation
            app = CFG["ui"]["app"]
            if app:
                app.set_flag("speaking", True)
            try:
                self._speak(text)
            except Exception as error:
                print("Speech failed:", error)
            if app and self.q.empty():
                app.set_flag("speaking", False)

    def _run(self, command, data=None, cwd=None):
        flags = subprocess.CREATE_NO_WINDOW if IS_WINDOWS else 0
        proc = subprocess.Popen(command, stdin=subprocess.PIPE if data is not None else None,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=cwd, creationflags=flags)
        self.proc = proc
        try:
            proc.communicate(data, timeout=120)
        except Exception:
            proc.kill()
        finally:
            self.proc = None
        return proc.returncode

    def _purge_audio(self):
        """Cut off a sound that is playing right now, and forget sentences that were made ahead."""
        if IS_WINDOWS:
            try:
                import winsound
                winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:
                pass
        with self.ahead_lock:
            self.ahead.clear()

    def _take_ahead(self, text):
        with self.ahead_lock:
            item = self.ahead.pop(text, None)
        if item is None:
            return None
        item["done"].wait(120)
        return item["path"]

    def _start_ahead(self, engine, text):
        """Make the next sentence into sound in the background while the current one plays."""
        with self.ahead_lock:
            if text in self.ahead:
                return
            item = self.ahead[text] = {"done": threading.Event(), "path": None}

        def work():
            item["path"] = engine.make(text)
            item["done"].set()

        threading.Thread(target=work, daemon=True).start()

    def _play(self, path):
        try:
            if IS_WINDOWS:
                import winsound
                winsound.PlaySound(str(path), winsound.SND_FILENAME)
            else:
                for player in (["afplay"], ["aplay", "-q"], ["paplay"], ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet"]):
                    if shutil.which(player[0]):
                        self._run(player + [str(path)])
                        break
        finally:
            Path(path).unlink(missing_ok=True)

    def _piper(self, text):
        """Speak with Piper. One Piper process stays running with the voice loaded, the next sentence is made
        while the current one plays, and winsound plays the sound, so there is no start-up delay."""
        engine = piper_engine()
        if engine is None:
            return self._piper_oneshot(text)
        path = self._take_ahead(text) or engine.make(text)
        if path is None:
            _PIPER["failed"] += 1
            return self._piper_oneshot(text)
        with self.q.mutex:
            upcoming = self.q.queue[0] if self.q.queue else None
        if upcoming and upcoming[0] == self.generation:
            self._start_ahead(engine, upcoming[1])
        if self.stop_flag.is_set() or self.item_generation != self.generation:
            Path(path).unlink(missing_ok=True)
            return True
        self._play(path)
        return True

    def _piper_oneshot(self, text):
        """The older way, used if the running Piper helper cannot start: one Piper run for each piece of text."""
        if not piper_ready():
            return False
        exe, voice = Path(_s("PIPER_EXE")), Path(_s("PIPER_VOICE"))
        out = Path(tempfile.gettempdir()) / f"jarvis_voice_{os.getpid()}.wav"
        try:
            code = self._run([str(exe), "--model", str(voice), "--output_file", str(out)],
                             text.encode("utf-8"), cwd=str(exe.parent))
            if self.stop_flag.is_set():
                return True
            if code != 0 or not out.exists():
                return False
            self._play(out)
            return True
        finally:
            out.unlink(missing_ok=True)

    def _speak(self, text):
        text = " ".join(text.split())
        if not text or self._piper(text):
            return
        if IS_WINDOWS:
            voice = _s("WINDOWS_VOICE", "")
            script = ("[Console]::InputEncoding = [Text.Encoding]::UTF8; Add-Type -AssemblyName System.Speech; "
                      "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                      + (f"$s.SelectVoice('{voice}'); " if voice else "")
                      + f"$s.Rate = {_s('WINDOWS_RATE', 0)}; $s.Volume = {_s('WINDOWS_VOLUME', 100)}; "
                        "$s.Speak([Console]::In.ReadToEnd())")
            self._run(["powershell", "-NoProfile", "-Command", script], text.encode("utf-8"))
        elif sys.platform == "darwin":
            voice = _s("MAC_VOICE", "")
            args = ["say", "-r", str(_s("MAC_SPEECH_RATE", 185))] + (["-v", voice] if voice else [])
            self._run(args, text.encode("utf-8"))
        else:
            engine = shutil.which("espeak-ng") or shutil.which("espeak")
            if engine is None:
                print("(No voice installed. Run: sudo apt install espeak-ng)")
                return
            self._run([engine, "-v", _s("VOICE", "en-us"), "-s", str(_s("SPEECH_SPEED", 165)), "--stdin"],
                      text.encode("utf-8"))