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
- [ ] Human: real install on the laptop (`python -m cutoff install`)
- [ ] Human: verify for real: kill the UI mid-session → still locks; reboot mid-session → resumes/enforces; lid closed past the deadline → locks on wake

## 5. Tooling: `docs/tooling.md`
- [x] Screenshot helper: crop to one window/region, print the delivered image size

## Later (not started)
- [ ] Single .exe packaging, if wanted
- [ ] History/stats view
