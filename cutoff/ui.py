"""Limit prompt, settings and countdown in the Sunrise look (architecture §1). Holds no authoritative state."""
import ctypes
import math
import tkinter as tk
from tkinter import font as tkfont

from datetime import timedelta

from . import enforcer, scene, store, theme, tray, usage

MIN_TICK_MS = 50
CLICK_POLL_MS = 150   # how often a tray click flag is picked up
USAGE_PAGE_H = 990    # usage page height in its 1366x768 design coordinates (taller than the screen: it scrolls)
ERROR_ALREADY_EXISTS = 183
QUESTION = "How long will you use this laptop?"
SUBTITLE = "Decide now, while you're fresh. At zero, it locks."


def fmt(seconds):
    s = max(0, math.ceil(seconds))
    h, rest = divmod(s, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def action_phrase(action, soon=False):
    if action == "shutdown":
        return "Shuts down" if not soon else "Shutting down"
    return "Locks" if not soon else "Locking"


WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December")


def day_tip(d):
    """Hover text for a heatmap day."""
    label = f"{WEEKDAYS[d.date.weekday()][:3]} {d.date.day} {MONTHS[d.date.month - 1][:3]}"
    if not d.has_data:
        return f"{label} · no data yet"
    n = len(d.breaks)
    return f"{label} · {usage.fmt_minutes(d.total)} in {n} {'break' if n == 1 else 'breaks'}" if n else f"{label} · no breaks"


def timeline_range(d):
    """(from_hour, to_hour) for a day's timeline: its active hours plus a margin, at least 6 hours."""
    if not d.pieces:
        return 8, 24
    lo = max(0, int(d.pieces[0].start_min // 60) - 1)
    hi = min(24, max(math.ceil((p.start_min + max(p.minutes, p.brk.limit if p.brk.start.date() == d.date else 0)) / 60)
                     for p in d.pieces) + 1)
    while hi - lo < 6:
        if lo > 0:
            lo -= 1
        if hi - lo < 6 and hi < 24:
            hi += 1
    return lo, hi


def icon_label(left, warn):
    """What the tray icon shows: seconds in the warning (<100 s), else minutes, else hours from 100 min."""
    s = max(0, math.ceil(left))
    if warn and s < 100:
        return str(s)
    m = math.ceil(s / 60)
    return f"{m // 60}h" if m >= 100 else str(m)


def tooltip(left, session):
    verb = "shuts down" if session["end_action"] == "shutdown" else "locks"
    at = store.ends_at(session).astimezone().strftime("%H:%M")
    return f"Cutoff · {fmt(left)} left · {verb} at {at}"


def single_instance(home):
    """True if no other Cutoff UI runs for this home. The handle must stay alive, so it's kept on the module."""
    global _mutex
    _mutex = ctypes.windll.kernel32.CreateMutexW(None, False, f"Local\\{enforcer.task_folder(home)}-ui")
    return ctypes.windll.kernel32.GetLastError() != ERROR_ALREADY_EXISTS


def family(root, candidates):
    installed = set(tkfont.families(root))
    return next((f for f in candidates if f in installed), candidates[-1])


def round_window(root, w, h, radius):
    """Clip a borderless window to rounded corners (window regions can't be anti-aliased)."""
    hwnd = int(root.wm_frame(), 16)
    region = ctypes.windll.gdi32.CreateRoundRectRgn(0, 0, w + 1, h + 1, 2 * radius, 2 * radius)
    ctypes.windll.user32.SetWindowRgn(hwnd, region, True)


class App:
    def __init__(self, home, os_):
        self.home, self.os = home, os_
        self.root = tk.Tk()
        self.root.title("Cutoff")
        self.root.configure(bg=theme.CREAM)
        self.root.protocol("WM_DELETE_WINDOW", lambda: None)  # no closing without a decision
        self.session = None
        self.status = None
        self.canvas = None   # full-screen stage (prompt/settings)
        self.widgets = []    # Entry widgets embedded in the stage
        self.images = {}     # rendered shapes, cached and kept alive
        self.buttons = 0
        self.tray = None     # tray icon while a session runs
        self.last_touch = None   # last "still here" heartbeat written
        self.spin_paused = False  # turbines hidden behind the usage screen
        self.uk = (1.0, 0.0, 0.0)  # usage page: scale vs 1366x768, x/y offset
        self.ucanvas = None      # canvas the usage page is drawn on (stage or window)
        self.uwin = None         # usage window opened from the tray during a session
        self.usession = None     # its "time left" text item
        self.last_left = None    # latest seconds-left, for a freshly drawn usage window

    # ---- lifecycle ---------------------------------------------------------

    def start(self):
        try:
            state = store.load(self.home)
        except store.StateError:
            state = store.reset_corrupt(self.home)
            store.save(self.home, state)
        now = store.now()
        session = state["session"]
        if store.started_before(session, enforcer.logon_time()):
            # Turned off / restarted / signed out mid-session: start fresh, no end action.
            store.interrupt(state, now)
            store.save(self.home, state)
            enforcer.log(self.home, f"interrupted {session['id']} (began before this logon)")
            session = None
        if store.is_due(session, now):
            enforcer.enforce_if_due(self.home, self.os, now)
            return
        if session and session["status"] in ("running", "blocked", "evening"):
            self.session = session
            self.show_countdown() if session["status"] == "running" else self.show_blocked()
        elif store.is_blocked(now):
            self.start_blocked(state, now)
        else:
            session = store.begin_choosing(state, now)
            enforcer.schedule_end(self.home, session, self.os.dry_run)
            store.save(self.home, state)
            self.session = session
            self.show_prompt()
        self.tick()
        try:
            self.root.mainloop()
        finally:
            if self.tray:
                self.tray.remove()

    def tick(self):
        now = store.now()
        if store.is_due(self.session, now):  # after the notice for running sessions
            if self.tray:
                self.tray.remove()
            enforcer.enforce_if_due(self.home, self.os, session_id=self.session["id"])
            self.root.destroy()
            return
        if self.session["status"] == "choosing" and store.is_blocked(now):
            # 19:00 arrived while the question (or settings/usage) was open: no more choosing today.
            try:
                state = store.load(self.home)
            except store.StateError:
                state = store.default_state()
            self.start_blocked(state, now)
        left = store.remaining(self.session, now)  # negative during the notice
        if self.session["status"] == "running" and (
                self.last_touch is None or (now - self.last_touch).total_seconds() >= store.HEARTBEAT_SECONDS):
            store.touch(self.home, self.session["id"], now)  # "still here": gives early shutdowns a real end
            self.last_touch = now
        if self.status:
            self.status(left)
        # Wake just after the displayed second changes (once a second, not 4x): halves idle CPU.
        self.root.after(max(MIN_TICK_MS, int((left - math.floor(left)) * 1000) + 20), self.tick)

    # ---- stage: the full-screen scene shared by prompt and settings --------

    def build_stage(self):
        if self.canvas:
            return
        r = self.root
        r.overrideredirect(False)
        r.attributes("-fullscreen", True)
        r.attributes("-topmost", True)
        W, H = r.winfo_screenwidth(), r.winfo_screenheight()
        self.W, self.H, self.u = W, H, W / 100
        vp = scene.Viewport(W, H)
        c = self.canvas = tk.Canvas(r, width=W, height=H, bg=theme.CREAM, highlightthickness=0, bd=0)
        c.pack(fill="both", expand=True)

        px = lambda pct: -max(1, round(pct * self.u))  # negative size = pixels
        serif, sans, semi = family(r, theme.SERIF), family(r, theme.SANS), family(r, theme.SANS_SEMIBOLD)
        self.f_q = tkfont.Font(r, family=serif, size=px(theme.Q_SIZE))
        self.f_title = tkfont.Font(r, family=serif, size=px(theme.TITLE_SIZE))
        self.f_sub = tkfont.Font(r, family=sans, size=px(theme.SUB_SIZE))
        self.f_small = tkfont.Font(r, family=sans, size=px(theme.SMALL_SIZE))
        self.f_button = tkfont.Font(r, family=semi, size=px(theme.BUTTON_SIZE))
        self.f_label = tkfont.Font(r, family=semi, size=px(theme.SMALL_SIZE))
        self.f_mark = tkfont.Font(r, family=semi, size=px(theme.MARK_SIZE))

        self.images["bg"] = scene.background(r, vp)
        c.create_image(0, 0, anchor="nw", image=self.images["bg"])
        for i, t in enumerate(scene.TURBINES):
            frames = self.images[f"turbine{i}"] = scene.turbine_frames(r, vp, i)
            x0, y0, _, _ = scene.turbine_box(t, vp)
            item = c.create_image(x0, y0, anchor="nw", image=frames[0])
            self.spin(item, frames, int(t["period"] * 1000 / 3 / scene.FRAMES))

        # top bar
        m, top = theme.MARGIN * self.u, 3.1 * self.u
        d = max(8, round(1.5 * self.u))
        self.images["mark"] = scene.sun_mark(r, d)
        c.create_image(m, top, anchor="w", image=self.images["mark"], tags="chrome")
        x = m + d + 0.7 * self.u
        word = c.create_text(x, top, anchor="w", text=" ".join("CUTOFF"), font=self.f_mark, fill=theme.INK, tags="chrome")
        if self.os.dry_run:
            c.create_text(c.bbox(word)[2] + 1.2 * self.u, top, anchor="w", text="DRY RUN · nothing will lock",
                          font=self.f_mark, fill=theme.TERRACOTTA, tags="chrome")
        r.focus_force()

    def spin(self, item, frames, interval_ms, i=0):
        if self.canvas is None:
            return
        if not self.spin_paused:
            self.canvas.itemconfig(item, image=frames[i])
        self.root.after(interval_ms, self.spin, item, frames, interval_ms, (i + 1) % len(frames))

    def clear(self):
        for w in self.widgets:
            w.destroy()
        self.widgets = []
        self.canvas.delete("content")
        self.canvas.config(cursor="", scrollregion=(0, 0, self.W, self.H))  # undo the usage page's scrolling
        self.canvas.yview_moveto(0)
        self.canvas.unbind("<MouseWheel>")
        self.spin_paused = False  # show_usage pauses it again

    def shape(self, kind, w, h):
        key = (kind, int(w), int(h))
        if key not in self.images:
            w, h, r = int(w), int(h), self.root
            line = max(1.0, self.u * 0.1)
            self.images[key] = {
                "primary": lambda: scene.pill(r, w, h, fill=theme.MOSS),
                "primary-hover": lambda: scene.pill(r, w, h, fill=theme.MOSS_HOVER),
                "outline": lambda: scene.pill(r, w, h, outline=theme.MOSS, width=line),
                "outline-hover": lambda: scene.pill(r, w, h, fill=theme.OUTLINE_HOVER, outline=theme.MOSS, width=line),
                "field": lambda: scene.pill(r, w, h, fill=theme.FIELD, outline=theme.FIELD_BORDER, width=1.0),
                "disabled": lambda: scene.pill(r, w, h, fill=theme.TRACK),
            }[kind]()
        return self.images[key]

    def button_size(self, text, font=None):
        f = font or self.f_button
        return int(f.measure(text) + 4.6 * self.u), int(f.metrics("linespace") + 1.7 * self.u)

    def button(self, cx, cy, text, command, kind="primary", font=None, size=None):
        """A pill button drawn on the stage; returns (image item, text item)."""
        c, f = self.canvas, font or self.f_button
        w, h = size or self.button_size(text, f)
        self.buttons += 1
        tag = f"button{self.buttons}"
        fg = theme.CREAM if kind == "primary" else theme.MOSS
        img = c.create_image(cx, cy, image=self.shape(kind, w, h), tags=("content", tag))
        txt = c.create_text(cx, cy, text=text, font=f, fill=fg, tags=("content", tag))

        def hover(on):
            c.itemconfig(img, image=self.shape(f"{kind}-hover" if on else kind, w, h))
            c.config(cursor="hand2" if on else "")
        c.tag_bind(tag, "<Enter>", lambda e: hover(True))
        c.tag_bind(tag, "<Leave>", lambda e: hover(False))
        c.tag_bind(tag, "<ButtonRelease-1>", lambda e: command())
        return img, txt

    def field(self, x, cy, w, value=""):
        """A pill text field whose left edge is at x; returns the Entry."""
        h = int(self.f_sub.metrics("linespace") + 1.0 * self.u)
        self.canvas.create_image(x, cy, anchor="w", image=self.shape("field", w, h), tags="content")
        e = tk.Entry(self.canvas, font=self.f_label, bd=0, relief="flat", bg=theme.FIELD, fg=theme.INK,
                     insertbackground=theme.INK, justify="center", highlightthickness=0)
        e.insert(0, str(value))
        self.canvas.create_window(x + w / 2, cy, window=e, width=int(w - h), height=int(h * 0.7), tags="content")
        self.widgets.append(e)
        return e

    def link(self, x, y, text, command, anchor="e"):
        c = self.canvas
        item = c.create_text(x, y, anchor=anchor, text=text, font=self.f_label, fill=theme.MUTED, tags="content")
        c.tag_bind(item, "<Enter>", lambda e: (c.itemconfig(item, fill=theme.INK), c.config(cursor="hand2")))
        c.tag_bind(item, "<Leave>", lambda e: (c.itemconfig(item, fill=theme.MUTED), c.config(cursor="")))
        c.tag_bind(item, "<ButtonRelease-1>", lambda e: command())

    def grace_line(self):
        item = self.canvas.create_text(self.W / 2, self.H - 2.6 * self.u, anchor="s", font=self.f_small,
                                       fill=theme.ON_HILL, tags="content")
        verb = lambda: action_phrase(self.session["end_action"])
        self.status = lambda left: self.canvas.itemconfig(
            item, text=f"●   {verb()} in {fmt(left)} if you don't choose")

    def row(self, y, parts):
        """Lay out (kind, payload) parts centered on one line. Kinds: text, field, button."""
        gap = 0.7 * self.u
        widths = []
        for kind, p in parts:
            widths.append(self.f_sub.measure(p) if kind == "text" else p["w"] if kind == "field"
                          else self.button_size(p["text"], self.f_label)[0])
        x = self.W / 2 - (sum(widths) + gap * (len(parts) - 1)) / 2
        out = []
        for (kind, p), w in zip(parts, widths):
            if kind == "text":
                self.canvas.create_text(x, y, anchor="w", text=p, font=self.f_sub, fill=theme.MUTED, tags="content")
            elif kind == "field":
                out.append(self.field(x, y, w, p.get("value", "")))
            else:
                self.button(x + w / 2, y, p["text"], p["command"], kind=p.get("kind", "outline"), font=self.f_label)
            x += w + gap
        return out

    def error(self, y, text):
        if text:
            self.canvas.create_text(self.W / 2, y, anchor="n", text=text, font=self.f_sub,
                                    fill=theme.TERRACOTTA, tags="content")

    # ---- limit prompt ------------------------------------------------------

    def show_prompt(self, error=""):
        self.build_stage()
        self.clear()
        c, u, W = self.canvas, self.u, self.W
        settings = store.load(self.home)["settings"]
        self.link(W - theme.MARGIN * u, 3.1 * u, "Settings", self.show_settings)
        self.link(W - theme.MARGIN * u - self.f_label.measure("Settings") - 2.4 * u, 3.1 * u, "Your usage", self.show_usage)

        y = theme.TOP * u
        q = c.create_text(W / 2, y, anchor="n", text=QUESTION, font=self.f_q, fill=theme.INK, tags="content")
        y = c.bbox(q)[3] + 0.6 * u
        s = c.create_text(W / 2, y, anchor="n", text=SUBTITLE, font=self.f_sub, fill=theme.MUTED, tags="content")
        y = c.bbox(s)[3] + 2.4 * u

        cap = store.max_minutes_now({"settings": settings}, store.now())  # capped so a session ends by 19:00
        labels = [f"{m} min" for m in settings["presets_min"]]
        sizes = [self.button_size(t) for t in labels]
        h = sizes[0][1]
        x = W / 2 - (sum(w for w, _ in sizes) + u * (len(sizes) - 1)) / 2
        for minutes, label, (w, _) in zip(settings["presets_min"], labels, sizes):
            if minutes <= cap:
                self.button(x + w / 2, y + h / 2, label, lambda m=minutes: self.begin(m))
            else:  # would run past 19:00: dimmed, not clickable
                c.create_image(x + w / 2, y + h / 2, image=self.shape("disabled", w, h), tags="content")
                c.create_text(x + w / 2, y + h / 2, text=label, font=self.f_button, fill=theme.FAINT, tags="content")
            x += w + u
        y += h + 3.6 * u  # row() takes the row's center line

        limit = (f"min · max {cap} · until {store.hm(store.OPEN_UNTIL)}" if cap < settings["max_minutes"]
                 else f"min · max {cap}")
        entry, = self.row(y, [
            ("text", "Other"),
            ("field", {"w": 5.5 * u}),
            ("text", limit),
            ("button", {"text": "Start", "command": lambda: self.begin_custom(entry.get())}),
        ])
        entry.bind("<Return>", lambda e: self.begin_custom(entry.get()))
        self.error(y + 2.2 * u, error)
        self.grace_line()

    # ---- blocked hours (store.OPEN_UNTIL to OPEN_FROM, hard-coded): no choice, a calm screen, then the end action ----

    def start_blocked(self, state, now):
        """Replace any choosing session by a blocked one (scheduled in Windows like every deadline) and show it."""
        session = store.begin_blocked(state, now)
        enforcer.schedule_end(self.home, session, self.os.dry_run)  # enforcement first, then commit state
        store.save(self.home, state)
        self.session = session
        self.show_blocked()

    def show_blocked(self):
        self.build_stage()
        self.clear()
        c, u, W, H = self.canvas, self.u, self.W, self.H
        morning = store.now() < store.open_from(store.now())
        opens, closes = store.hm(store.OPEN_FROM), store.hm(store.OPEN_UNTIL)
        title, line = ((f"It's before {opens}.", f"The laptop opens at {opens}. See you then.") if morning else
                       (f"It's after {closes}.", f"No more laptop today. See you tomorrow at {opens}."))
        y = theme.TOP * u + 2 * u
        q = c.create_text(W / 2, y, anchor="n", text=title, font=self.f_q, fill=theme.INK, tags="content")
        y = c.bbox(q)[3] + 0.8 * u
        s = c.create_text(W / 2, y, anchor="n", text=line, font=self.f_sub, fill=theme.MUTED, tags="content")
        y = c.bbox(s)[3] + 3.2 * u
        count = c.create_text(W / 2, y, anchor="n", text="", font=self.f_title, fill=theme.TERRACOTTA, tags="content")
        verb = action_phrase(self.session["end_action"], soon=True)
        self.status = lambda left: c.itemconfig(count, text=f"{verb} in {fmt(left)}")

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
        self.build_stage()
        self.clear()
        c, u, W = self.canvas, self.u, self.W
        settings = store.load(self.home)["settings"]
        self.pending_action = settings["end_action"]

        # Compact on purpose: the rows must stay above the near turbine's blades (they sweep under the labels).
        y = 6.5 * u
        t = c.create_text(W / 2, y, anchor="n", text="Settings", font=self.f_title, fill=theme.INK, tags="content")
        y = c.bbox(t)[3] + 2.6 * u
        lx, cx, step = W / 2 - u, W / 2 + u, 3.8 * u

        def label(text, yy):
            c.create_text(lx, yy, anchor="e", text=text, font=self.f_sub, fill=theme.MUTED, tags="content")

        # end action: two-way switch
        label("When time is up", y)
        options = (("lock", "Lock"), ("shutdown", "Shut down"))
        sizes = [self.button_size(text, self.f_label) for _, text in options]
        size = (max(w for w, _ in sizes), sizes[0][1])
        segs, x = {}, cx
        for value, text in options:
            segs[value] = self.button(x + size[0] / 2, y, text, lambda v=value: choose(v),
                                      kind="primary" if value == self.pending_action else "outline",
                                      font=self.f_label, size=size)
            x += size[0] + 0.6 * u

        def choose(value):
            self.pending_action = value
            for v, (img, txt) in segs.items():
                kind = "primary" if v == value else "outline"
                c.itemconfig(img, image=self.shape(kind, *size))
                c.itemconfig(txt, fill=theme.CREAM if kind == "primary" else theme.MOSS)

        fields = {}
        rows = (("presets_min", "Preset buttons (minutes)", ", ".join(map(str, settings["presets_min"]))),
                ("max_minutes", "Longest session (minutes)", settings["max_minutes"]),
                ("notice_seconds", "Time to save (seconds)", settings["notice_seconds"]))
        for key, text, value in rows:
            y += step
            label(text, y)
            fields[key] = self.field(cx, y, 13 * u, value)

        y += step * 0.8
        c.create_text(W / 2, y, anchor="n", text="Shut down closes apps without saving.", font=self.f_small,
                      fill=theme.MUTED, tags="content")
        self.error(y + 2 * u, error)
        y += 6.2 * u
        bw, bh = self.button_size("Save", self.f_label)
        self.button(W / 2 - bw / 2 - 0.5 * u, y, "Back", self.show_prompt, kind="outline", font=self.f_label, size=(bw, bh))
        self.button(W / 2 + bw / 2 + 0.5 * u, y, "Save", lambda: self.save_settings(fields), font=self.f_label, size=(bw, bh))
        self.grace_line()

    # ---- "Your usage" (plate A of design/usage.html; only reachable from the prompt) ----
    # Laid out in the plate's 1366x768 coordinates, scaled by k and centered (self.uk = k, ox, oy).
    # u* helpers take plate coordinates; text y is the baseline, like the SVG mock.

    def ufont(self, size, kind="sans"):
        k = self.uk[0]
        key = ("ufont", kind, max(8, round(size * k)))
        if key not in self.images:
            fam = {"sans": theme.SANS, "semi": theme.SANS_SEMIBOLD, "serif": theme.SERIF}[kind]
            self.images[key] = tkfont.Font(self.root, family=family(self.root, fam), size=-key[2])
        return self.images[key]

    def utext(self, x, y, s, size, kind="sans", fill=theme.INK, anchor="w", tags=("content",)):
        k, ox, oy = self.uk
        return self.ucanvas.create_text(ox + x * k, oy + (y - size * 0.34) * k, text=s, font=self.ufont(size, kind),
                                        fill=fill, anchor=anchor, tags=tags)

    def uimg(self, key, make, x, y, anchor="nw", tags=("content",)):
        k, ox, oy = self.uk
        if key not in self.images:
            self.images[key] = make()
        return self.ucanvas.create_image(ox + x * k, oy + y * k, image=self.images[key], anchor=anchor, tags=tags)

    def ucard(self, x, y, w, h, r=16, fill=theme.CARD, outline=theme.LINE, width=1.0, tags=("content",)):
        k = self.uk[0]
        W, H, R = max(1, round(w * k)), max(1, round(h * k)), r * k
        return self.uimg(("ucard", W, H, round(R, 1), fill, outline, width), lambda: scene.card(
            self.root, W, H, R, fill=fill, outline=outline, width=max(1.0, width * k) if outline else 1.0), x, y, tags=tags)

    def udot(self, x, y, d, color, tags=("content",)):
        D = max(3, round(d * self.uk[0]))
        return self.uimg(("udot", D, color), lambda: scene.dot(self.root, D, color), x, y, anchor="center", tags=tags)

    def uclick(self, item, command, on_enter=None, on_leave=None):
        c = self.ucanvas
        c.tag_bind(item, "<ButtonRelease-1>", lambda e: command())
        c.tag_bind(item, "<Enter>", lambda e: (c.config(cursor="hand2"), on_enter and on_enter()))
        c.tag_bind(item, "<Leave>", lambda e: (c.config(cursor=""), on_leave and on_leave()))

    def show_usage(self):
        """From the prompt: the usage page on the full-screen stage. The grace countdown keeps running."""
        self.build_stage()
        self.clear()
        self.spin_paused = True  # the scene is covered; don't animate what nobody sees
        c = self.canvas
        self.draw_usage(c, self.W, self.H)
        back = self.utext(1320, 47, "←  Back", 14, fill=theme.MUTED, anchor="e")
        self.uclick(back, self.show_prompt, lambda: c.itemconfig(back, fill=theme.INK),
                    lambda: c.itemconfig(back, fill=theme.MUTED))
        grace = self.utext(1236, 47, "", 13, fill=theme.FAINT, anchor="e")
        verb = action_phrase(self.session["end_action"])
        self.status = lambda left: c.itemconfig(grace, text=f"{verb} in {fmt(left)} if you don't choose  ·")

    def open_usage_window(self):
        """During a session (tray icon click): the usage page in a normal, maximized, closable window.
        A second click brings the open window to the front. Nothing here can pause or end the session."""
        if self.uwin is not None:
            self.uwin.deiconify()
            self.bring_to_front(self.uwin)
            return
        w = self.uwin = tk.Toplevel(self.root)
        w.title("Cutoff · Your usage")
        w.configure(bg=theme.CREAM)
        w.protocol("WM_DELETE_WINDOW", self.close_usage_window)
        w.state("zoomed")
        c = tk.Canvas(w, bg=theme.CREAM, highlightthickness=0, bd=0)
        c.pack(fill="both", expand=True)
        w.update_idletasks()
        size = [None]

        def redraw(_event=None):
            W, H = max(400, c.winfo_width()), max(300, c.winfo_height())
            if size[0] == (W, H) or self.uwin is None:
                return
            size[0] = (W, H)
            c.delete("all")
            self.draw_usage(c, W, H)
            self.usession = self.utext(1320, 47, "", 14, "semi", fill=theme.MUTED, anchor="e")
            if self.last_left is not None:
                self.update_usage_window(self.last_left)
        c.bind("<Configure>", lambda e: w.after(80, redraw))  # debounced: maximize/resize fires several events
        w.after(50, redraw)
        self.bring_to_front(w)

    @staticmethod
    def bring_to_front(w):
        """Windows' focus-stealing prevention can leave a new window behind the app in use (seen 2026-11-21
        in the dry run). Topmost for a moment puts it in front; then it becomes a normal window again."""
        w.attributes("-topmost", True)
        w.lift()
        w.focus_force()
        w.after(400, lambda: w.winfo_exists() and w.attributes("-topmost", False))

    def flag_click(self):
        """Tray click handler: runs inside Windows' message dispatch, so plain Python only, no Tk."""
        self.click_pending = True

    def poll_clicks(self):
        if self.click_pending:
            self.click_pending = False
            if self.last_left is None or self.last_left > 0:  # not once the notice is up
                self.open_usage_window()
        self.root.after(CLICK_POLL_MS, self.poll_clicks)

    def update_usage_window(self, left):
        """Top-right of the usage window: the running session's time left."""
        if self.uwin is None or self.usession is None:
            return
        verb = "shuts down" if self.session["end_action"] == "shutdown" else "locks"
        at = store.ends_at(self.session).astimezone().strftime("%H:%M")
        self.ucanvas.itemconfig(self.usession, text=f"{fmt(left)} left  ·  {verb} at {at}")

    def close_usage_window(self):
        if self.uwin is not None:
            self.uwin.destroy()
        self.uwin = self.usession = None

    def draw_usage(self, c, W, H):
        """Draw the whole usage page (except the top-right corner) on canvas c of size W x H."""
        self.ucanvas = c
        k = min(W / 1366, H / 768)
        self.uk = (k, (W - 1366 * k) / 2, (H - 768 * k) / 2)
        try:
            history = store.load(self.home)["history"]
        except store.StateError:
            history = []
        s = self.usage_summary = usage.summarize(history, store.now().date())

        # The page is taller than the screen (the routine section sits below): scroll with the mouse wheel.
        bottom = max(H, self.uk[2] + USAGE_PAGE_H * k)
        c.configure(scrollregion=(0, 0, W, bottom), yscrollincrement=max(1, round(40 * k)))
        c.yview_moveto(0)
        c.bind("<MouseWheel>", lambda e: c.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        c.create_rectangle(0, 0, W, bottom, fill=theme.CREAM, outline="", tags="content")
        band = self.images.get(("band", W, k)) or self.images.setdefault(("band", W, k), scene.hills_band(self.root, W, k))
        c.create_image(0, bottom, anchor="sw", image=band, tags="content")
        # top-left mark, drawn here so the page looks the same on the stage and in the window
        D = max(8, round(20 * k))
        self.uimg(("umark", D), lambda: scene.sun_mark(self.root, D), 52, 42, anchor="center")
        word = self.utext(70, 47, " ".join("CUTOFF"), 12.5, "semi")
        if self.os.dry_run:
            self.utext(70 + (c.bbox(word)[2] - c.bbox(word)[0]) / k + 18, 47, "DRY RUN · nothing will lock", 12.5,
                       "semi", fill=theme.TERRACOTTA)

        self.utext(46, 108, "Your breaks", 40, "serif")
        since = f"since {s.first.day} {MONTHS[s.first.month - 1]}" if s.first else "nothing recorded yet"
        self.utext(46, 136, f"Last {usage.WEEKS} weeks · {since} · click a day to look closer", 15, fill=theme.MUTED)
        self.usage_tiles(s)
        self.usage_heatmap(s)
        self.usage_hours(s)
        self.usage_day(s.today)
        self.usage_routine(s)

    def usage_routine(self, s):
        """Below the fold: the daily routine as a 24-hour strip (open OPEN_FROM-OPEN_UNTIL, blocked otherwise),
        today's breaks on it, a "now" marker, and whether the laptop is open right now."""
        now = store.now()
        x0, w, y = 70, 1226, 772
        X = lambda minutes: x0 + minutes / 1440 * w
        o_from, o_until = store.OPEN_FROM[0] * 60 + store.OPEN_FROM[1], store.OPEN_UNTIL[0] * 60 + store.OPEN_UNTIL[1]
        self.ucard(46, 706, 1274, 190)
        self.utext(70, 740, "Your routine", 20, "serif")
        if store.is_blocked(now):
            status, tone = f"Blocked now · opens at {store.hm(store.OPEN_FROM)}", theme.TERRACOTTA
        else:
            left = (store.open_until(now) - now).total_seconds() / 60
            status, tone = f"Open now · until {store.hm(store.OPEN_UNTIL)} ({usage.fmt_minutes(left)} left)", theme.MOSS
        self.utext(1296, 740, status, 14, "semi", fill=tone, anchor="e")
        # strip: blocked everywhere, then the open window on top
        self.ucard(x0, y, w, 34, r=10, fill=theme.BLOCKED, outline=None)
        self.ucard(X(o_from), y, X(o_until) - X(o_from), 34, r=0, fill=theme.HALO, outline=None)
        self.utext(X(o_from / 2), y + 22, "Blocked", 13, fill=theme.MUTED, anchor="center")
        self.utext((X(o_from) + X(o_until)) / 2, y + 22, f"Open {store.hm(store.OPEN_FROM)} – {store.hm(store.OPEN_UNTIL)}",
                   13, "semi", anchor="center")
        self.utext((X(o_until) + X(1440)) / 2, y + 22, "Blocked", 13, fill=theme.MUTED, anchor="center")
        # today's breaks as small bars along the strip's bottom edge
        for p in (s.day(s.today).pieces if s.day(s.today) else []):
            self.ucard(X(p.start_min), y + 27, max(3, p.minutes / 1440 * w), 5, r=2, outline=None,
                       fill=theme.SUN if p.brk.early else theme.MOSS)
        for h in range(0, 25, 3):
            self.utext(X(h * 60), y + 58, f"{h % 24:02d}:00", 12, fill=theme.FAINT, anchor="center")
        nx = X(now.hour * 60 + now.minute)
        self.ucard(nx - 1, y - 8, 2, 50, r=1, fill=theme.INK, outline=None)
        self.utext(nx, y - 14, "now", 11.5, "semi", anchor="center")
        self.utext(70, 870, "Same every day. The routine is set with Claude, not in Settings; "
                   "today's breaks are the small bars on the strip.", 12.5, fill=theme.MUTED)

    def usage_tiles(self, s):
        fm = usage.fmt_minutes
        if s.week_delta is None:
            delta, tone = "no full last week yet", theme.MUTED
        else:
            delta = f"{'↓' if s.week_delta <= 0 else '↑'} {abs(s.week_delta)}% vs last week so far"
            tone = theme.MOSS if s.week_delta <= 0 else theme.TERRACOTTA
        tiles = (("THIS WEEK", fm(s.this_week), delta, tone),
                 ("DAILY AVERAGE", fm(s.avg) if s.avg is not None else "—", f"last {usage.RECENT_DAYS} days", theme.MUTED),
                 ("USED OF PLANNED", f"{s.used_of_planned}%" if s.used_of_planned is not None else "—",
                  f"stopped early {s.early} {'time' if s.early == 1 else 'times'}", theme.MUTED),
                 ("LATE NIGHTS", str(s.late), f"after 23:00 · last {usage.RECENT_DAYS} days", theme.MUTED))
        for i, (label, value, sub, tone) in enumerate(tiles):
            x = 46 + i * 211.5
            self.ucard(x, 158, 199.5, 98)
            self.utext(x + 18, 184, " ".join(label), 11, "semi", fill=theme.FAINT)
            self.utext(x + 18, 220, value, 28, "serif")
            self.utext(x + 18, 242, sub, 12, fill=tone)

    def usage_heatmap(self, s):
        c = self.ucanvas
        self.ucard(46, 270, 834, 250)
        self.utext(70, 302, "Every day", 20, "serif")
        hover = self.utext(176, 302, "", 12.5, fill=theme.MUTED)
        # legend
        self.utext(720, 302, "Less", 12, fill=theme.FAINT, anchor="e")
        for i, color in enumerate(theme.HEAT):
            self.ucard(728 + i * 17, 291, 13, 13, r=4, fill=color, outline=None)
        self.utext(832, 302, "More", 12, fill=theme.FAINT)

        step, gx, gy, offset = 26, 104, 336, s.days[0].date.weekday()
        for row, name in ((0, "Mon"), (2, "Wed"), (4, "Fri")):
            self.utext(92, gy + row * step + 15, name, 11.5, fill=theme.FAINT, anchor="e")
        labelled = set()
        self.day_cells = {}
        for i, d in enumerate(s.days):
            col = (i + offset) // 7
            x, y = gx + col * step, gy + d.date.weekday() * step
            if d.date.day <= 7 and d.date.month not in labelled and (d.date.weekday() == 0 or i == 0):
                labelled.add(d.date.month)
                self.utext(x, gy - 10, MONTHS[d.date.month - 1][:3], 12, fill=theme.MUTED)
            if d.has_data:
                item = self.ucard(x, y, 21, 21, r=6, fill=theme.HEAT[usage.level(d.total)], outline=None)
            else:  # before Cutoff existed: an outline, so it doesn't read as "zero use"
                item = self.ucard(x, y, 21, 21, r=6, fill=None, outline=theme.LINE)
            self.day_cells[d.date] = (x, y)
            tip = day_tip(d)
            self.uclick(item, lambda dd=d.date: self.usage_day(dd),
                        lambda t=tip: c.itemconfig(hover, text=t), lambda: c.itemconfig(hover, text=""))
        x, y = self.day_cells[s.today]
        self.sel_ring = self.ucard(x - 3, y - 3, 27, 27, r=8, fill=None, outline=theme.INK, width=2)

        cols = (len(s.days) + offset + 6) // 7
        right = gx + cols * step + 28
        best = s.busiest_day
        self.utext(right, 356, "Busiest day", 12, fill=theme.FAINT)
        self.utext(right, 380, usage.fmt_minutes(best.total) if best else "—", 22, "serif")
        if best:
            self.utext(right, 400, f"{WEEKDAYS[best.date.weekday()][:3]} {best.date.day} {MONTHS[best.date.month - 1]}", 12.5, fill=theme.MUTED)
        self.utext(right, 440, "Days with no breaks", 12, fill=theme.FAINT)
        self.utext(right, 464, str(s.days_off), 22, "serif")
        self.utext(right, 484, "since Cutoff started" if s.first else "", 12.5, fill=theme.MUTED)

    def usage_hours(self, s):
        self.ucard(46, 534, 834, 156)
        self.utext(70, 564, "When you take breaks", 20, "serif")
        busiest = f" · busiest {s.busiest_hour:02d}:00" if s.busiest_hour is not None else ""
        self.utext(856, 564, f"average minutes per hour, last {usage.RECENT_DAYS} days{busiest}", 12.5, fill=theme.MUTED, anchor="e")
        bx = 76
        self.ucard(bx - 4, 582, 6 * 32.5, 76, r=8, fill=theme.NIGHT, outline=None)
        self.utext(bx + 4, 596, "night", 11, fill=theme.FAINT)
        top = max(s.hours) or 1
        for h, v in enumerate(s.hours):
            bh = max(3, v / top * 60)
            self.ucard(bx + h * 32.5, 652 - bh, 22, bh, r=6, outline=None,
                       fill=theme.SUN if h == s.busiest_hour else theme.HILL_MID)
            if h % 3 == 0:
                self.utext(bx + h * 32.5 + 11, 676, f"{h:02d}", 11.5, fill=theme.FAINT, anchor="center")

    def usage_day(self, when):
        """(Re)draw the right-hand panel for one day and move the selection ring there."""
        s, c, k, ox, oy = self.usage_summary, self.ucanvas, *self.uk
        c.delete("day")
        x, y = self.day_cells[when]
        c.coords(self.sel_ring, ox + (x - 3) * k, oy + (y - 3) * k)
        d, T = s.day(when), ("content", "day")
        self.ucard(904, 158, 416, 532, tags=T)
        self.utext(928, 194, " ".join(WEEKDAYS[when.weekday()].upper()), 11.5, "semi", fill=theme.FAINT, tags=T)
        self.utext(928, 230, f"{when.day} {MONTHS[when.month - 1]}", 30, "serif", tags=T)
        if not d.has_data:
            self.utext(928, 262, "No data yet", 16, "semi", tags=T)
            self.utext(1112, 430, "Cutoff wasn't recording yet.", 16, "serif", fill=theme.MUTED, anchor="center", tags=T)
            return
        n = len(d.breaks)
        self.utext(928, 262, f"{usage.fmt_minutes(d.total)} · {n} {'break' if n == 1 else 'breaks'}" if n else "No breaks", 16, "semi", tags=T)
        text, tone = s.compare(d)
        self.utext(1296, 262, text, 13, fill={"above": theme.TERRACOTTA, "below": theme.MOSS}.get(tone, theme.MUTED), anchor="e", tags=T)
        self.usage_timeline(d, 928, 292, 368, T)
        for i, b in enumerate(d.breaks[:5]):
            yy = 378 + i * 34
            self.udot(934, yy - 5, 10, theme.SUN if b.early else theme.MOSS, tags=T)
            end = b.start + timedelta(minutes=b.used)
            self.utext(950, yy, f"{b.start:%H:%M} – {end:%H:%M}", 14.5, "semi", tags=T)
            line = (f"{'≈ ' if b.approx else ''}{usage.fmt_minutes(b.used)} of {b.limit} · you stopped early" if b.early
                    else f"{b.limit} min · Cutoff ended it")
            self.utext(1296, yy, line, 13.5, fill=theme.MUTED, anchor="e", tags=T)
            if i < min(5, n) - 1:
                self.ucard(928, yy + 13, 368, 1, r=0, fill=theme.LINE, outline=None, tags=T)
        if n > 5:
            self.utext(928, 378 + 5 * 34, f"+ {n - 5} more", 13, fill=theme.FAINT, tags=T)
        if not n:
            self.utext(1112, 430, "Nothing to show. Enjoy the sun.", 16, "serif", fill=theme.MUTED, anchor="center", tags=T)
        self.ucard(928, 572, 368, 1, r=0, fill=theme.LINE, outline=None, tags=T)
        for i, (label, value) in enumerate((("Planned", d.planned), ("Used", d.total), ("Longest break", d.longest))):
            self.utext(928 + i * 128, 598, label, 12, fill=theme.FAINT, tags=T)
            self.utext(928 + i * 128, 626, usage.fmt_minutes(value) if n else "—", 22, "serif", tags=T)
        self.udot(934, 664, 10, theme.MOSS, tags=T)
        self.utext(946, 669, "Cutoff ended it", 12, fill=theme.MUTED, tags=T)
        self.udot(1062, 664, 10, theme.SUN, tags=T)
        self.utext(1074, 669, "you stopped early", 12, fill=theme.MUTED, tags=T)
        self.ucard(1196, 657, 22, 14, r=5, fill=None, outline=theme.PLANNED, tags=T)
        self.utext(1224, 669, "planned", 12, fill=theme.MUTED, tags=T)

    def usage_timeline(self, d, x, y, w, T):
        """The day's breaks on a track zoomed to its active hours (at least 6 h)."""
        lo, hi = timeline_range(d)
        span, X = (hi - lo) * 60, lambda m: x + (m - lo * 60) / ((hi - lo) * 60) * w
        every = 1 if hi - lo <= 8 else 2 if hi - lo <= 14 else 3
        self.ucard(x, y, w, 22, r=11, fill=theme.TRACK, outline=None, tags=T)
        k, ox, oy = self.uk
        for h in range(lo, hi + 1, every):
            self.ucanvas.create_line(ox + X(h * 60) * k, oy + (y - 4) * k, ox + X(h * 60) * k, oy + (y + 26) * k,
                                    fill=theme.LINE, tags=T)
            self.utext(X(h * 60), y + 44, f"{h % 24:02d}:00", 12, fill=theme.FAINT, anchor="center", tags=T)
        for p in d.pieces:
            if p.brk.start.date() == d.date:  # planned outline only where the break began
                pw = max(4, p.brk.limit / span * w)
                self.ucard(X(p.start_min), y + 1, min(pw, x + w - X(p.start_min)), 20, r=5, fill=None, outline=theme.PLANNED, tags=T)
            uw = max(4, p.minutes / span * w)
            self.ucard(X(p.start_min), y + 4, uw, 14, r=3, fill=theme.SUN if p.brk.early else theme.MOSS, outline=None, tags=T)

    def save_settings(self, fields):
        try:
            changes = {
                "end_action": self.pending_action,
                "presets_min": [int(p) for p in fields["presets_min"].get().replace(" ", "").split(",") if p],
                "max_minutes": int(fields["max_minutes"].get()),
                "notice_seconds": int(fields["notice_seconds"].get()),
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

    # ---- running session: tray icon, then the "time's up" notice -----------

    def show_countdown(self):
        """Nothing on screen while time is left; the tray icon counts down. When the time is up,
        the notice card pops up and counts the session's notice_seconds down to the end action."""
        r = self.root
        if self.canvas:
            self.clear()
            self.canvas.destroy()
            self.canvas = None
        r.attributes("-fullscreen", False)
        r.withdraw()
        # Left click opens the usage window. The click arrives inside Tk's own message dispatch, where calling
        # any Tk function kills Python (GIL/Tcl-lock fatal error, seen 2026-11-21), so it only sets a flag
        # that a short Tk timer picks up.
        self.click_pending = False
        self.tray = tray.Tray(on_click=self.flag_click)
        self.poll_clicks()
        size = tray.icon_size()
        icons, current, notice = {}, [None], [None]
        notice_total = self.session.get("notice_seconds", 0)

        def status(left):
            up = left <= 0
            shown_left = left + notice_total if up else left  # during the notice: seconds to the end action
            total = notice_total if up else self.session["minutes"] * 60
            bar = round(max(0.0, shown_left) / max(1, total) * (size - 2))  # bar length in whole pixels
            key = (icon_label(shown_left, up), up, bar, tray.taskbar_is_dark())
            if key not in icons:  # a new icon only when the number, the bar's pixel length or the theme changes
                icons[key] = scene.tray_icon(key[0], up, size, bar / (size - 2), key[3])
            tip = (f"Cutoff · {action_phrase(self.session['end_action'], soon=True)} in {fmt(shown_left)}"
                   if up else tooltip(left, self.session))
            self.tray.show(icons[key], tip)
            if current[0] not in (None, key):  # free the previous icon once it's no longer shown
                ctypes.windll.user32.DestroyIcon(icons.pop(current[0]))
            current[0] = key
            self.last_left = left
            if not up:
                self.update_usage_window(left)
            if up:
                if notice[0] is None:
                    self.close_usage_window()  # time's up: the notice card takes over
                    notice[0] = self.show_notice()
                notice[0](shown_left)
        self.status = status

    def show_notice(self):
        """Centered card on top of everything: "Time's up. Save your work now. Shutting down in 0:30".
        Can't be closed. Returns its update function."""
        r = self.root
        r.overrideredirect(True)
        r.attributes("-topmost", True)
        W, H = r.winfo_screenwidth(), r.winfo_screenheight()
        k = W / 1366
        w, h, radius = round(theme.NOTICE_W * k), round(theme.NOTICE_H * k), round(theme.NOTICE_RADIUS * k)
        r.geometry(f"{w}x{h}+{(W - w) // 2}+{(H - h) // 2}")
        serif, sans, semi = family(r, theme.SERIF), family(r, theme.SANS), family(r, theme.SANS_SEMIBOLD)
        f_kicker = tkfont.Font(r, family=semi, size=-round(12 * k))
        f_title = tkfont.Font(r, family=serif, size=-round(38 * k))
        f_text = tkfont.Font(r, family=sans, size=-round(16 * k))
        f_count = tkfont.Font(r, family=serif, size=-round(56 * k))

        c = tk.Canvas(r, width=w, height=h, bg=theme.CREAM, highlightthickness=0, bd=0)
        c.pack(fill="both", expand=True)
        self.images["notice-card"] = scene.card(r, w, h, radius, fill=theme.CREAM, outline=theme.FIELD_BORDER,
                                                width=max(1.0, 1.5 * k))
        c.create_image(0, 0, anchor="nw", image=self.images["notice-card"])
        kicker = " ".join("CUTOFF") + ("   ·   DRY RUN" if self.os.dry_run else "")
        c.create_text(w / 2, 40 * k, text=kicker, font=f_kicker, fill=theme.TERRACOTTA if self.os.dry_run else theme.MUTED)
        capped = store.is_blocked(store.ends_at(self.session))  # the session was cut short by the closing time
        title = f"It's {store.hm(store.OPEN_UNTIL)}." if capped else "Time's up."
        c.create_text(w / 2, 86 * k, text=title, font=f_title, fill=theme.INK)
        verb = action_phrase(self.session["end_action"], soon=True)
        c.create_text(w / 2, 132 * k, text=f"Save your work now. {verb} in", font=f_text, fill=theme.MUTED)
        count = c.create_text(w / 2, 186 * k, text="", font=f_count, fill=theme.TERRACOTTA)
        r.deiconify()
        r.update_idletasks()
        round_window(r, w, h, radius)
        r.focus_force()

        def update(left):
            c.itemconfig(count, text=fmt(left))
            r.lift()
        return update


def run(home, os_):
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass
    if not single_instance(home):
        return 0
    App(home, os_).start()
    return 0
