# Store (`cutoff/store.py`)

State file access and the session rules from §2. Pure functions on a `state` dict plus `load`/`save`; callers load, mutate, save.

### Constants (cutoff/store.py)
- **What it does:** `VERSION=1`; `CHOOSE_SECONDS=120` grace on the prompt; `END_ACTIONS=("lock","shutdown")`; `DEFAULT_SETTINGS` (incl. `notice_seconds=30`); `LEGACY_SETTINGS=("warn_seconds",)` dropped on load.
- **How it works:** `CHOOSE_SECONDS` is a constant, not a setting: making it editable would add a bypass knob for no benefit.

### `StateError` / `RuleError` (cutoff/store.py)
- **What it does:** `StateError` = state.json unreadable. `RuleError(ValueError)` = request the rules forbid (bad minutes, settings during a session).
- **How it works:** `RuleError` subclasses `ValueError` so the UI can catch parse errors and rule errors in one place.

### `default_state() -> dict` (cutoff/store.py)
- **What it does:** fresh state: defaults, no session, empty history.

### `real_home() -> Path` / `default_home() -> Path` (cutoff/store.py)
- **What it does:** `real_home` = the production data dir `%USERPROFILE%\.cutoff`; `default_home` = `CUTOFF_HOME` env, else `real_home()`.
- **How it works:** not under AppData because Microsoft Store Python silently redirects AppData writes into `...\Packages\PythonSoftwareFoundation...\LocalCache`, where `schtasks` can't read the task XML and where state would vanish with a Python reinstall. Rejected: writing only the XML to Temp (state would still be hidden).

### `state_path(home) -> Path` (cutoff/store.py)
- **What it does:** `<home>/state.json`.

### `now() -> datetime` (cutoff/store.py)
- **What it does:** current local time, timezone-aware.
- **How it works:** aware datetimes everywhere so stored offsets compare correctly.

### `load(home) -> dict` (cutoff/store.py)
- **What it does:** reads state; missing file → defaults; fills missing settings keys from defaults; drops legacy settings keys.
- **Inputs / Outputs:** `home` path-like → state dict. Raises `StateError` on unreadable/invalid JSON.
- **How it works:** doesn't repair on its own; the caller decides (UI resets, enforcer fails closed).

### `save(home, state)` (cutoff/store.py)
- **What it does:** atomic write: `mkstemp` in the same dir, then `os.replace`.
- **How it works:** same-dir temp keeps `os.replace` atomic; a crash mid-write never leaves a half file.

### `reset_corrupt(home) -> dict` (cutoff/store.py)
- **What it does:** renames an unreadable state.json to `state.corrupt-<time>.json`, returns defaults. Kept for inspection, never deleted.

### Daily routine: `OPEN_FROM`, `OPEN_UNTIL`, `BLOCKED_SECONDS`, `open_from(at)`, `open_until(at)`, `hm(hhmm)`, `is_blocked(at)`, `max_minutes_now(state, at)`, `begin_blocked(state, at)` (cutoff/store.py)
- **What it does:** hard-coded routine (the human's, constants, never a setting): open 16:00–19:00, blocked 19:00 to 16:00 the next day (2026-12-08; 2026-11-25 until 13:00; 2026-11-22 until 12:00; 2026-11-21 it was 19:00–24:00 and the status was called `evening`). `is_blocked` is true before `OPEN_FROM` and from one minute before `OPEN_UNTIL` (under a minute left can't be a session). `max_minutes_now` = the max-minutes setting capped to whole minutes until 19:00 (0 when blocked). `begin_blocked` creates a `blocked` session ending `at + BLOCKED_SECONDS` with the settings' end action.
- **How it works:** `start_session` refuses when blocked and caps at `max_minutes_now` ("until 19:00 the longest is 10 min"), so a session ends by 19:00 and its notice runs 19:00–19:00:30. `blocked` (and legacy `evening`) sessions are due like choosing ones and never go to history. `hm((16, 0))` → "16:00": every routine time on screen is built from the constants with it, so changing the routine is a one-line edit. Tests pin times (`RoutineTest`); tests that use the real clock call `tests.pin_daytime`.

### `begin_choosing(state, at) -> dict` (cutoff/store.py)
- **What it does:** creates a `choosing` session ending `at + CHOOSE_SECONDS`.
- **How it works:** raises `RuleError` if a session is running. Replaces an older choosing session. The grace deadline is what makes killing the prompt pointless.

### `start_session(state, minutes, at) -> dict` (cutoff/store.py)
- **What it does:** creates a `running` session of `minutes`, new id, `end_action` and `notice_seconds` copied from settings.
- **Inputs / Outputs:** `minutes` must be an `int` in `1..max_minutes`, else `RuleError`. Returns the session (also stored in `state`).
- **How it works:** a new id each time means the previous End task (grace) is recognisably stale even if it somehow survived.

### `ends_at(session)`, `enforce_at(session)`, `remaining(session, at)`, `is_due(session, at)` (cutoff/store.py)
- **What it does:** when the chosen time is up; when the end action runs (`ends_at + notice_seconds`, 0 if the field is missing or for the prompt's grace); seconds until `ends_at` (negative during the notice); due = choosing/running and `at >= enforce_at`.
- **How it works:** remaining is always derived, never stored, so sleep can't pause the clock. The notice is part of the session (not read live from settings) so the End task and the UI agree on one enforce time.

### `touch(home, session_id, at) -> bool` / `HEARTBEAT_SECONDS = 60` (cutoff/store.py)
- **What it does:** writes `last_seen` on the running session; the UI calls it once a minute. Returns False (and writes nothing) for another/no session, a non-running one, or from 5 s before `ends_at` on.
- **How it works:** gives an early shutdown a real end time (±1 min) for the usage screen; `_close` copies the session into history, so `last_seen` travels with it. The cut-off before the end stops a late heartbeat from writing back a session the enforcer just ended.

### `started_before(session, moment) -> bool` (cutoff/store.py)
- **What it does:** True if the session's `started_at` is before `moment` (the current Windows logon). False for no session or no moment.

### `mark_ended(state, at)` / `interrupt(state, at)` (cutoff/store.py)
- **What it does:** clear `state.session`; a `running` one goes to `history` as `ended` (end action ran) or `interrupted` (laptop was turned off/restarted/signed out mid-session), with `ended_at`.
- **How it works:** both use `_close`. Choosing sessions aren't history: no limit was ever picked.

### `update_settings(state, changes) -> dict` (cutoff/store.py)
- **What it does:** validates and applies settings; a choosing session adopts the new `end_action`.
- **Inputs / Outputs:** partial dict of settings. `RuleError` if running or invalid; state untouched on error.
- **How it works:** bounds stop silly values (e.g. 0 or 10,000 minutes). Running sessions keep their copied action, so a mid-session change can't soften the end.
