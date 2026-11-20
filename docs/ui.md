# UI (`cutoff/ui.py`, `cutoff/theme.py`)

Sunrise look (design/solarpunk.html, plate G1): full-screen stage for the limit prompt and settings; during a session a tray icon (docs/tray.md) and, in the last minute, a warning pill (§1). Reads/writes state only through `store`; holds no authoritative state. Art and rounded shapes come from `scene` (docs/scene.md).

### `fmt(seconds) -> str` (cutoff/ui.py)
- **What it does:** `m:ss`, or `h:mm:ss` from one hour; rounds up and never shows negatives.
- **How it works:** rounding up means the display never reads `0:00` while time is left.

### `action_phrase(action, soon=False) -> str` (cutoff/ui.py)
- **What it does:** "Locks"/"Shuts down", or "Locking"/"Shutting down" for the warning.

### `single_instance(home) -> bool` (cutoff/ui.py)
- **What it does:** named mutex `Local\<task_folder>-ui`; False if another UI for this home is running.
- **How it works:** the handle is kept in module global `_mutex` for the process lifetime. Logon and unlock both launch the UI; this stops a second copy.

### `family(root, candidates) -> str` (cutoff/ui.py)
- **What it does:** first installed font family from a `theme` tuple, else the last candidate.

### `round_window(root, w, h)` (cutoff/ui.py)
- **What it does:** clips the borderless chip window to a pill with `CreateRoundRectRgn` + `SetWindowRgn`.
- **How it works:** window regions are 1-bit, so the chip's outer corners are slightly stepped; everything drawn inside is anti-aliased. Rejected: `-transparentcolor` (anti-aliased edges leave a colored fringe over unknown backgrounds).

### `class App(home, os_)` (cutoff/ui.py)
- **What it does:** owns the Tk root; close button/Alt+F4 disabled (`WM_DELETE_WINDOW` no-op). `self.images` caches every rendered image (Tk drops images without a Python reference).
- **How it works:** `self.session` is a cached copy for ticking; every mutation reloads from disk first.

#### `App.start()` / `App.tick()`
- Unchanged flow: corrupt state → reset; due → enforce and exit; running → chip; else `begin_choosing`, schedule the grace task, save, prompt. `tick` wakes just after the displayed second changes (≥ `MIN_TICK_MS`), once a second instead of 4×; at ≤0 enforces and closes; otherwise calls `self.status(left)`.
- CPU measured 2026-11-20 (8–10 s windows, noisy ±2 points): prompt/settings 5–7% of one core (only while the prompt is up, ≤2 min); chip ~2%; a bare Tk window 0.2%. Fewer turbine frames (36→24) made no measurable difference.

#### `App.build_stage()`
- Once per process: fullscreen topmost canvas; fonts sized in % of screen width (`theme.*_SIZE`, the mock's cqw); scene background image; one animated image per turbine (`spin`); top bar (sun mark, "C U T O F F", DRY RUN tag in dry-run).
- Startup cost measured 2026-11-20 at 1366×768: first paint 0.1–0.75 s.

#### `App.spin(item, frames, interval_ms, i=0)`
- Swaps a turbine's frame image; stops when the stage is gone. Interval = period / 3 / FRAMES (blades repeat every 120°).

#### `App.clear()`, `App.shape(kind, w, h)`, `App.button(...)`, `App.button_size(...)`, `App.field(...)`, `App.link(...)`, `App.row(y, parts)`, `App.error(y, text)`, `App.grace_line()`
- Stage widgets. Everything screen-specific is tagged `content` so `clear` removes it (and destroys embedded Entries); the scene and top bar stay.
- `shape` kinds: `primary`, `primary-hover`, `outline`, `outline-hover`, `field`; cached by size.
- `button` = pill image + text with a shared tag; hover swaps the image and cursor; click fires on release.
- `field` = pill image behind a borderless Entry of the same color.
- `row` centers a line of text/field/button parts (the "Other … Start" line).
- `grace_line` = "● Locks in m:ss if you don't choose" on the front hill; sets `self.status`.

#### `App.show_prompt(error="")`
- Question (Sitka), subtitle, preset pills, "Other [ ] min · max N [Start]" (Enter works), error in terracotta, grace line, Settings link top-right.

#### `App.begin(minutes)` / `App.begin_custom(text)`
- `start_session`, then `schedule_end`, then save. Errors re-show the prompt with the message; nothing is saved (the grace task stays).

#### `App.show_settings(error="")` / `App.save_settings(fields)`
- Same stage, laid out compactly so the rows stay above the near turbine's sweeping blades. Lock / Shut down two-way switch (`self.pending_action`, swapped in place so typed values survive), three pill fields, note, Back/Save. Grace countdown keeps running. Only reachable from the prompt.

#### `App.show_countdown()`
- Destroys the stage and hides the window; creates the tray icon (docs/tray.md) and sets `self.status` to update its label and hover text every second. When `left <= warn_seconds`, calls `show_chip` once and updates it after that. `start` removes the tray icon when the loop ends; `tick` removes it before enforcing.

#### `App.show_chip() -> update(left)`
- The warning pill: borderless, topmost, bottom-right, terracotta with a cream dot and `Locking in 0:42` (`DRY RUN · ` prefix in dry-run). Sized from the longest text it can show, so it never resizes. Lifted every tick.

### `run(home, os_) -> int` (cutoff/ui.py)
- DPI awareness (crisp text, physical pixels), single-instance check, `App.start()`.

### `theme` (cutoff/theme.py)
- Palette (`CREAM`, `SUN`, `HALO`, `HILL_*`, `TURBINE_FAR`, `MOSS`, `MOSS_HOVER`, `OUTLINE_HOVER`, `INK`, `MUTED`, `FIELD`, `FIELD_BORDER`, `ON_HILL`, `TERRACOTTA`, `ON_TERRACOTTA`), font candidate tuples (`SERIF` Sitka Display, `SANS`/`SANS_SEMIBOLD` Segoe UI Variable), stage sizes in % of width, chip sizes in px at 1366 wide.
