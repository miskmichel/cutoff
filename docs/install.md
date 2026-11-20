# Install and command line (`cutoff/install.py`, `cutoff/__main__.py`)

### `launch_triggers() -> str` (cutoff/install.py)
- **What it does:** XML for a LogonTrigger plus a SessionStateChangeTrigger (`SessionUnlock`), both for the current user.
- **How it works:** unlock as well as logon, because after a lock the next use must start with a new decision.

### `install(home, dry_run, run=subprocess.run) -> str` (cutoff/install.py)
- **What it does:** registers `<folder>\Launch` running `-m cutoff ui --home <home>`; returns the task name.

### `uninstall(home, run=...)` (cutoff/install.py)
- **What it does:** deletes `Launch` and `End` for that home.
- **How it works:** leaves the empty task folder; schtasks can't delete folders and it's harmless.

### `main(argv=None) -> int` (cutoff/__main__.py)
- **What it does:** `python -m cutoff {ui,enforce,status,install,uninstall} [--home DIR] [--dry-run] [--session ID]`.
- **How it works:** `enforce` also logs its result (`enforce <id>: enforced|stale|...`), which is how a task run is verified. `tkinter` is imported only for `ui`, so the End task starts fast.
