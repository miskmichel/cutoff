# CLAUDE.md: Cutoff

Laptop commitment device: before using the laptop you set a time limit; when it runs out the laptop locks or shuts down. Windows 11, local only. See README.md.

## Doc map (the seven project files)
- **README.md**: what/who/status. Update when status or scope changes.
- **CLAUDE.md**: these rules. Update only when a rule changes (see Size cap).
- **ARCHITECTURE.md**: INDEX of § files in `architecture/`. Update when design changes. § numbers are permanent; never renumber. New section = new file + row (inserts: 7a, 7b).
- **docs.md**: INDEX of feature files in `docs/`. Every function, class and significant variable is documented there (format at top of docs.md). Update with the code.
- **TODO.md**: backlog by feature, checkboxes, each group points to its `docs/` file. Work top-down; tick items as they land.
- **changes_log.md**: INDEX, one row per month; entries in `changelog/YYYY-MM.md`, newest on top. Format in changes_log.md. Every commit gets an entry.
- **costs.md**: does not exist (no paid APIs). Create it the day a paid API is added: fixed + per-user cost per API, measured vs estimated.

ARCHITECTURE.md, docs.md, changes_log.md are indexes: grep them, open only the entry you need, never read one whole. Update the files your work touches in the same step as the change. Before a commit, the project files it touched must already be updated.

## Who drives
The human drives the loop; Claude is the car. Plan, code, test, fix: each step is the human's call. One step at a time, on instruction, then stop and wait.
- Told to plan: plan and stop, no code.
- Told to code: implement only what was approved, then stop.
- Told to test/fix: do that one step, report, stop.
- Spec before code past ~2 files: observable behaviour, the data, how we'll know it works; stop for a yes.
- Commit finished changes unasked, only files you touched, never another session's work. Don't push unless told.
- Don't advance a step or widen scope beyond what was asked.

## Guardrails
- Existing code > new code. Reuse before creating. No dead code.
- Same bug 2-3 times: stop, say so, propose a reset instead of piling on fixes.
- One task per session. Past ~150k tokens of context, start fresh.
- While iterating, run only the test file you're changing; run the full suite once before handing back.
- Write files with Edit/Write tools, not shell heredocs or sed.
- Say what must happen for a change to go live (restart, migration, reinstall of the scheduled task) and do it yourself if safe. Never trigger a real lock/shutdown without asking first.

## Same page
Agree on the observable outcome before code. Behaviour words mean what the human sees on screen, not the code construct of the same name. Restate the goal as something observable, get a yes, then build.
- Correct-looking work rejected twice: the success criterion is wrong, not the code. Stop and re-agree what "working" means; no third variant.
- A passing test that contradicts the human is a failing test. Believe the report; check what the test actually asserts.
- Verify by looking, not only measuring. UI: legible, cropped screenshots of the element being judged (helper: see TODO "Tooling"), never a downscaled full-screen sliver. Measure visible content, not the element box. Never call something fixed while the human can see it isn't.
- On a platform you can't run here, probe the real device first, make ONE small change, say plainly it's unverified, wait for the human to check.

## Non-negotiables
- The limit is chosen BEFORE use. No session without a limit.
- When time is up, a fixed notice (time to save) runs, then the lock/shutdown happens. No snooze, no extend, no cancel from inside a running session.
- Closing, killing or crashing the app must not cancel the enforcement. Enforcement lives outside the UI process (§1, §2).
- A shutdown, restart or sign-out ends the session with no end action; the next logon asks again. Lock/unlock and sleep keep it running (expired during sleep → end action on wake).
- Daily routine (hard-coded, not a setting; changed only when the human asks): open 16:00–19:00 only; blocked 19:00 to 16:00 next day. Sessions are capped to end by 19:00; logon/unlock while blocked → 30 s calm screen, then the end action.
- Local only: no network, no accounts, no data leaves the laptop.
- One data model (§2), one source of truth on disk; UI and enforcer both read it, never keep separate state.

## Branches
`main` = production. Parallel work goes in its own `git worktree` with its own `--home` (task names follow the home automatically); never `git checkout` another branch inside the production checkout. Merge back often.

## Stack
Python 3.13 standard library only: tkinter UI, JSON state file, `unittest` tests (`python -m unittest discover -s tests -t .`). Windows Task Scheduler (`schtasks /XML`) does enforcement and launch; end actions via `LockWorkStation` / `shutdown`. Art and rounded shapes are drawn anti-aliased with GDI+ via `ctypes` (`cutoff/gdiplus.py`), never with raw Tk canvas shapes. No build step, no packaging yet. Allowed external runtime dependencies: none (adding one needs the human's yes). Design tokens (colors, fonts) live in `cutoff/theme.py`; no literal colors elsewhere. Dev runs always use `--dry-run` and a scratch `--home`. Details: §3.

## Agents
Subagents only when the human explicitly asks; default is coding on the main thread. Spawned subagents always run on Sonnet (`model: sonnet`); the main thread keeps its own model. Available: `.claude/agents/code-reviewer.md`.

## Working with me
- Timezone: America/Sao_Paulo. Test anything time-based in this zone (scheduled tasks use local time; mind DST rules).
- Device: this Windows 11 laptop is the target and the test device.
- A one-letter/short pick ("b"): restate the pick in my words before building.
- When I flag one thing as inconsistent, change THAT thing to match the rest, not the rest to match it.
- Once a multi-step process is agreed, run it to the deliverable; stop only for a real decision of mine (pick, price, scope). Spec-before-code still holds.
- Asked for design options: several working options on one plain HTML page, with a recommendation.
- Product taste: solarpunk, clean, good vibes; must look polished and professional. Noisy generated art (random pixels/blocks) reads as amateur; use few, deliberate, smooth shapes or real art.
- My words: "12 am" = 12:00 noon (midday), not midnight. Add more here (or `docs/working-with-me.md`) as misunderstandings happen.

## Size cap
Hard cap 8,000 characters. Run `wc -c CLAUDE.md` before committing a change to it; if over, cut before committing. Adding a rule usually means removing or tightening another. Rules only: no examples, history or narrative here; evidence goes in the changelog or docs.
