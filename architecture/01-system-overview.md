# §1 System overview

## Goal
Make the break limit a decision made in advance, not in the moment.

## Flow (what the human sees)
1. Log in to or unlock the laptop. The **limit prompt** appears automatically, full-screen and on top. It can't be closed (close button and Alt+F4 do nothing).
2. Pick a preset or type minutes (capped by `max_minutes`). If nothing is picked within 2 minutes (`CHOOSE_SECONDS`), the laptop locks or shuts down anyway.
3. Nothing stays on screen: a tray icon by the clock shows the minutes left (hover: `Cutoff · 14:30 left · locks at 15:56`).
4. In the last `warn_seconds` the icon turns orange and counts seconds, and a pill pops up bottom-right: `Locking in 0:42` / `Shutting down in 0:42`.
5. At zero the end action runs. After unlock, the prompt appears again: a new session needs a new decision.
6. Settings (end action lock/shutdown, presets, max, warning) are reachable only from the prompt, i.e. never during a running session.

## Components
- **UI** (`cutoff/ui.py`, `cutoff/tray.py`): prompt, settings, tray timer, warning pill. Writes sessions (§2) but holds no authoritative state; also triggers the end action itself at zero for precision.
- **Enforcer** (`cutoff/enforcer.py`): a one-shot Windows scheduled task `<folder>\End` at `ends_at`, re-registered (same name, `/F`) every time a deadline is set: on prompt open (grace deadline) and on Start. Runs `python -m cutoff enforce --session <id>` even if the UI is closed, killed or crashed.
- **Launcher** (`cutoff/install.py`): scheduled task `<folder>\Launch` on logon + session unlock, runs the UI. A named mutex keeps one UI per home.
- **Store** (`cutoff/store.py`): one JSON file (§2). The only source of truth.

## Why enforcement is outside the UI
If the timer lived only in the app, ending the process (Task Manager) would cancel the limit: exactly what a tired person would do. A scheduled task survives the UI dying. Rejected: a timer inside the UI only (bypassable); a Windows service (admin install, more surface).

## Why a grace deadline on the prompt
Without it, killing the prompt meant unlimited use, so "no session without a limit" would be false. Opening the prompt schedules the end action for 2 minutes later; picking a limit replaces that deadline.

## Why XML tasks, not `schtasks /SC ONCE`
By default Windows tasks don't start on battery, and `/ST` has minute precision. The XML sets `DisallowStartIfOnBatteries=false`, `StartWhenAvailable=true` (a deadline missed while off/asleep runs at next chance), and second-precision `StartBoundary`.

## Fail closed
Unreadable state at enforce time → lock. A stale End task (session id no longer current) → nothing.

## Known gaps (accepted for now)
Changing the system clock, deleting the scheduled tasks, or signing in as another user bypass it. It's a commitment device, not parental control.

## Out of scope (for now)
Blocking specific sites/apps, stats views, multiple users, other operating systems.
