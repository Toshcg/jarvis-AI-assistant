"""jarvis_tray.py - the tray icon. Needs: python -m pip install pystray pillow"""
import pystray
from PIL import Image, ImageDraw

import jarvis_os


def start(app, name):
    """Show the icon in its own thread. Raises if there is no usable tray."""
    image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.ellipse((4, 4, 60, 60), fill=(0, 170, 220, 255))
    draw.ellipse((20, 20, 44, 44), fill=(3, 20, 26, 255))

    def toggle_login(icon, item):
        try:
            jarvis_os.set_autostart(not item.checked)
        except OSError as e:
            app.add_message("note", f"Could not change start at login: {e}")

    menu = pystray.Menu(
        pystray.MenuItem("Open Jarvis", lambda: app.show(), default=True),
        pystray.MenuItem("Start at login", toggle_login,
                         checked=lambda item: jarvis_os.autostart_file().exists()),
        pystray.MenuItem("Quit", lambda: app.quit()))
    icon = pystray.Icon("jarvis", image, name, menu)
    icon.run_detached()
    return icon
