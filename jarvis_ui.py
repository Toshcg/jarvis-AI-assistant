"""jarvis_ui.py - the window: chat bubbles, an animated orb, quick buttons and the file access panel.
Keep it in the same folder as jarvis.py."""
import math
import random
import sys
import threading
import time
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox

import customtkinter as ctk  # type: ignore[import-not-found]

ACCENTS = {"Blue": "#3b82f6", "Green": "#22c55e", "Purple": "#a855f7", "Orange": "#f97316", "Pink": "#ec4899"}
STATE_COLORS = {"listening": "#22c55e", "thinking": "#f59e0b", "speaking": "#a855f7"}
DOT_COLORS = {"ok": "#22c55e", "limit": "#f59e0b", "error": "#ef4444", "loading": "#3b82f6",
              "busy": "#3b82f6", "starting": "#3b82f6", "off": "#6b7280", "idle": "#6b7280"}
THINKING = ["Thinking", "Working on it", "Digging through my circuits", "Consulting the archives",
            "Crunching the numbers", "One moment", "Warming up the brain cells"]
CHIPS = [("Weather", "What is the weather like today?"), ("News", "Give me the latest headlines."),
         ("System", "How is my computer doing?"), ("Reminders", "List my reminders."),
         ("Screen", "What is on my screen?"), ("Access", "Which disks and folders can you use?")]


class App(ctk.CTk):
    def __init__(self, name, brain_state, runtime, access, sounds=True):
        super().__init__()
        self.name_ = name
        self.brain_state = brain_state     # status lights, filled in by jarvis.py
        self.runtime = runtime             # the switches: speak, local_only
        self.access = access               # the jarvis_access module
        self.sounds = sounds
        self.accent = ACCENTS["Blue"]
        self.flags = {"listening": False, "thinking": False, "speaking": False}
        self.level = 0.0                   # microphone loudness, set by the listening code
        self._typing = None
        # jarvis.py plugs its functions into these:
        self.on_send = self.on_stop = self.on_talk = self.on_restart = self.on_new_chat = lambda *args: None
        self.on_learn = self.on_open_chat = self.on_delete_chat = lambda *args: None
        self.chat_list = lambda: []

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        self.title(name)
        self.geometry("1040x780")
        self.minsize(780, 540)
        self._build()
        self.bind("<Escape>", lambda e: self.on_stop())
        self.bind("<Control-n>", lambda e: self._new_chat())
        self.bind("<Control-m>", lambda e: self.on_talk())
        self.after(40, self._animate)
        self.after(500, self._refresh_lights)
        self.after(450, self._tick_typing)

    # ---------- BUILDING THE WINDOW ----------
    def _build(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        side = ctk.CTkFrame(self, width=230, corner_radius=0)
        side.grid(row=0, column=0, sticky="nsew")
        side.grid_propagate(False)
        self.side = side
        self.orb = tk.Canvas(side, width=200, height=170, highlightthickness=0, bd=0, cursor="hand2")
        self.orb.pack(pady=(12, 0))
        self.orb.bind("<Button-1>", lambda e: self.on_talk())      # click the orb to talk
        ctk.CTkLabel(side, text=self.name_, font=ctk.CTkFont(size=26, weight="bold")).pack()
        self.status = ctk.CTkLabel(side, text="Starting...", text_color="gray")
        self.status.pack(pady=(0, 8))

        self.lights = {}
        for key, label in (("gemini", "Gemini"), ("openrouter", "OpenRouter free"),
                           ("local", "Local model"), ("speech", "Speech")):
            row = ctk.CTkFrame(side, fg_color="transparent")
            row.pack(fill="x", padx=20, pady=1)
            light = tk.Canvas(row, width=14, height=14, highlightthickness=0, bd=0)
            light.pack(side="left")
            ctk.CTkLabel(row, text=label, anchor="w").pack(side="left", padx=8)
            self.lights[key] = light

        for text, command in (("New chat", self._new_chat), ("Files and disks", self.open_files),
                              ("Restart brains", lambda: self.on_restart())):
            ctk.CTkButton(side, text=text, command=command, height=28).pack(fill="x", padx=20, pady=2)
        for text, command in (("Past chats", self.open_chats), ("Learn from this chat", lambda: self.on_learn())):
            ctk.CTkButton(side, text=text, command=command, height=28).pack(fill="x", padx=20, pady=2)

        speak = ctk.CTkSwitch(side, text="Speak replies",
                              command=lambda: self.runtime.update(speak=bool(speak.get())))
        if self.runtime.get("speak", True):
            speak.select()
        speak.pack(anchor="w", padx=20, pady=(10, 2))
        local = ctk.CTkSwitch(side, text="Local only (private)",
                              command=lambda: self.runtime.update(local_only=bool(local.get())))
        local.pack(anchor="w", padx=20, pady=2)
        think = ctk.CTkSwitch(side, text="Think harder (slower)",
                              command=lambda: self.runtime.update(think=bool(think.get())))
        think.pack(anchor="w", padx=20, pady=2)
        ctk.CTkOptionMenu(side, values=["Dark", "Light"], command=self._theme).pack(fill="x", padx=20, pady=(12, 4))
        ctk.CTkOptionMenu(side, values=list(ACCENTS), command=self._accent).pack(fill="x", padx=20, pady=4)

        main = ctk.CTkFrame(self, fg_color="transparent")
        main.grid(row=0, column=1, sticky="nsew", padx=(0, 10), pady=10)
        main.grid_rowconfigure(0, weight=1)
        main.grid_columnconfigure(0, weight=1)
        self.chat = ctk.CTkScrollableFrame(main, corner_radius=12)
        self.chat.grid(row=0, column=0, sticky="nsew")

        chips = ctk.CTkFrame(main, fg_color="transparent")
        chips.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        for label, prompt in CHIPS:
            ctk.CTkButton(chips, text=label, width=84, height=28, corner_radius=14,
                          fg_color=("gray80", "gray25"), hover_color=("gray70", "gray35"),
                          text_color=("gray10", "gray90"),
                          command=lambda p=prompt: self.on_send(p)).pack(side="left", padx=3)

        bar = ctk.CTkFrame(main, fg_color="transparent")
        bar.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        bar.grid_columnconfigure(0, weight=1)
        self.entry = ctk.CTkEntry(bar, placeholder_text="Type a message, or press Mic...",
                                  height=44, corner_radius=22)
        self.entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.entry.bind("<Return>", lambda e: self._send())
        self.mic = ctk.CTkButton(bar, text="Mic", width=64, height=44, corner_radius=22,
                                 command=lambda: self.on_talk())
        self.mic.grid(row=0, column=1, padx=(0, 8))
        self.send_btn = ctk.CTkButton(bar, text="Send", width=72, height=44, corner_radius=22, command=self._send)
        self.send_btn.grid(row=0, column=2)
        self.stop_btn = ctk.CTkButton(bar, text="Stop", width=72, height=44, corner_radius=22,
                                      fg_color="#dc2626", hover_color="#b91c1c", command=lambda: self.on_stop())
        self._sync_canvas()
        self.after(200, self.entry.focus)

    def _color(self, widget):
        color = widget.cget("fg_color")
        if isinstance(color, (tuple, list)):
            color = color[1] if ctk.get_appearance_mode() == "Dark" else color[0]
        return color

    def _sync_canvas(self):
        self._bg = self._color(self.side)
        self.orb.configure(bg=self._bg)
        for light in self.lights.values():
            light.configure(bg=self._bg)

    def _theme(self, value):
        ctk.set_appearance_mode(value.lower())
        self.after(150, self._sync_canvas)

    def _accent(self, name):
        self.accent = ACCENTS[name]
        self.send_btn.configure(fg_color=self.accent)
        self.mic.configure(fg_color=self.accent)

    def _mix(self, a, b, t):
        """Blend two colours: t=1 gives a, t=0 gives b."""
        ra, ga, ba = [v // 257 for v in self.winfo_rgb(a)]
        rb, gb, bb = [v // 257 for v in self.winfo_rgb(b)]
        return "#%02x%02x%02x" % (int(ra * t + rb * (1 - t)), int(ga * t + gb * (1 - t)), int(ba * t + bb * (1 - t)))

    # ---------- ANIMATION ----------
    def _animate(self):
        t = time.time()
        f = self.flags
        state = "listening" if f["listening"] else "thinking" if f["thinking"] else "speaking" if f["speaking"] else "idle"
        color = STATE_COLORS.get(state, self.accent)
        label = {"listening": "Listening...", "thinking": "Thinking...", "speaking": "Speaking...", "idle": "Ready"}[state]
        if self.status.cget("text") != label:
            self.status.configure(text=label)
        self.level = max(0.0, self.level * 0.85)
        if state == "listening":
            pulse = 4 + self.level * 34
        elif state == "speaking":
            pulse = 8 + 6 * math.sin(t * 9)
        elif state == "thinking":
            pulse = 3 * math.sin(t * 5)
        else:
            pulse = 4 * math.sin(t * 1.6)
        c = self.orb
        c.delete("all")
        cx, cy, base = 100, 85, 38
        for i, k in enumerate((3, 2, 1)):          # glow rings, faintest outside
            r = base + pulse + k * 9
            c.create_oval(cx - r, cy - r, cx + r, cy + r, outline=self._mix(color, self._bg, 0.2 + i * 0.2), width=2)
        r = base + pulse
        c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=color, outline="")
        c.create_oval(cx - r * 0.6, cy - r * 0.7, cx - r * 0.05, cy - r * 0.2,
                      fill=self._mix("#ffffff", color, 0.35), outline="")
        if state == "thinking":
            c.create_arc(cx - r - 14, cy - r - 14, cx + r + 14, cy + r + 14,
                         start=(t * 240) % 360, extent=90, style="arc", outline="#ffffff", width=3)
        self.after(40, self._animate)

    def _refresh_lights(self):
        pulse = int(time.time() * 2) % 2
        for key, canvas in self.lights.items():
            status = self.brain_state.get(key, "idle")
            size = 3 if (status in ("loading", "busy", "starting") and pulse) else 1
            canvas.delete("all")
            canvas.create_oval(size, size, 14 - size, 14 - size, fill=DOT_COLORS.get(status, "#6b7280"), outline="")
        loading = self.brain_state.get("speech") == "loading"
        recording = self.flags["listening"]
        self.mic.configure(state="disabled" if (loading or recording) else "normal",
                           text="..." if loading else ("Rec" if recording else "Mic"))
        self.after(500, self._refresh_lights)

    # ---------- CHAT (safe to call from any thread) ----------
    def add_message(self, kind, text, brain=None, seconds=None):
        """kind: user, jarvis, error, note or tool."""
        self.after(0, lambda: self._add_message(kind, text, brain, seconds))

    def set_flag(self, name, value):
        self.after(0, lambda: self._set_flag(name, value))

    def _set_flag(self, name, value):
        self.flags[name] = value
        if name == "thinking":
            if value:
                self._show_typing()
                self.stop_btn.grid(row=0, column=3, padx=(8, 0))
                self.entry.configure(placeholder_text="Type to add to this request...")
            else:
                self._hide_typing()
                self.stop_btn.grid_remove()
                self.entry.configure(placeholder_text="Type a message, or press Mic...")

    def _add_message(self, kind, text, brain, seconds):
        if kind in ("jarvis", "error"):
            self._hide_typing()
        row = ctk.CTkFrame(self.chat, fg_color="transparent")
        row.pack(fill="x", padx=8, pady=3)
        wrap = max(260, int(self.winfo_width() * 0.5))
        if kind in ("note", "tool"):
            ctk.CTkLabel(row, text=text, text_color="gray", wraplength=wrap * 2,
                         font=ctk.CTkFont(size=12, slant="italic" if kind == "note" else "roman")).pack()
            self._scroll_end()
            return
        mine = kind == "user"
        anchor = "e" if mine else "w"
        column = ctk.CTkFrame(row, fg_color="transparent")
        column.pack(side="right" if mine else "left")
        color = self.accent if mine else ("#7f1d1d" if kind == "error" else ("gray85", "gray20"))
        bubble = ctk.CTkFrame(column, corner_radius=16, fg_color=color)
        bubble.pack(anchor=anchor)
        label = ctk.CTkLabel(bubble, text=text, wraplength=wrap, justify="left", anchor="w", padx=14, pady=9,
                             text_color="white" if (mine or kind == "error") else ("gray10", "gray90"),
                             font=ctk.CTkFont(size=14))
        label.pack()
        label.bind("<Double-Button-1>", lambda e, t=text: self._copy(t))     # double-click to copy
        meta = datetime.now().strftime("%H:%M")
        if brain:
            meta = f"{brain} - {meta}" + (f" - {seconds:.1f}s" if seconds else "")
        ctk.CTkLabel(column, text=meta, text_color="gray", font=ctk.CTkFont(size=11)).pack(anchor=anchor, padx=6)
        self._scroll_end()
        if kind == "jarvis":
            self._chime()

    def _copy(self, text):
        self.clipboard_clear()
        self.clipboard_append(text)
        self._add_message("note", "Copied.", None, None)

    def _chime(self):
        if self.sounds and sys.platform == "win32":
            try:
                import winsound
                winsound.MessageBeep()
            except Exception:
                pass
        elif self.sounds and sys.platform == "darwin":
            import subprocess
            subprocess.Popen(["afplay", "/System/Library/Sounds/Tink.aiff"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _scroll_end(self):
        def go():
            try:
                self.chat._parent_canvas.yview_moveto(1.0)
            except Exception:
                pass
        self.after(60, go)

    def clear_chat(self):
        self._typing = None
        for child in self.chat.winfo_children():
            child.destroy()

    def _new_chat(self):
        self.clear_chat()
        self.on_new_chat()

    def _send(self):
        text = self.entry.get().strip()
        if text:
            self.entry.delete(0, "end")
            self.on_send(text)

    # ---------- THE TYPING INDICATOR ----------
    def _show_typing(self):
        if self._typing:
            return
        row = ctk.CTkFrame(self.chat, fg_color="transparent")
        row.pack(fill="x", padx=8, pady=3)
        bubble = ctk.CTkFrame(row, corner_radius=16, fg_color=("gray85", "gray20"))
        bubble.pack(side="left")
        label = ctk.CTkLabel(bubble, text="", padx=14, pady=9)
        label.pack()
        self._typing = {"row": row, "label": label, "phrase": random.choice(THINKING), "n": 0}
        self._scroll_end()

    def _hide_typing(self):
        if self._typing:
            self._typing["row"].destroy()
            self._typing = None

    def _tick_typing(self):
        t = self._typing
        if t:
            t["n"] += 1
            if t["n"] % 12 == 0:
                t["phrase"] = random.choice(THINKING)
            t["label"].configure(text=t["phrase"] + "." * (t["n"] % 4))
        self.after(450, self._tick_typing)

    # ---------- THE APPROVAL POP-UP (safe to call from any thread) ----------
    def approve(self, question, title="Jarvis needs your OK"):
        """Show Allow and Deny buttons and wait for the click. Closing the window counts as Deny."""
        result = {"ok": False}
        done = threading.Event()

        def show():
            win = ctk.CTkToplevel(self)
            win.title(title)
            win.geometry("540x340")
            win.transient(self)
            win.attributes("-topmost", True)
            ctk.CTkLabel(win, text=title, font=ctk.CTkFont(size=18, weight="bold")).pack(pady=(14, 6))
            box = ctk.CTkTextbox(win, wrap="word", height=190)
            box.pack(fill="both", expand=True, padx=16)
            box.insert("1.0", question)
            box.configure(state="disabled")
            buttons = ctk.CTkFrame(win, fg_color="transparent")
            buttons.pack(pady=12)

            def finish(value):
                result["ok"] = value
                win.destroy()

            ctk.CTkButton(buttons, text="Allow", width=130, fg_color="#16a34a", hover_color="#15803d",
                          command=lambda: finish(True)).pack(side="left", padx=8)
            ctk.CTkButton(buttons, text="Deny", width=130, fg_color="#dc2626", hover_color="#b91c1c",
                          command=lambda: finish(False)).pack(side="left", padx=8)
            win.protocol("WM_DELETE_WINDOW", lambda: finish(False))
            win.bind("<Escape>", lambda e: finish(False))
            win.after(200, lambda: (win.lift(), win.focus_force(), win.grab_set()))
            self.wait_window(win)
            done.set()

        self.after(0, show)
        done.wait()
        return result["ok"]

    # ---------- PAST CHATS AND LEARNING ----------
    def load_messages(self, messages):
        """Show saved messages, a list of (kind, text). Safe to call from any thread."""
        self.after(0, lambda: self.show_history(messages))

    def show_history(self, messages):
        self.clear_chat()
        for kind, text in messages:
            self._add_message(kind, text, None, None)

    def choose_items(self, title, items):
        """Show tick boxes and wait. Returns the items that were ticked. Safe to call from any thread."""
        result = {"chosen": []}
        done = threading.Event()

        def show():
            win = ctk.CTkToplevel(self)
            win.title(title)
            win.geometry("580x440")
            win.transient(self)
            ctk.CTkLabel(win, text=title, font=ctk.CTkFont(size=16, weight="bold")).pack(pady=(14, 6))
            frame = ctk.CTkScrollableFrame(win)
            frame.pack(fill="both", expand=True, padx=14)
            boxes = []
            for item in items:
                var = ctk.BooleanVar(value=True)
                row = ctk.CTkFrame(frame, fg_color="transparent")
                row.pack(fill="x", pady=3)
                ctk.CTkCheckBox(row, text="", variable=var, width=24).pack(side="left")
                ctk.CTkLabel(row, text=item, wraplength=450, justify="left", anchor="w").pack(side="left", padx=4)
                boxes.append((item, var))

            def finish(save):
                result["chosen"] = [i for i, v in boxes if v.get()] if save else []
                win.destroy()

            buttons = ctk.CTkFrame(win, fg_color="transparent")
            buttons.pack(pady=10)
            ctk.CTkButton(buttons, text="Save ticked", fg_color="#16a34a", hover_color="#15803d",
                          command=lambda: finish(True)).pack(side="left", padx=8)
            ctk.CTkButton(buttons, text="Skip", fg_color="#dc2626", hover_color="#b91c1c",
                          command=lambda: finish(False)).pack(side="left", padx=8)
            win.protocol("WM_DELETE_WINDOW", lambda: finish(False))
            win.after(200, lambda: (win.lift(), win.focus_force(), win.grab_set()))
            self.wait_window(win)
            done.set()

        self.after(0, show)
        done.wait()
        return result["chosen"]

    def open_chats(self):
        win = ctk.CTkToplevel(self)
        win.title("Past chats")
        win.geometry("660x520")
        win.transient(self)
        ctk.CTkLabel(win, text="Past chats", font=ctk.CTkFont(size=18, weight="bold")).pack(pady=(14, 6))
        listing = ctk.CTkScrollableFrame(win)
        listing.pack(fill="both", expand=True, padx=14, pady=(0, 14))

        def refresh():
            for child in listing.winfo_children():
                child.destroy()
            chats = self.chat_list()
            if not chats:
                ctk.CTkLabel(listing, text="No saved chats yet.", text_color="gray").pack(pady=20)
            for chat in chats:
                row = ctk.CTkFrame(listing, fg_color="transparent")
                row.pack(fill="x", pady=3)
                label = f"{chat['updated'][:16].replace('T', ' ')}  -  {chat['title']}"
                ctk.CTkLabel(row, text=label, anchor="w", justify="left", wraplength=390).pack(side="left", padx=4)
                ctk.CTkButton(row, text="Delete", width=64, fg_color="#dc2626", hover_color="#b91c1c",
                              command=lambda c=chat["id"]: (self.on_delete_chat(c), refresh())).pack(side="right", padx=3)
                ctk.CTkButton(row, text="Open", width=64,
                              command=lambda c=chat["id"]: (self.on_open_chat(c), win.destroy())).pack(side="right", padx=3)

        refresh()

    # ---------- THE FILES AND DISKS PANEL ----------
    def open_files(self):
        old = getattr(self, "files_win", None)
        if old is not None and old.winfo_exists():
            old.focus()
            return
        win = ctk.CTkToplevel(self)
        self.files_win = win
        win.title("Files and disks")
        win.geometry("660x580")
        win.transient(self)
        ctk.CTkLabel(win, text="Files and disks Jarvis can use", font=ctk.CTkFont(size=18, weight="bold")).pack(pady=(14, 2))
        ctk.CTkLabel(win, wraplength=610, justify="left", text_color="gray",
                     text=("Everything you add starts read-only. System folders and password or key files are always "
                           "blocked. What Jarvis reads is sent to the online AI unless Local only is switched on. "
                           "Your agent_files folder is always available.")).pack(padx=16)
        pause = ctk.CTkSwitch(win, text="Pause all file access (only agent_files works)",
                              command=lambda: self.access.set_paused(bool(pause.get())))
        if self.access.paused():
            pause.select()
        pause.pack(anchor="w", padx=18, pady=8)
        listing = ctk.CTkScrollableFrame(win, height=260)
        listing.pack(fill="both", expand=True, padx=14)
        bar = ctk.CTkFrame(win, fg_color="transparent")
        bar.pack(fill="x", padx=14, pady=12)

        def refresh():
            for child in listing.winfo_children():
                child.destroy()
            for e in self.access.entries():
                row = ctk.CTkFrame(listing, fg_color="transparent")
                row.pack(fill="x", pady=2)
                ctk.CTkLabel(row, text=e["path"], anchor="w", justify="left", wraplength=330).pack(side="left", padx=4)
                if e.get("fixed"):
                    ctk.CTkLabel(row, text="always on, read and write", text_color="gray").pack(side="right", padx=4)
                    continue
                ctk.CTkButton(row, text="Remove", width=70, fg_color="#dc2626", hover_color="#b91c1c",
                              command=lambda p=e["path"]: (self.access.remove(p), refresh())).pack(side="right", padx=4)
                seg = ctk.CTkSegmentedButton(
                    row, values=["Read", "Read + write"],
                    command=lambda v, p=e["path"]: self.access.set_mode(p, "write" if v != "Read" else "read"))
                seg.set("Read + write" if e["mode"] == "write" else "Read")
                seg.pack(side="right", padx=4)
            for x in self.access.excluded():
                row = ctk.CTkFrame(listing, fg_color="transparent")
                row.pack(fill="x", pady=2)
                ctk.CTkLabel(row, text="Excluded: " + x, anchor="w", justify="left", wraplength=400,
                             text_color="#f59e0b").pack(side="left", padx=4)
                ctk.CTkButton(row, text="Remove", width=70,
                              command=lambda p=x: (self.access.unexclude(p), refresh())).pack(side="right", padx=4)

        def add_path(path):
            if not path:
                return
            question = (f"Let Jarvis read everything under:\n\n{path}\n\n"
                        "System folders and credential files stay blocked.")
            if messagebox.askyesno("Allow access?", question, parent=win):
                if not self.access.add(path, "read"):
                    messagebox.showinfo("Blocked", "That location is blocked and cannot be added.", parent=win)
                refresh()

        def add_files():
            for name in filedialog.askopenfilenames(parent=win):
                self.access.add(name, "read")
            refresh()

        def add_excluded():
            path = filedialog.askdirectory(parent=win)
            if path:
                self.access.exclude(path)
                refresh()

        drive_box = ctk.CTkOptionMenu(bar, values=self.access.drives() or ["none"], width=90)
        drive_box.pack(side="left")
        ctk.CTkButton(bar, text="Add drive", width=90, command=lambda: add_path(drive_box.get())).pack(side="left", padx=6)
        ctk.CTkButton(bar, text="Add folder...", width=110,
                      command=lambda: add_path(filedialog.askdirectory(parent=win))).pack(side="left", padx=6)
        ctk.CTkButton(bar, text="Add files...", width=100, command=add_files).pack(side="left", padx=6)
        ctk.CTkButton(bar, text="Exclude folder...", width=120, command=add_excluded).pack(side="left", padx=6)
        refresh()