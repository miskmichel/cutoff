# §4 Deployment

Target: this Windows 11 laptop, current user only. No server, no network.

## Install / uninstall
- `python -m cutoff install`: registers `\Cutoff\Launch` (logon + unlock → UI). The End task is created by the UI as needed.
- `python -m cutoff uninstall`: deletes `Launch` and `End`. An empty `\Cutoff` task folder may remain (harmless).
- The tasks run code from this repo's folder (WorkingDirectory = repo root), so `main` here is what runs. Moving the repo means re-running install.
- State: `%LOCALAPPDATA%\Cutoff\state.json`; log: `enforce.log` next to it.

## Going live after a change
- UI or enforcer code: takes effect at the next launch (unlock/logon) or the next End task run; nothing to restart unless a UI is open.
- Task XML / triggers changed: re-run `python -m cutoff install`.
- Data-model change: bump `version` and migrate on load.

## Worktrees and tests
Any `--home` other than the real one gets its own task folder `Cutoff-<hash>`, so dev/test runs never replace the real tasks. Use `--dry-run` (logs `DRY-RUN lock` instead of acting) and clean up with `uninstall --home <dir>`.

## Safety while developing
Never trigger a real lock/shutdown or run a non-dry-run `install` without asking first.
