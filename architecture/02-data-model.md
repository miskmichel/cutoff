# §2 Data model

Designed first. One file, `%LOCALAPPDATA%\Timebox\state.json`, read and written by every component. No other copy of state exists (non-negotiable). Writes are atomic: write a temp file, then rename over the old one.

## `Settings`
| field | type | meaning |
|---|---|---|
| `end_action` | `"lock"` \| `"shutdown"` | what happens at zero. Default `"lock"`. |
| `presets_min` | int[] | duration buttons on the prompt, e.g. `[10, 15, 25]`. |
| `max_minutes` | int | longest session allowed (stops "999 minutes" as a bypass). |
| `warn_seconds` | int | warning lead time before the end. Default 60. |

Settings can only be changed while no session is running (changing them mid-session would be a bypass).

## `Session` (at most one active)
| field | type | meaning |
|---|---|---|
| `id` | str (UUID) | identifies the session and its scheduled task. |
| `started_at` | ISO-8601 with UTC offset | when Start was pressed. |
| `minutes` | int | the chosen limit. |
| `ends_at` | ISO-8601 with UTC offset | `started_at + minutes`. The single deadline every component trusts. |
| `end_action` | `"lock"` \| `"shutdown"` | copied from Settings at start, so a later settings change can't alter a running session. |
| `status` | `"running"` \| `"ended"` | `ended` once the end action fired. |

## `history` (append-only list of ended Sessions)
Kept for later stats; no UI reads it yet.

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
- Times are stored with an explicit offset; display uses America/Sao_Paulo local time.
- Remaining time = `ends_at - now`, always derived and never stored, so sleep/reboot can't freeze the clock.
- On startup: `session.status == "running"` and `now >= ends_at` → enforce immediately.
