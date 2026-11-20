# §1 System overview

## Goal
Make the break limit a decision made in advance, not in the moment.

## Flow (what the human sees)
1. Log in to the laptop. The **limit prompt** appears automatically, full-screen and on top.
2. Pick a duration (presets + custom) and press Start. The prompt cannot be dismissed without starting a session (or locking the laptop).
3. A small, unobtrusive **countdown** shows remaining time.
4. A warning appears shortly before the end (default 1 minute).
5. At zero the laptop **locks** (or shuts down, per setting).
6. After unlock, the limit prompt appears again: a new session needs a new decision.

## Components
- **Prompt/countdown UI**: asks for the limit, writes the session (§2), shows time left. Holds no authoritative state.
- **Enforcer**: an OS-level scheduled action (Windows Task Scheduler) registered for `ends_at` the moment a session starts. Runs the end action even if the UI is closed, killed or crashed.
- **Startup hook**: launches the UI at logon and on unlock; on launch, enforces immediately if a stored session has already expired.
- **Store**: one JSON file on disk (§2). The only source of truth.

## Why enforcement is outside the UI
If the timer lived only in the app, ending the app process (Task Manager) would cancel the limit, which is exactly what a tired person would do. An OS scheduled task survives the UI dying. Rejected: a timer thread inside the UI (bypassable by killing the app); a Windows service (needs admin install and more surface than a one-shot scheduled task).

## Out of scope (for now)
Blocking specific sites/apps, stats/history views, multiple users, other operating systems.
