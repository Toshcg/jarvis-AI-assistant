"""jarvis_quickbar.py - the Ctrl+Shift+J quick command bar. Needs: python -m pip install pynput"""
import re
import sys
import threading
import time

import webview

import jarvis_os



def current_opacity():
    """The opacity from the settings panel (saved in .jarvis/settings.json), then jarvis_config.py, then 0.92.
    Read each time the bar opens, so a change in the panel applies the next time."""
    try:
        import jarvis_settings
        saved = jarvis_settings._read().get("QUICKBAR_OPACITY")
        if saved is not None:
            return float(saved)
    except Exception:
        pass
    try:
        from jarvis_config import QUICKBAR_OPACITY
        return float(QUICKBAR_OPACITY)
    except Exception:
        return 0.92

TITLE = "Jarvis Quick Bar"
PAGE = """<meta charset="utf-8"><style>
body{margin:0;padding:12px;background:#03141a;color:#cfefff;font:14px Segoe UI,sans-serif;overflow:hidden}
#row{display:flex;gap:6px}input{flex:1;min-width:0;padding:9px;background:#08242e;color:#fff;border:1px solid #0af;border-radius:6px}
button{background:#08242e;color:#cfefff;border:1px solid #0af;border-radius:6px;cursor:pointer}
#out{margin-top:8px;height:200px;overflow:auto;white-space:pre-wrap}#state{color:#7ab;font-size:12px}
#ask{display:none;margin-top:8px}#ask button{padding:7px 22px;margin-right:8px}
#detail{max-height:70px;margin:0 0 6px;overflow:auto;white-space:pre-wrap;background:#08242e;padding:6px;font:12px Consolas,monospace}
#question{white-space:pre-wrap;max-height:48px;overflow:auto;margin-bottom:6px}</style>
<div id="row"><input id="q" placeholder="Ask Jarvis, Enter to send, Esc to close">
<button id="mic">Voice</button><button id="big">Expand</button></div><div id="state"></div><div id="ask"><b id="title"></b><div id="question"></div><pre id="detail"></pre><button id="yes">Allow</button><button id="no">Deny</button></div><div id="out"></div>
<script>
const $=id=>document.getElementById(id);
addEventListener('keydown',e=>{
 if(e.key==='Escape') pywebview.api.dismiss();
 if(e.key==='Enter'&&e.target===$('q')&&$('q').value.trim()){pywebview.api.send($('q').value.trim());$('q').value='';}});
let asking=0;
$('yes').onclick=()=>pywebview.api.answer(asking,true);
$('no').onclick=()=>pywebview.api.answer(asking,false);
$('mic').onclick=()=>pywebview.api.talk();
$('big').onclick=()=>pywebview.api.expand();
addEventListener('pywebviewready',()=>setInterval(async()=>{
 const s=await pywebview.api.state(); $('state').textContent=s.status;
 const a=s.ask; asking=a?a.id:0; $('ask').style.display=a?'block':'none'; $('out').style.display=a?'none':'block';
 if(a){$('title').textContent=a.title;$('question').textContent=a.question;$('detail').textContent=a.detail;$('detail').style.display=a.detail?'block':'none';}
 if($('out').textContent!==s.text){$('out').textContent=s.text;$('out').scrollTop=1e9;}},300));
</script>"""


def set_window_opacity(title, alpha):
    """Make the bar see-through (Windows). 1.0 is solid, 0.3 the least visible.
    Does nothing where unsupported (Linux for now)."""
    if not jarvis_os.IS_WINDOWS:
        return False
    import ctypes
    user32 = ctypes.windll.user32
    hwnd = user32.FindWindowW(None, title)
    if not hwnd:
        return False
    GWL_EXSTYLE, WS_EX_LAYERED, LWA_ALPHA = -20, 0x80000, 2
    style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_LAYERED)
    user32.SetLayeredWindowAttributes(hwnd, 0, int(max(0.3, min(1.0, float(alpha))) * 255), LWA_ALPHA)
    return True


class Bar:
    def __init__(self, app):
        self.app, self.window, self.visible = app, None, False
        self.lines, self.live = [], ""
        self.ask, self.asked = None, 0
        self.reply, self.answered, self.lock = False, threading.Event(), threading.Lock()

    # called by the page
    def send(self, text):
        self.app.on_send(str(text))

    def talk(self):
        self.app.on_talk()

    def answer(self, ident, ok):
        if self.ask and ident == self.ask["id"]:
            self.reply = bool(ok)
            self.ask = None
            self.answered.set()

    def deny(self):
        if self.ask:
            self.answer(self.ask["id"], False)

    def state(self):
        f = self.app.flags
        status = next((k.title() + "..." for k in ("listening", "thinking", "speaking") if f.get(k)), "")
        text = "\n\n".join(self.lines[-6:] + ([self.live] if self.live else []))
        return {"status": status, "text": text, "ask": self.ask}


def _mac_hotkey_wanted():
    try:
        import jarvis_config
        return bool(getattr(jarvis_config, "MAC_HOTKEY", False))
    except ImportError:
        return False


def install(app):
    """Create the hidden bar. Call before webview.start()."""
    bar = Bar(app)

    def hide():
        bar.deny()                  # closing the bar never means yes
        bar.visible = False
        bar.window.hide()

    def toggle():
        if bar.visible:
            hide()
            return
        bar.visible = True
        bar.window.show()
        time.sleep(0.15)
        set_window_opacity(TITLE, current_opacity())
        jarvis_os.focus_window(TITLE)
        bar.window.evaluate_js("document.getElementById('q').focus()")

    def show():
        bar.visible = True
        bar.window.show()
        time.sleep(0.15)
        set_window_opacity(TITLE, current_opacity())
        jarvis_os.focus_window(TITLE)

    hud_approve = app.approve

    def approve(question, title="Jarvis needs your OK", detail=""):
        """Ask in the bar when it is in use or the HUD is in the tray; otherwise ask in the HUD."""
        if not (bar.visible or app.hidden):
            return hud_approve(question, title, detail)
        with bar.lock:
            bar.asked += 1
            bar.answered.clear()
            bar.reply = False
            bar.ask = {"id": bar.asked, "question": str(question), "title": str(title), "detail": str(detail)}
            show()
            bar.answered.wait()
            ok = bar.reply
            if ok and re.search("capture|screenshot", str(question), re.I):
                bar.window.hide()            # keep the bar out of the picture, then bring it back
                time.sleep(0.4)
                threading.Timer(2.0, lambda: bar.visible and show()).start()
            return ok

    def expand():
        hide()
        app.show()

    class Api:                      # only these methods are visible to the page
        def send(self, text):
            bar.send(text)

        def talk(self):
            bar.talk()

        def state(self):
            return bar.state()

        def answer(self, ident, ok):
            bar.answer(ident, ok)

        def dismiss(self):
            hide()

        def expand(self):
            expand()

    bar.window = webview.create_window(TITLE, html=PAGE, js_api=Api(), width=640, height=300,
                                       frameless=True, on_top=True, hidden=True, easy_drag=True)

    # copy what the HUD receives into the bar
    message, stream, quit_app = app.add_message, app.stream_text, app.quit

    def add_message(kind, text, *args, **kwargs):
        if kind == "user":
            bar.lines, bar.live = [f"You: {text}"], ""
        elif kind in ("jarvis", "error", "note"):
            bar.lines.append(str(text))
            bar.live = ""
        message(kind, text, *args, **kwargs)

    def stream_text(piece):
        bar.live += piece
        stream(piece)

    def quit_all():
        app.quitting = True
        bar.deny()
        bar.window.destroy()        # webview only exits when every window is gone
        quit_app()

    def closing():
        if not app.quitting:
            threading.Timer(0.1, hide).start()
            return False

    app.add_message, app.stream_text, app.quit = add_message, stream_text, quit_all
    app.approve = approve
    app.bar_is_open = lambda: bar.visible
    bar.window.events.closing += closing
    # the menu item runs in its own thread: on a Mac, calling the page from the menu thread would freeze
    app.toggle_bar = lambda: threading.Thread(target=toggle, daemon=True).start()
    if sys.platform != "darwin":
        jarvis_os.start_hotkey("<ctrl>+<shift>+j", toggle)
    elif _mac_hotkey_wanted():                  # off by default: the key listener can crash on some Macs
        jarvis_os.start_hotkey("<cmd>+<shift>+j", toggle)