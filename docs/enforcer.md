# Enforcer (`cutoff/enforcer.py`)

End actions and the Task Scheduler glue (§1).

### `RealOS` / `DryRunOS` (cutoff/enforcer.py)
- **What it does:** `lock()` / `shutdown()` adapters. `RealOS` acts; `DryRunOS` records into `.actions`. Both expose `dry_run`.
- **How it works:** `lock` uses `user32.LockWorkStation`, falling back to `rundll32`. `shutdown` is `shutdown /s /f /t 0`: `/f` because an app blocking shutdown would otherwise defeat the limit; the 30-second notice and the Settings note cover the data-loss risk.

### `log(home, line)` (cutoff/enforcer.py)
- **What it does:** appends a timestamped line to `<home>/enforce.log`.
- **How it works:** the only record of what a background task did; used to verify the End task in dry-run.

### `log_error(home, text)` (cutoff/enforcer.py)
- **What it does:** appends a timestamped crash report to `<home>/error.log`. Used by `__main__` for `ui`/`enforce` crashes.

### `perform(home, action, os_)` (cutoff/enforcer.py)
- **What it does:** logs, then runs `lock` or `shutdown` on the adapter.

### `logon_time() -> datetime | None` (cutoff/enforcer.py)
- **What it does:** when the current Windows logon began, from `WTSQuerySessionInformationW(WTSSessionInfo).LogonTime` (FILETIME → aware local datetime). None if Windows won't say.
- **How it works:** a shutdown, restart or sign-out always means a new logon; lock/unlock and sleep don't. Rejected: boot time from `GetTickCount64`, because Fast Startup keeps the kernel's uptime across a normal shutdown. `_WTSINFOW` is 216 bytes on 64-bit (verified 2026-11-21: logon 08:28:20 matched the actual boot).

### `enforce_if_due(home, os_, at=None, session_id=None, logon=None) -> str` (cutoff/enforcer.py)
- **What it does:** runs the end action if the stored session is due (after its notice).
- **Inputs / Outputs:** `logon` defaults to `logon_time()` (tests inject it). Returns `"enforced"`, `"not-due"`, `"no-session"`, `"interrupted"` (session began before this logon: dropped, no action), `"stale"` (id mismatch) or `"corrupt-locked"`.
- **How it works:** the logon check comes first, so a deadline missed while the laptop was off (the task runs at boot via `StartWhenAvailable`) never acts: that was the 2026-11-21 08:27 surprise shutdown. Saves the ended state BEFORE acting, because shutdown can kill the process. Idempotent: a second call finds no session. Unreadable state → lock (fail closed). Called by both the UI (at the enforce time) and the End task (backstop).

### `task_folder(home) -> str` (cutoff/enforcer.py)
- **What it does:** `"Cutoff"` for the real home (`store.real_home()`); `"Cutoff-<sha1[:8]>"` for any other home.
- **How it works:** tests, dev runs and worktrees can never overwrite the real tasks, without any extra configuration.

### `pythonw() -> str`, `user_id() -> str` (cutoff/enforcer.py)
- **What it does:** interpreter for tasks (`pythonw.exe` beside `sys.executable`, so no console flashes) and `DOMAIN\user` for task principals/triggers.

### `cli_args(command, home, dry_run, *extra) -> str` (cutoff/enforcer.py)
- **What it does:** the `-m cutoff ...` argument string a task runs, with `--home` quoted and `--dry-run` passed through.

### `task_xml(triggers, arguments, description) -> str` (cutoff/enforcer.py)
- **What it does:** Task Scheduler XML for a per-user, interactive, least-privilege task.
- **How it works:** XML instead of `/SC ONCE` flags: battery start allowed, `StartWhenAvailable` runs missed deadlines after boot/wake, `RestartOnFailure` retries a failed start every minute up to 3 times (added 2026-11-21 after a failed logon launch), second-precision start, `IgnoreNew` for duplicates, no time limit.

### `register(home, name, xml, run=subprocess.run)`, `unregister(home, name, run=...)` (cutoff/enforcer.py)
- **What it does:** `schtasks /Create /XML ... /F` (replace) and `schtasks /Delete ... /F`.
- **How it works:** XML is written UTF-16 (schtasks requirement) to a temp file in home and always removed. `register` raises `RuntimeError` on failure; `run` is injectable for tests.

### `schedule_end(home, session, dry_run, run=...)` (cutoff/enforcer.py)
- **What it does:** one-shot `<folder>\End` task at `store.enforce_at(session)` (end of the chosen time + notice) running `enforce --session <id>`, so killing the app during the notice still ends the session on time.
- **How it works:** one task name, replaced each time, so there is never more than one pending deadline. Start time is local time without offset (Task Scheduler's format).
