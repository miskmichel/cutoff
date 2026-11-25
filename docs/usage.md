# Usage screen ("Your usage": `cutoff/usage.py`, usage part of `cutoff/ui.py`)

Plate A ("Garden") of `design/usage.html`, picked 2026-11-21. Two ways in:
- **Before a session:** the "Your usage" link on the prompt draws it on the full-screen stage; "← Back" returns; the prompt's grace countdown keeps running (top right).
- **During a session:** a left click on the tray icon opens it in a normal, maximized, closable window ("Cutoff · Your usage"), not always-on-top; top right shows "12:40 left · shuts down at 15:56". A second click brings it forward. It closes itself when the time is up (the notice card takes over). Nothing in it can pause or end the session. Data: Cutoff's own history only (the human chose this over Windows logs).

## Numbers (`cutoff/usage.py`, pure, tested in `tests/test_usage.py`)

### Constants
- `WEEKS = 20` (heatmap window), `RECENT_DAYS = 30` (average, used-of-planned, late nights, hours), late night = break started 23:00–04:00.

### `Break`, `Piece`, `Day` (dataclasses)
- **What it does:** `Break` = one finished session: start, planned `limit`, `used` minutes, `early` (you stopped it: shutdown/restart/sign-out), `approx` (real end unknown). `Piece` = the part of a break on one calendar day. `Day` = a date, `has_data` (on/after Cutoff's first record), its pieces; derived `total`, `breaks`, `planned`, `longest`.

### `breaks_from(history) -> list[Break]`
- **What it does:** history → breaks. `ended` → used = planned. `interrupted` with `last_seen` → used = last_seen − start, capped to the plan. `interrupted` without it (sessions before 2026-11-21) → used = planned, `approx`.
- **How it works:** a locked-but-not-ended session still counts until Cutoff ends it (Cutoff can't see Win+L); accepted.

### `split(brk) -> [(date, Piece)]`
- **What it does:** cuts a break at each midnight so each day gets its share.

### `summarize(history, today) -> Summary`
- **What it does:** the `WEEKS*7` days ending today plus: `this_week` (Mon–today), `week_delta` (% vs the same weekdays last week; None unless last week is fully recorded and non-zero), `avg`, `used_of_planned`, `early`, `late`, `hours` (average minutes per clock hour), `busiest_hour`, `busiest_day`, `days_off`.
- **How it works:** recent figures divide only by days with data, so the first weeks after install aren't diluted by "no data" days. `Summary.compare(day)` → ("21 min above your average", tone).

### `fmt_minutes(m)`, `level(minutes)`
- **What it does:** "7 min" / "1 h" / "1 h 15"; heat level 0–5 (0, <15, <30, <60, <90, ≥90 minutes) → `theme.HEAT`.

## Screen (`cutoff/ui.py`)
- Drawn in the plate's 1366×768 coordinates scaled by `k = min(W/1366, H/768)` and centered (`App.uk`). Helpers: `ufont`, `utext` (y = baseline, like the SVG), `uimg` (cached image), `ucard` (GDI+ rounded rect), `udot`, `uclick`.
- `draw_usage(c, W, H)`: draws the page on any canvas (`self.ucanvas`): cream cover, `scene.hills_band`, its own top-left mark (+ DRY RUN tag), title, `usage_tiles`, `usage_heatmap`, `usage_hours`, `usage_day(today)`. The top-right corner belongs to the caller.
- `show_usage`: stage version (turbines paused: `spin_paused`), adds grace text + Back.
- `open_usage_window` / `update_usage_window(left)` / `close_usage_window`: window version (Toplevel, `state("zoomed")`, redrawn on resize with an 80 ms debounce), top-right "time left · locks/shuts down at". `bring_to_front` makes it topmost for 400 ms: focus-stealing prevention otherwise left it behind the app in use (verified with `WindowFromPoint`: on top at 0.4–2.5 s after the click).
- `flag_click` / `poll_clicks`: see docs/tray.md (no Tk calls inside the click handler). Clicks during the notice are ignored.
- `usage_heatmap`: 20 weeks × 7 rounded cells; before the first record the cells are outlines ("no data yet"), not "zero". Hover → text next to the title (`day_tip`); click → `usage_day`. Side: busiest day, days with no breaks.
- `usage_day(date)`: redraws only items tagged `day` and moves the selection ring. Weekday, date, total and breaks, comparison, `usage_timeline` (zoomed by `timeline_range`: active hours ±1 h, at least 6 h; planned outline behind each used bar), up to 5 breaks (+ n more), Planned / Used / Longest, legend.
- The page is `USAGE_PAGE_H` (990) design units tall, so it scrolls with the mouse wheel (`scrollregion`; `App.clear` resets it for the other stage screens). Hills sit at the page bottom.
- `usage_routine(s)` (below the fold): "Your routine" card: 24-hour strip, blocked hours in `theme.BLOCKED`, the open window 13:00–19:00 in `theme.HALO`; today's breaks as small bars along its bottom edge (moss = Cutoff ended it, sun = stopped early); a "now" marker; status "Open now · until 19:00 (4 h 12 left)" (moss) or "Blocked now · opens at 13:00" (terracotta); a note that the routine is set with Claude, not in Settings. Reads `store.OPEN_FROM/OPEN_UNTIL`, so it follows any change to the routine.
- Measured 2026-11-21 at 1366×768: drawn in 0.12–0.15 s; 1.8% of one core while open.
