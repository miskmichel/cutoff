# Cutoff

Willpower runs out; systems don't. Cutoff is a commitment device for a personal Windows laptop used for breaks (YouTube etc.). When you log in or unlock the laptop you must first set how long you'll use it (e.g. 15 minutes). When the time is up, the laptop locks or shuts down (you pick which in Settings). The limit is decided in advance, while rested, and enforced later without depending on willpower.

**For:** one person, on one laptop. No accounts, no network.

**Status:** installed on the laptop (2026-11-20); Sunrise look, tray timer. Data in `%USERPROFILE%\.cutoff`.

## Use
```
python -m cutoff install      # start asking at every logon/unlock
python -m cutoff uninstall    # stop
python -m cutoff status       # show the state file
python -m cutoff ui --dry-run --home <scratch dir>   # try it without locking anything
```

Docs: `CLAUDE.md` (working rules), `ARCHITECTURE.md`, `docs.md`, `TODO.md`, `changes_log.md`.
