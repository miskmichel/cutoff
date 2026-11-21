# Install and command line (`cutoff/install.py`, `cutoff/__main__.py`)

### `LOGON_DELAY` (cutoff/install.py)
- **What it does:** `"PT10S"`: the Launch task starts the UI 10 seconds after logon.
- **How it works:** on 2026-11-21 12:44 the logon launch failed with `0x80074001` and no Python process ever started (no AppX container for Python, nothing in Cutoff's log), while the same code ran fine moments later. Most likely the Store-Python app-execution alias can't be activated in the first instant of a logon. Not fully proven: Task Scheduler's operational log is disabled on this laptop. Unlock launches never showed this.

### `launch_triggers() -> str` (cutoff/install.py)
- **What it does:** XML for a LogonTrigger (with `LOGON_DELAY`) plus a SessionStateChangeTrigger (`SessionUnlock`), both for the current user.
- **How it works:** unlock as well as logon, because after a lock the next use must start with a new decision.

### `install(home, dry_run, run=subprocess.run) -> str` (cutoff/install.py)
- **What it does:** registers `<folder>\Launch` running `-m cutoff ui --home <home>`; returns the task name. Re-run it after changing task XML (the End task picks up XML changes on its next schedule).

### `uninstall(home, run=...)` (cutoff/install.py)
- **What it does:** deletes `Launch` and `End` for that home.
- **How it works:** leaves the empty task folder; schtasks can't delete folders and it's harmless.

### `main(argv=None) -> int` (cutoff/__main__.py)
- **What it does:** `python -m cutoff {ui,enforce,status,install,uninstall} [--home DIR] [--dry-run] [--session ID]`.
- **How it works:** `ui` first logs `ui started (pid N)`, so a missing line proves Python never started. `enforce` logs its result (`enforce <id>: enforced|interrupted|...`). Any exception in `ui`/`enforce` is written to `<home>/error.log` (pythonw has no console) and re-raised (exit code 1); a crashed `enforce` also locks first (fail closed). `tkinter` is imported only for `ui`, so the End task starts fast.
