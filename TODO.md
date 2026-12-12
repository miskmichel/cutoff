# TODO

Work top-down. Each group points to its `docs/` file.

## 0. Decisions
- [x] Stack approved (§3)
- [x] Name: Cutoff
- [x] End action: user-configurable in Settings (lock or shutdown), default lock

## 1. Store: `docs/store.md`
- [x] Load/save state.json atomically, defaults on first run (§2)
- [x] Session start / end / derived remaining time; choosing grace deadline
- [x] Tests

## 2. Enforcer: `docs/enforcer.md`
- [x] OS adapter: lock, shutdown, dry-run
- [x] Register / replace the one-shot End task at `ends_at` (XML: battery, missed runs)
- [x] Enforce on startup if a stored session already expired; fail closed on corrupt state
- [x] Tests; real Task Scheduler run verified in dry-run

## 3. UI: `docs/ui.md`
- [x] Full-screen limit prompt (presets + custom, capped by `max_minutes`), not closable
- [x] Countdown window
- [x] Pre-end warning
- [x] Settings (only from the prompt)

## 4. Install: `docs/install.md`
- [x] Register logon + unlock launch task; uninstall
- [x] Real install on the laptop (`python -m cutoff install`, 2026-11-20)
- [ ] Human: verify for real: kill the UI mid-session → still ends on time; shut down mid-session → next boot asks fresh (no shutdown); lid closed past the deadline → ends on wake

## 5. Tooling: `docs/tooling.md`
- [x] Screenshot helper: crop to one window/region, print the delivered image size

## 6. Sunrise look: `docs/ui.md`, `docs/scene.md`
- [x] Anti-aliased drawing layer (GDI+), scene with animated turbines, pill buttons/fields
- [x] Prompt, settings, countdown chip, warning rebuilt in the G1 look
- [x] Tests: geometry + anti-aliasing; click flow re-verified in dry-run
- [x] Screenshot all four screens on the unlocked laptop and compare with the G1 mock (fixed: Other-row spacing, settings rows vs turbine blades)
- [x] Human: looked at it ("seems to be working")
- [ ] Prompt CPU is 5–7% of one core (target was ~2%); only while the prompt is up. Revisit if it matters.
- [x] Timer: tray icon with minutes left; warning pill only in the last minute (`docs/tray.md`)
- [ ] Human: show the tray icon once (Settings → Taskbar → Other system tray icons → pythonw) and hover to check the text

## 7. Fixes from first real use (2026-11-21): `docs/tray.md`, `docs/ui.md`, `docs/enforcer.md`
- [x] Tray timer froze after a transient Explorer failure → `show` retries instead of sticking
- [x] "Time's up" notice card: 30 s (setting "Time to save") before the end action; End task moved to end + notice; replaces the last-minute pill
- [x] Shutdown/restart/sign-out mid-session → session interrupted, next logon asks fresh (was: shut down at boot)
- [x] Verified in dry-run under pythonw: real tray text counts down and into the notice; notice card screenshot; End task fired exactly at end + 30 s; stale session at boot → "interrupted" via both the task and the UI
- [ ] Human: confirm all three on real use
- [x] No prompt at logon (2026-11-21 12:44, launch failed 0x80074001, Python never started): logon delay 10 s, RestartOnFailure ×3, `ui started` log line, crashes to `error.log`; Launch task reinstalled
- [ ] Human: watch for a missed prompt again; if it happens, check `~/.cutoff/enforce.log` for "ui started" and `~/.cutoff/error.log`

## 8. Usage screen ("Your usage", inside Cutoff, Cutoff sessions only)
- [x] Design plates A Garden / B Almanac / C Rhythm with sample data (`design/usage.html`)
- [x] Human: picked A · Garden
- [x] Spec agreed: Cutoff history only, "still here" heartbeat for early stops, grace keeps running on the screen
- [x] Built: `cutoff/usage.py` (12 tests), screen in `ui.py`, "Your usage" link on the prompt (`docs/usage.md`)
- [x] Verified: fixture history screenshot matches plate A; click redraws the day; real history shows "since 20 November"; 1.8% CPU
- [ ] Human: open it from the prompt and look (the click and real-data screenshots were partly covered by the Alt+Tab switcher)
- [x] Tray click during a session opens it in a maximized window (time left top right; closes at time's up). Fixed a fatal crash (Tk called inside the click dispatch) and the window opening behind the active app
- [ ] Human: click the tray icon in a real session (the dry run could only simulate the click)

## 9. Evening routine (hard-coded, no setting): `docs/store.md`, `docs/ui.md`
- [x] Spec agreed: blocked 19:00–24:00 (until midnight); sessions capped at 19:00; logon/unlock then → "See you tomorrow" 30 s, then the end action (lock/shutdown setting)
- [x] Built + tests (boundaries 18:58:59/18:59/19:00/23:59:59/00:00, cap, capped session ends 19:00, evening due after 30 s, End task alone ends it)
- [x] On-screen check with a faked clock: 18:52 → "max 7 · until 19:00", presets dimmed; 19:10 → "It's after 19:00 … See you tomorrow", "Locking in 0:28"
- [ ] Human: tonight, confirm the real 19:00 card and the evening screen

## 9b. Routine extended + shown on the usage page: `docs/store.md`, `docs/usage.md`
- [x] Blocked 19:00 → 12:00 noon next day (open 12:00–19:00 only); "evening" renamed "blocked" (legacy status still enforced); morning/evening screen texts
- [x] "Your routine" section below the usage page (scrolls): 24 h strip, today's breaks, now marker, open/blocked status
- [x] Routine section checked on screen (README screenshot); evening screen checked
- [x] 2026-11-25: blocked until 13:00 (open 13:00–19:00); screen texts now built from `store.OPEN_FROM/OPEN_UNTIL`
- [x] 2026-12-08: open 16:00–19:00 (blocked 19:00–16:00); tests' "daytime" moved to 16:00
- [x] README screenshots retaken (2026-12-12): prompt, notice, usage, routine (16:00–19:00), blocked; each checked by eye, captures with the Alt+Tab switcher discarded
- [ ] One unexplained suite failure on 2026-11-25 (not reproduced in 6 runs); suspect the timing-based tray click test (1.5 s window)

## 11. GitHub (public repo `cutoff`): README with screenshots
- [x] README rewritten for GitHub; screenshots usage/routine/blocked/tray (sample data, only Cutoff's own windows)
- [x] GitHub CLI installed (winget)
- [x] Human signed in (`gh auth login`, account miskmichel)
- [x] Public repo `miskmichel/cutoff` created and pushed (2026-12-12)

## 10. Tray icon redesign: `docs/tray.md`
- [x] Options page `design/tray-icons.html` (A Ring recommended, B Badge, C Glyph, current), rendered with the real GDI+ code at 16/24 px
- [x] Human picked C · Glyph; built (number in taskbar ink + time-left bar, follows the dark/light theme); real pixels checked at 6× zoom
- [ ] Human: look at it in the real tray (next session)

## Later (not started)
- [ ] Single .exe packaging, if wanted
