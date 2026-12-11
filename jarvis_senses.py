"""jarvis_senses.py - the webcam and the wake word. Keep it next to jarvis.py.
The webcam needs opencv-python. The wake word listens to the microphone only while its switch is on,
and the audio is turned into text by Whisper on this computer."""
import re
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

CTX = {"approve": None, "vision": None, "agent_dir": Path.home() / "agent_files"}
DENIED = "The user denied this request."


def init(approve, vision, agent_dir=None):
    CTX.update(approve=approve, vision=vision, agent_dir=Path(agent_dir) if agent_dir else CTX["agent_dir"])


def take_photo(describe: str = "no"):
    """Take one photo with the webcam and save it in agent_files/photos. If describe is yes, Gemini describes the photo (the photo is sent online)."""
    want = describe.strip().lower() == "yes"
    question = ("Take a photo with the webcam?\n\nThe camera light will turn on."
                + ("\n\nThe photo will also be sent to Gemini to describe it." if want else ""))
    if not CTX["approve"](question):
        return DENIED
    try:
        import cv2
    except ImportError:
        return "Error: the webcam needs OpenCV. Run: python -m pip install opencv-python"
    camera = cv2.VideoCapture(0, cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY)
    try:
        if not camera.isOpened():
            return "Error: no webcam could be opened."
        ok, frame = False, None
        for _ in range(8):                    # the first frames are dark while the camera adjusts
            ok, frame = camera.read()
            time.sleep(0.1)
        if not ok or frame is None:
            return "Error: the webcam gave no picture."
    finally:
        camera.release()
    folder = CTX["agent_dir"] / "photos"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"photo_{datetime.now():%Y%m%d_%H%M%S}.jpg"
    cv2.imwrite(str(path), frame)
    if not want:
        return f"Photo saved: {path}"
    _ok, buffer = cv2.imencode(".jpg", frame)
    return f"Photo saved: {path}\n" + CTX["vision"](buffer.tobytes(), "image/jpeg", "Describe what you see in this photo.")


class WakeListener:
    """Listens for the wake word while it is switched on. It pauses while Jarvis is busy."""

    def __init__(self, names, enabled, busy, transcribe, trigger):
        self.names, self.enabled, self.busy = set(names), enabled, busy
        self.transcribe, self.trigger = transcribe, trigger

    def start(self):
        threading.Thread(target=self._loop, daemon=True).start()

    def _capture(self):
        """Wait for someone to speak and return that speech, or None if nothing was said for a while."""
        import numpy as np
        import sounddevice as sd
        rate, chunk = 16000, 1600
        pieces, started, quiet, floor = [], False, 0, 0.004
        deadline = time.time() + 45
        with sd.InputStream(samplerate=rate, channels=1, dtype="float32") as stream:
            while time.time() < deadline and self.enabled() and not self.busy():
                data, _overflow = stream.read(chunk)
                level = float(np.abs(data).mean())
                if not started:
                    if level > max(0.015, floor * 4):
                        started = True
                    else:
                        floor = 0.95 * floor + 0.05 * level
                if started:
                    pieces.append(data)
                    quiet = quiet + 1 if level < max(0.01, floor * 2.5) else 0
                    if quiet >= 7 or len(pieces) >= 40:
                        break
        if not started or len(pieces) < 4:
            return None
        return np.concatenate(pieces)[:, 0].astype("float32")

    def _loop(self):
        while True:
            if not self.enabled() or self.busy():
                time.sleep(0.5)
                continue
            try:
                audio = self._capture()
                if audio is None:
                    continue
                words = re.findall(r"[a-z']+", (self.transcribe(audio) or "").lower())
            except Exception as error:
                print("Wake word paused for a moment:", error)
                time.sleep(3)
                continue
            for i, word in enumerate(words):
                if word in self.names:
                    self.trigger(" ".join(words[i + 1:]))
                    break


TOOLS = [take_photo]