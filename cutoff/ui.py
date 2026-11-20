"""Limit prompt, countdown and settings (architecture §1). Holds no authoritative state."""
import ctypes
import math
import tkinter as tk

from . import enforcer, store, theme

TICK_MS = 250
ERROR_ALREADY_EXISTS = 183


def fmt(seconds):
    s = max(0, math.ceil(seconds))
    h, rest = divmod(s, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def action_phrase(action, soon=False):
    if action == "shutdown":
        return "Shuts down" if not soon else "Shutting down"
    return "Locks" if not soon else "Locking"


def single_instance(home):
    """True if no other Cutoff UI runs for this home. The handle must stay alive, so it's kept on the module."""
    global _mutex
    _mutex = ctypes.windll.kernel32.CreateMutexW(None, False, f"Local\\{enforcer.task_folder(home)}-ui")
    return ctypes.windll.kernel32.GetLastError() != ERROR_ALREADY_EXISTS


def button(parent, text, command, primary=False, font=theme.BUTTON):
    bg, fg = (theme.ACCENT, theme.ACCENT_TEXT) if primary else (theme.SURFACE, theme.TEXT)
    b = tk.Button(parent, text=text, command=command, font=font, bg=bg, fg=fg, activebackground=theme.SURFACE_HOVER,
                  activeforeground=theme.TEXT, relief="flat", bd=0, padx=22, pady=12, cursor="hand2")
    return b


def label(parent, text="", font=theme.BODY, fg=theme.TEXT, **kw):
    return tk.Label(parent, text=text, font=font, fg=fg, bg=kw.pop("bg", theme.BG), **kw)


class App:
    def __init__(self, home, os_):
        self.home, self.os = home, os_
        self.root = tk.Tk()
        self.root.title("Cutoff")
        self.root.configure(bg=theme.BG)
        self.root.protocol("WM_DELETE_WINDOW", lambda: None)  # no closing without a decision
        self.session = None
        self.body = None
        self.status = None

    # ---- lifecycle ---------------------------------------------------------

    def start(self):
        try:
            state = store.load(self.home)
        except store.StateError:
            state = store.reset_corrupt(self.home)
            store.save(self.home, state)
        now = store.now()
        session = state["session"]
        if store.is_due(session, now):
            enforcer.enforce_if_due(self.home, self.os, now)
            return
        if session and session["status"] == "running":
            self.session = session
            self.show_countdown()
        else:
            session = store.begin_choosing(state, now)
            enforcer.schedule_end(self.home, session, self.os.dry_run)
            store.save(self.home, state)
            self.session = session
            self.show_prompt()
        self.tick()
        self.root.mainloop()

    def tick(self):
        left = store.remaining(self.session, store.now())
        if left <= 0:
            enforcer.enforce_if_due(self.home, self.os, session_id=self.session["id"])
            self.root.destroy()
            return
        if self.status:
            self.status(left)
        self.root.after(TICK_MS, self.tick)

    def clear(self):
        if self.body:
            self.body.destroy()
        self.body = tk.Frame(self.root, bg=theme.BG)
        return self.body

    # ---- limit prompt ------------------------------------------------------

    def fullscreen(self):
        self.root.overrideredirect(False)
        self.root.attributes("-fullscreen", True)
        self.root.attributes("-topmost", True)
        self.root.focus_force()

    def show_prompt(self, error=""):
        self.fullscreen()
        state = store.load(self.home)
        settings = state["settings"]
        body = self.clear()
        body.place(relx=0.5, rely=0.5, anchor="center")

        if self.os.dry_run:
            label(body, "DRY RUN · nothing will lock", theme.SMALL, theme.ERROR).pack(pady=(0, 12))
        label(body, "CUTOFF", theme.SMALL, theme.MUTED).pack()
        label(body, "How long will you use this laptop?", theme.TITLE).pack(pady=(6, 28))

        presets = tk.Frame(body, bg=theme.BG)
        presets.pack()
        for minutes in settings["presets_min"]:
            button(presets, f"{minutes} min", lambda m=minutes: self.begin(m), primary=True).pack(side="left", padx=8)

        custom = tk.Frame(body, bg=theme.BG)
        custom.pack(pady=(24, 0))
        label(custom, "Other:", fg=theme.MUTED).pack(side="left", padx=(0, 8))
        entry = tk.Entry(custom, width=5, font=theme.BUTTON, justify="center", bg=theme.SURFACE, fg=theme.TEXT,
                         insertbackground=theme.TEXT, relief="flat")
        entry.pack(side="left", ipady=8)
        entry.bind("<Return>", lambda e: self.begin_custom(entry.get()))
        label(custom, f"min (max {settings['max_minutes']})", fg=theme.MUTED).pack(side="left", padx=8)
        button(custom, "Start", lambda: self.begin_custom(entry.get()), font=theme.BODY).pack(side="left", padx=8)

        label(body, error, theme.BODY, theme.ERROR).pack(pady=(12, 0))
        countdown = label(body, "", theme.BODY, theme.MUTED)
        countdown.pack(pady=(8, 0))
        verb = action_phrase(self.session["end_action"])
        self.status = lambda left: countdown.config(text=f"{verb} in {fmt(left)} if you don't choose.")

        button(body, "Settings", self.show_settings, font=theme.SMALL).pack(pady=(28, 0))

    def begin_custom(self, text):
        try:
            self.begin(int(text.strip()))
        except ValueError:
            self.show_prompt("Type a whole number of minutes.")

    def begin(self, minutes):
        state = store.load(self.home)
        try:
            session = store.start_session(state, minutes, store.now())
            enforcer.schedule_end(self.home, session, self.os.dry_run)  # enforcement first, then commit state
        except store.RuleError as exc:
            self.show_prompt(str(exc).capitalize() + ".")
            return
        except RuntimeError as exc:
            self.show_prompt(f"Couldn't schedule the {session['end_action']}: {exc}")
            return
        store.save(self.home, state)
        self.session = session
        self.show_countdown()

    # ---- settings (only reachable from the prompt, i.e. no running session) --

    def show_settings(self, error=""):
        settings = store.load(self.home)["settings"]
        body = self.clear()
        body.place(relx=0.5, rely=0.5, anchor="center")
        label(body, "Settings", theme.TITLE).grid(row=0, column=0, columnspan=2, pady=(0, 24))

        action = tk.StringVar(value=settings["end_action"])
        label(body, "When time is up:", fg=theme.MUTED).grid(row=1, column=0, sticky="e", padx=12, pady=8)
        radios = tk.Frame(body, bg=theme.BG)
        radios.grid(row=1, column=1, sticky="w")
        for value, text in (("lock", "Lock"), ("shutdown", "Shut down")):
            tk.Radiobutton(radios, text=text, value=value, variable=action, font=theme.BODY, bg=theme.BG,
                           fg=theme.TEXT, selectcolor=theme.SURFACE, activebackground=theme.BG,
                           activeforeground=theme.TEXT).pack(side="left", padx=(0, 16))

        fields = {}
        rows = (("presets_min", "Preset buttons (minutes):", ", ".join(map(str, settings["presets_min"]))),
                ("max_minutes", "Longest session (minutes):", settings["max_minutes"]),
                ("warn_seconds", "Warn before end (seconds):", settings["warn_seconds"]))
        for i, (key, text, value) in enumerate(rows, start=2):
            label(body, text, fg=theme.MUTED).grid(row=i, column=0, sticky="e", padx=12, pady=8)
            e = tk.Entry(body, width=14, font=theme.BODY, bg=theme.SURFACE, fg=theme.TEXT,
                         insertbackground=theme.TEXT, relief="flat")
            e.insert(0, str(value))
            e.grid(row=i, column=1, sticky="w", ipady=6)
            fields[key] = e

        label(body, "Shut down closes apps without saving.", theme.SMALL, theme.MUTED).grid(
            row=5, column=0, columnspan=2, pady=(12, 0))
        label(body, error, theme.BODY, theme.ERROR).grid(row=6, column=0, columnspan=2, pady=(8, 0))
        countdown = label(body, "", theme.BODY, theme.MUTED)
        countdown.grid(row=7, column=0, columnspan=2, pady=(4, 0))
        self.status = lambda left: countdown.config(
            text=f"{action_phrase(self.session['end_action'])} in {fmt(left)} if you don't choose.")

        buttons = tk.Frame(body, bg=theme.BG)
        buttons.grid(row=8, column=0, columnspan=2, pady=(20, 0))
        button(buttons, "Back", lambda: self.show_prompt(), font=theme.BODY).pack(side="left", padx=8)
        button(buttons, "Save", lambda: self.save_settings(action.get(), fields), primary=True,
               font=theme.BODY).pack(side="left", padx=8)

    def save_settings(self, action, fields):
        try:
            changes = {
                "end_action": action,
                "presets_min": [int(p) for p in fields["presets_min"].get().replace(" ", "").split(",") if p],
                "max_minutes": int(fields["max_minutes"].get()),
                "warn_seconds": int(fields["warn_seconds"].get()),
            }
            state = store.load(self.home)
            store.update_settings(state, changes)
        except ValueError as exc:  # RuleError is a ValueError
            msg = str(exc) if isinstance(exc, store.RuleError) else "Use whole numbers."
            self.show_settings(msg[:1].upper() + msg[1:] + ("" if msg.endswith(".") else "."))
            return
        store.save(self.home, state)
        self.session = state["session"]
        self.show_prompt()

    # ---- countdown ---------------------------------------------------------

    def show_countdown(self):
        self.root.attributes("-fullscreen", False)
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        settings = store.load(self.home)["settings"]
        body = self.clear()
        body.pack(fill="both", expand=True)
        text = label(body, "", theme.CLOCK, padx=16, pady=10)
        text.pack(fill="both", expand=True)

        w, h = 300, 48
        self.root.geometry(f"{w}x{h}+{self.root.winfo_screenwidth() - w - 16}+{self.root.winfo_screenheight() - h - 64}")
        verb = action_phrase(self.session["end_action"], soon=True)
        prefix = "DRY RUN · " if self.os.dry_run else ""

        def status(left):
            warn = left <= settings["warn_seconds"]
            bg, fg = (theme.WARN_BG, theme.WARN_TEXT) if warn else (theme.BG, theme.TEXT)
            msg = f"{verb} in {fmt(left)}" if warn else f"{fmt(left)} left"
            body.config(bg=bg)
            text.config(text=prefix + msg, bg=bg, fg=fg)
            if warn:
                self.root.lift()
        self.status = status


def run(home, os_):
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass
    if not single_instance(home):
        return 0
    App(home, os_).start()
    return 0
