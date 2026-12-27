"""jarvis_dialogs.py - the pop-up windows: approvals, tick lists, past chats, files and disks, notes, settings.
Keep it next to jarvis.py. jarvis_ui.py mixes it into the main window."""
import os
import subprocess
import sys
import threading
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk


class Dialogs:
    def approve(self, question, title="Jarvis needs your OK", detail=""):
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
            box.insert("1.0", question + ("\n\n--- FULL CODE ---\n" + detail if detail else ""))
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

    def open_notes(self):
        self.unread = 0
        win = ctk.CTkToplevel(self)
        win.title("Notifications")
        win.geometry("560x400")
        win.transient(self)
        ctk.CTkLabel(win, text="Notifications", font=ctk.CTkFont(size=18, weight="bold")).pack(pady=(14, 6))
        box = ctk.CTkTextbox(win, wrap="word")
        box.pack(fill="both", expand=True, padx=14, pady=(0, 14))
        box.insert("1.0", "\n".join(self.notes[-40:]) or "Nothing yet.")
        box.configure(state="disabled")

    def open_settings(self):
        win = ctk.CTkToplevel(self)
        win.title("Settings")
        win.geometry("520x360")
        win.transient(self)
        ctk.CTkLabel(win, text="Settings", font=ctk.CTkFont(size=18, weight="bold")).pack(pady=(14, 4))
        text = ("Settings live in jarvis_config.py, next to jarvis.py. Change a value there and restart Jarvis.\n\n"
                + "\n".join(f"{k}: {v}" for k, v in self.labels.items()))
        ctk.CTkLabel(win, text=text, justify="left", wraplength=470).pack(padx=16, pady=6)

        def open_file():
            path = Path(__file__).with_name("jarvis_config.py")
            if not path.exists():
                path.write_text("# jarvis_config.py - your personal settings. Never share this file.\n", encoding="utf-8")
            if sys.platform == "win32":
                os.startfile(str(path))
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(path)])
            else:
                subprocess.Popen(["xdg-open", str(path)])

        ctk.CTkButton(win, text="Open jarvis_config.py", command=open_file).pack(pady=10)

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