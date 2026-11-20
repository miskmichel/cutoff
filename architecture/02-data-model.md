# §2 Data model

Designed first. One file, `<home>\state.json` (default home `%USERPROFILE%\.cutoff`, overridable by `--home` or `CUTOFF_HOME`; never under AppData, which Store Python silently redirects), read and written by every component. No other copy of state exists (non-negotiable). Writes are atomic: temp file in the same dir, then `os.replace`.

## `Settings`
| field | type | meaning |
|---|---|---|
| `end_action` | `"lock"` \| `"shutdown"` | what happens at zero. Default `"lock"`. User-configurable. |
| `presets_min` | int[1..6] | duration buttons on the prompt. Default `[10, 15, 25]`; each ≤ `max_minutes`. |
| `max_minutes` | int 1..600 | longest session allowed. Default 60. |
| `warn_seconds` | int 0..600 | red warning lead time. Default 60. |

Settings can't change while a session is `running`. Missing keys on load are filled from defaults.

## `Session` (at most one, in `state.session`; `null` = none)
| field | type | meaning |
|---|---|---|
| `id` | str (uuid hex) | identifies the session; the End task carries it so a stale task does nothing. |
| `status` | `"choosing"` \| `"running"` | `choosing` = prompt is open, grace deadline; `running` = a limit was picked. |
| `minutes` | int | chosen limit (0 while choosing). |
| `started_at` | ISO-8601 with offset | when the prompt opened / Start was pressed. |
| `ends_at` | ISO-8601 with offset | the single deadline every component trusts. |
| `end_action` | `"lock"` \| `"shutdown"` | copied from Settings at creation; a choosing session follows settings edits, a running one never changes. |

When the end action fires, the session is removed (`session = null`); a `running` one is appended to `history`.

## `history`
Append-only list of ended running Sessions plus `ended_at`. Nothing reads it yet.

## File shape
```json
{
  "version": 1,
  "settings": { "end_action": "lock", "presets_min": [10, 15, 25], "max_minutes": 60, "warn_seconds": 60 },
  "session": null,
  "history": []
}
```

## Rules
- Remaining time = `ends_at - now`, always derived, never stored, so sleep/reboot can't freeze the clock.
- Due = status is choosing or running and `now >= ends_at`. On UI launch a due session is enforced immediately.
- Unreadable file: the UI moves it aside (`state.corrupt-<time>.json`) and starts fresh; the enforcer locks (fail closed).
