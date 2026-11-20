# §4 Deployment

Target: this Windows 11 laptop, current user only. No server, no network.

## Install (planned)
1. Code lives in this repo; `main` is what runs.
2. An install script registers the per-user scheduled tasks: launch the UI at logon and on workstation unlock (§1).
3. State lives in `%LOCALAPPDATA%\Timebox\state.json` (§2), outside the repo.

## Going live after a change
- UI-only change: close and reopen the UI (or log out and back in).
- Change to task registration or end action: re-run the install script.
- Data-model change: bump `version` in state.json and migrate on load.

## Worktrees
A worktree copy must use its own data dir and its own task names (suffix with the branch) so it never touches the real session.

## Safety while developing
Never trigger a real lock/shutdown without asking first. Use the test adapter or a "dry-run" end action that only logs.
