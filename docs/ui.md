# UI (`cutoff/ui.py`, `cutoff/theme.py`)

tkinter screens: limit prompt, settings, countdown (§1). Reads/writes state only through `store`; holds no authoritative state.

### `fmt(seconds) -> str` (cutoff/ui.py)
- **What it does:** `m:ss`, or `h:mm:ss` from one hour; rounds up and never shows negatives.
- **How it works:** rounding up means the display never reads `0:00` while time is left.

### `action_phrase(action, soon=False) -> str` (cutoff/ui.py)
- **What it does:** "Locks"/"Shuts down", or "Locking"/"Shutting down" for the warning.

### `single_instance(home) -> bool` (cutoff/ui.py)
- **What it does:** named mutex `Local\<task_folder>-ui`; False if another UI for this home is running.
- **How it works:** the handle is kept in module global `_mutex` so it lives as long as the process. Logon and unlock both launch the UI; this stops a second copy.

### `button(...)`, `label(...)` (cutoff/ui.py)
- **What it does:** flat themed widget factories; all colors/fonts from `theme`.

### `class App(home, os_)` (cutoff/ui.py)
- **What it does:** owns the Tk root; close button/Alt+F4 are disabled (`WM_DELETE_WINDOW` no-op).
- **How it works:** `self.session` is a cached copy for ticking only; every mutation reloads from disk first.

#### `App.start()`
- Corrupt state → reset. Due session → enforce and exit. Running → countdown. Otherwise `begin_choosing`, schedule the grace End task, save, show the prompt. Order: task scheduled before the state is saved.

#### `App.tick()`
- Every 250 ms: remaining time from the clock; at ≤0 calls `enforce_if_due(session_id=...)` and closes. Updates the active screen through `self.status(left)`.

#### `App.show_prompt(error="")`
- Full-screen, topmost. Preset buttons, "Other" field (Enter or Start), error line, "Locks in m:ss if you don't choose", Settings button. A DRY RUN banner shows in dry-run.

#### `App.begin(minutes)` / `App.begin_custom(text)`
- `start_session`, then `schedule_end`, then save. Rule errors and scheduling failures re-show the prompt with the message, and nothing is saved (the grace task stays in force).

#### `App.show_settings(error="")` / `App.save_settings(action, fields)`
- Same full-screen window; the grace countdown keeps running. Saves via `update_settings`; errors show inline. Only reachable from the prompt, so never during a running session.

#### `App.show_countdown()`
- Borderless topmost 300×48 box, bottom-right. `14:30 left`; within `warn_seconds` it turns red (`WARN_BG`), shows `Locking in 0:42`, and raises itself every tick.

### `run(home, os_) -> int` (cutoff/ui.py)
- **What it does:** DPI awareness (crisp text), single-instance check, `App.start()`.

### `theme` (cutoff/theme.py)
- **What it does:** the design tokens: `BG`, `SURFACE`, `SURFACE_HOVER`, `TEXT`, `MUTED`, `ACCENT`, `ACCENT_TEXT`, `WARN_BG`, `WARN_TEXT`, `ERROR`; fonts `TITLE`, `BODY`, `SMALL`, `BUTTON`, `CLOCK` (Segoe UI).
