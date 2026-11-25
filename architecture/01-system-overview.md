# §1 System overview

## Goal
Make the break limit a decision made in advance, not in the moment.

## Flow (what the human sees)
1. Log in to or unlock the laptop. The **limit prompt** appears automatically, full-screen and on top. It can't be closed (close button and Alt+F4 do nothing).
2. Pick a preset or type minutes (capped by `max_minutes`). If nothing is picked within 2 minutes (`CHOOSE_SECONDS`), the laptop locks or shuts down anyway.
3. Nothing stays on screen: a tray icon by the clock shows the minutes left (hover: `Cutoff · 14:30 left · locks at 15:56`). Clicking it opens "Your usage" in a normal window (read-only; can't pause or end the session).
4. When the chosen time is up, a **notice card** pops up centered, on top of everything, and can't be closed: "Time's up. Save your work now. Shutting down in 0:30" (`notice_seconds`, default 30). The tray icon turns orange and counts the same seconds.
5. At the end of the notice the end action runs. After unlock, the prompt appears again: a new session needs a new decision.
6. Settings (end action lock/shutdown, presets, max, time to save) and "Your usage" (heatmap of days, hours, day detail) are reachable only from the prompt, i.e. never during a running session; the prompt's grace countdown keeps running there.
7. Daily routine (hard-coded in `store.OPEN_FROM/OPEN_UNTIL`): the laptop is open 13:00–19:00 only; blocked 19:00 to 13:00 the next day. Before 19:00 choices are capped to end by 19:00 (the card then says "It's 19:00."); logging in or unlocking while blocked shows a calm screen ("It's after 19:00 … See you tomorrow at 13:00" or "It's before 13:00 … opens at 13:00") for 30 s, then the end action. The usage page shows the routine as a 24-hour strip.
8. Shutting down, restarting or signing out mid-session ends that session with no end action; the next logon asks fresh. Lock/unlock and sleep don't end it.

## Components
- **UI** (`cutoff/ui.py`, `cutoff/tray.py`): prompt, settings, tray timer, notice card. Writes sessions (§2) but holds no authoritative state; also triggers the end action itself at the enforce time for precision.
- **Enforcer** (`cutoff/enforcer.py`): a one-shot Windows scheduled task `<folder>\End` at the enforce time (`ends_at` + notice), re-registered (same name, `/F`) every time a deadline is set: on prompt open (grace deadline) and on Start. Runs `python -m cutoff enforce --session <id>` even if the UI is closed, killed or crashed.
- **Launcher** (`cutoff/install.py`): scheduled task `<folder>\Launch` on logon + session unlock, runs the UI. A named mutex keeps one UI per home.
- **Store** (`cutoff/store.py`): one JSON file (§2). The only source of truth.

## Why enforcement is outside the UI
If the timer lived only in the app, ending the process (Task Manager) would cancel the limit: exactly what a tired person would do. A scheduled task survives the UI dying. Rejected: a timer inside the UI only (bypassable); a Windows service (admin install, more surface).

## Why a grace deadline on the prompt
Without it, killing the prompt meant unlimited use, so "no session without a limit" would be false. Opening the prompt schedules the end action for 2 minutes later; picking a limit replaces that deadline.

## Why XML tasks, not `schtasks /SC ONCE`
By default Windows tasks don't start on battery, and `/ST` has minute precision. The XML sets `DisallowStartIfOnBatteries=false`, `StartWhenAvailable=true` (a deadline missed while asleep runs on wake), and second-precision `StartBoundary`. A deadline missed because the laptop was off also runs at boot, but then finds the session began before the new logon and does nothing (§2).

## Why "turned off = fresh start"
The human's call (2026-11-21): a shutdown mid-session followed by a boot used to shut the laptop down again immediately, with no question. Restarting to get a fresh limit is no easier than waiting for the lock and choosing again, so it doesn't weaken the commitment.

## Fail closed
Unreadable state at enforce time → lock. A stale End task (session id no longer current, or session from before this logon) → nothing.

## Known gaps (accepted for now)
Changing the system clock, deleting the scheduled tasks, or signing in as another user bypass it. It's a commitment device, not parental control.

## Out of scope (for now)
Blocking specific sites/apps, stats views, multiple users, other operating systems.
