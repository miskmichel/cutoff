# §2 Data model

Designed first. One file, `<home>\state.json` (default home `%USERPROFILE%\.cutoff`, overridable by `--home` or `CUTOFF_HOME`; never under AppData, which Store Python silently redirects), read and written by every component. No other copy of state exists (non-negotiable). Writes are atomic: temp file in the same dir, then `os.replace`.

## `Settings`
| field | type | meaning |
|---|---|---|
| `end_action` | `"lock"` \| `"shutdown"` | what happens at the end. Default `"lock"`. User-configurable. |
| `presets_min` | int[1..6] | duration buttons on the prompt. Default `[10, 15, 25]`; each ≤ `max_minutes`. |
| `max_minutes` | int 1..600 | longest session allowed. Default 60. |
| `notice_seconds` | int 5..300 | "time to save": after the chosen time is up, the notice card counts this down before the end action. Default 30. |

Settings can't change while a session is `running`. Missing keys on load are filled from defaults. Legacy key `warn_seconds` (the old last-minute pill, until 2026-11-21) is dropped on load.

## `Session` (at most one, in `state.session`; `null` = none)
| field | type | meaning |
|---|---|---|
| `id` | str (uuid hex) | identifies the session; the End task carries it so a stale task does nothing. |
| `status` | `"choosing"` \| `"running"` \| `"blocked"` | `choosing` = prompt is open, grace deadline; `running` = a limit was picked; `blocked` = blocked hours (19:00–16:00) calm screen (30 s, then the end action; never history). Legacy `"evening"` (2026-11-21) is treated as `blocked`. |
| `minutes` | int | chosen limit (0 while choosing). |
| `started_at` | ISO-8601 with offset | when the prompt opened / Start was pressed. Compared with the Windows logon time. |
| `ends_at` | ISO-8601 with offset | when the chosen time is up (or the prompt's grace deadline). |
| `end_action` | `"lock"` \| `"shutdown"` | copied from Settings at creation; a choosing session follows settings edits, a running one never changes. |
| `notice_seconds` | int | copied from Settings at Start (0 for choosing). Missing in sessions saved before 2026-11-21 = 0. |
| `last_seen` | ISO-8601 with offset, optional | "still here" heartbeat, written once a minute while running (stops 5 s before `ends_at`). Gives an interrupted session its real end for the usage screen. |

Derived: **enforce time** = `ends_at + notice_seconds`. That is when the End task runs and when the session is due.

When the end action fires, the session is removed (`session = null`); a `running` one is appended to `history` as `ended`. A session that began before the current Windows logon is removed without any action; a `running` one goes to `history` as `interrupted`.

## `history`
Append-only list of running Sessions that ended (`status` `ended` | `interrupted`) plus `ended_at` (for `interrupted`, the time it was noticed, not the real end: use `last_seen`). Read by the usage screen (`cutoff/usage.py`).

## File shape
```json
{
  "version": 1,
  "settings": { "end_action": "lock", "presets_min": [10, 15, 25], "max_minutes": 60, "notice_seconds": 30 },
  "session": null,
  "history": []
}
```

## Rules
- Remaining time = `ends_at - now`, always derived, never stored, so sleep can't freeze the clock. Negative = in the notice.
- Due = status is choosing or running and `now >= enforce time`. On UI launch a due session is enforced immediately (e.g. it expired during sleep).
- Started before the current Windows logon (shutdown, restart, sign-out happened since) → interrupted: no end action, fresh prompt. Checked by both the UI at launch and the End task. Logon time from `WTSQuerySessionInformation`, not boot time (Fast Startup keeps the kernel uptime across shutdowns).
- Unreadable file: the UI moves it aside (`state.corrupt-<time>.json`) and starts fresh; the enforcer locks (fail closed).
