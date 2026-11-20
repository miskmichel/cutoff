# TODO

Work top-down. Each group points to its `docs/` file (created when its code lands).

## 0. Decisions
- [ ] Approve stack (§3), then write the Stack paragraph in CLAUDE.md
- [ ] Confirm name ("Timebox" is a working name)
- [x] End action: user-configurable in Settings (lock or shutdown), default lock

## 1. Store: `docs/store.md`
- [ ] Load/save state.json atomically, defaults on first run (§2)
- [ ] Session start / end / derived remaining time
- [ ] Tests

## 2. Enforcer: `docs/enforcer.md`
- [ ] OS adapter: lock, shutdown, dry-run (tests never touch the real laptop)
- [ ] Register / remove the one-shot scheduled task at `ends_at`
- [ ] Enforce-on-startup if a stored session already expired
- [ ] Tests

## 3. UI: `docs/ui.md`
- [ ] Full-screen limit prompt (presets + custom, capped by `max_minutes`)
- [ ] Countdown window
- [ ] Pre-end warning
- [ ] Settings (only when no session is running): end action lock/shutdown, presets, max minutes, warning time

## 4. Install: `docs/install.md`
- [ ] Register logon + unlock launch tasks
- [ ] Uninstall script
- [ ] Verify on the real laptop: kill the UI mid-session → still locks; reboot mid-session → resumes/enforces

## 5. Tooling: `docs/tooling.md`
- [ ] Screenshot helper (once there's a UI): crop to one window/element, print the delivered image size
