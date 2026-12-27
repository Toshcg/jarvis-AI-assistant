"""jarvis_quickbar.py - the Ctrl+Shift+J quick command bar. Needs: python -m pip install pynput"""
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
#out{margin-top:8px;height:200px;overflow:auto;white-space:pre-wrap}#state{color:#7ab;font-size:12px}</style>
<div id="row"><input id="q" placeholder="Ask Jarvis, Enter to send, Esc to close">
<button id="mic">Voice</button><button id="big">Expand</button></div><div id="state"></div><div id="out"></div>
<script>
const $=id=>document.getElementById(id);
addEventListener('keydown',e=>{
 if(e.key==='Escape') pywebview.api.dismiss();
 if(e.key==='Enter'&&e.target===$('q')&&$('q').value.trim()){pywebview.api.send($('q').value.trim());$('q').value='';}});
$('mic').onclick=()=>pywebview.api.talk();
$('big').onclick=()=>pywebview.api.expand();
addEventListener('pywebviewready',()=>setInterval(async()=>{
 const s=await pywebview.api.state(); $('state').textContent=s.status;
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

    # called by the page
    def send(self, text):
        self.app.on_send(str(text))

    def talk(self):
        self.app.on_talk()

    def state(self):
        f = self.app.flags
        status = next((k.title() + "..." for k in ("listening", "thinking", "speaking") if f.get(k)), "")
        text = "\n\n".join(self.lines[-6:] + ([self.live] if self.live else []))
        return {"status": status, "text": text}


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
        bar.window.destroy()        # webview only exits when every window is gone
        quit_app()

    def closing():
        if not app.quitting:
            threading.Timer(0.1, hide).start()
            return False

    app.add_message, app.stream_text, app.quit = add_message, stream_text, quit_all
    bar.window.events.closing += closing
    # the menu item runs in its own thread: on a Mac, calling the page from the menu thread would freeze
    app.toggle_bar = lambda: threading.Thread(target=toggle, daemon=True).start()
    if sys.platform != "darwin":
        jarvis_os.start_hotkey("<ctrl>+<shift>+j", toggle)
    elif _mac_hotkey_wanted():                  # off by default: the key listener can crash on some Macs
        jarvis_os.start_hotkey("<cmd>+<shift>+j", toggle)
