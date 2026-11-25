# Cutoff

**Willpower runs out. Systems don't.**

Cutoff is a commitment device for a Windows laptop you use for breaks. Every time you log in or unlock it, Cutoff asks one question first: *how long will you use this laptop?* You decide while you're fresh. When the time is up, you get 30 seconds to save your work, and then the laptop locks or shuts down. No snooze, no "five more minutes".

![The question Cutoff asks before every session](docs/screenshots/prompt.png)

## How it works

1. **Decide first.** Log in or unlock, and a full-screen question appears. Pick 10, 15 or 25 minutes, or type your own. It can't be closed, and if you don't choose within 2 minutes, the laptop locks anyway.
2. **Out of your way.** The question disappears and a tiny timer lives in the tray by the clock: the minutes left, with a thin bar that shrinks as your break runs down. Click it to see your usage.
3. **Time's up.** A calm card gives you 30 seconds to save your work, then the laptop locks or shuts down, whichever you chose in Settings.
4. **Next time, decide again.** Unlock, and you're asked again. Every break is a fresh decision.

![The 30-second "Time's up" card](docs/screenshots/notice.png)

![The tray timer: minutes left and a shrinking bar; terracotta in the last 30 seconds](docs/screenshots/tray.png)

## A daily routine

The laptop is only open from **13:00 to 19:00**. A session can't run past 19:00 (at 18:50 the longest you can pick is 10 minutes). Log in during the blocked hours and you get a quiet screen for 30 seconds, then the lock or shutdown. The routine is hard-coded on purpose: it's not a setting you can quietly change on a tired evening.

![Logging in after 19:00](docs/screenshots/blocked.png)

## See your breaks

"Your usage" shows how much you used the laptop, which days and which hours: this week vs last week, your daily average, how much of your planned time you actually used, a heatmap of every day, your break hours, and a click-through timeline for any day. Scroll down for your routine. It opens from the question screen, or from the tray icon during a session.

![Your usage: heatmap, hours and the day's timeline](docs/screenshots/usage.png)

![Your routine: open 13:00 to 19:00, with today's breaks and a "now" marker](docs/screenshots/routine.png)

*(Screenshots use generated sample data.)*

## Hard to cheat (on purpose)

- **Killing the app doesn't help.** The lock or shutdown is a Windows scheduled task set the moment you choose. Close Cutoff in Task Manager and it still happens on time.
- **The question can't be dodged.** Opening it schedules a lock 2 minutes out. Picking a limit replaces that deadline.
- **Sleeping through it doesn't help.** If the time ran out while the lid was closed, it locks when the laptop wakes.
- **Turning it off is a clean slate.** Shutting down or restarting mid-session ends that session. The next login simply asks again, with no surprise shutdown at boot.
- **Fail closed.** If its data file is unreadable, or the enforcer crashes, it locks rather than giving you free time.

It's a commitment device, not parental control. Someone determined (system clock, deleting the tasks, another account) can get around it. The point is that the easy path is the one you chose in advance.

## Install

Requirements: Windows 11 and Python 3.13 (the Microsoft Store version works). No other dependencies.

```
git clone <this repo>
cd cutoff
python -m cutoff install      # ask at every login and unlock
python -m cutoff uninstall    # stop
python -m cutoff status       # show the data file
python -m cutoff ui --dry-run --home <scratch dir>   # try it safely: nothing locks
```

Cutoff runs from the folder you cloned it into, so keep it there (or run `install` again after moving it). Data lives in `%USERPROFILE%\.cutoff`. Nothing leaves the laptop: no network, no accounts.

## How it's built

- **Python 3.13 standard library only.** tkinter for the screens, one JSON file for state, `unittest` for tests.
- **Windows Task Scheduler** (registered from XML) does the enforcement and the launch at login/unlock, so it works on battery and after missed deadlines.
- **Smooth, professional drawing.** tkinter's own shapes are jagged, so the art (sun, hills, wind turbines), the rounded buttons and the tray icon are drawn anti-aliased with Windows' GDI+ through `ctypes`.
- **Tray icon** via `Shell_NotifyIcon` with a hidden message-only window. It follows Windows' dark/light taskbar.
- **The look** is "Sunrise": cream sky, a golden sun, green hills, slow turbines; serif questions (Sitka) and Segoe UI Variable text. Both fonts ship with Windows.

Tests: `python -m unittest discover -s tests -t .`

## Status

In daily use on one laptop since November 2026. Built for one person; no packaging yet.

Project docs: [`ARCHITECTURE.md`](ARCHITECTURE.md) (design), [`docs.md`](docs.md) (every function), [`TODO.md`](TODO.md), [`changes_log.md`](changes_log.md), and [`CLAUDE.md`](CLAUDE.md) (the rules Claude Code follows when working on it). The design explorations are in [`design/`](design/).
