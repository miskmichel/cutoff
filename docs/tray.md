# Tray timer (`cutoff/tray.py`, parts of `cutoff/ui.py`, `cutoff/scene.py`)

During a running session nothing is on screen: a tray icon next to the clock shows the time left. When the time is up the icon turns terracotta and counts the notice seconds, while the notice card is up (docs/ui.md).

Why the tray: Windows 11 has no way to put text in the taskbar itself (deskbands/toolbars were removed). The human chose the tray over a taskbar button with a progress bar (2026-11-20).

### `NOTIFYICONDATAW`, `GUID` (cutoff/tray.py)
- **What it does:** ctypes layout of the shell structure; 976 bytes on 64-bit (test-enforced).

### `icon_size() -> int` (cutoff/tray.py)
- **What it does:** `GetSystemMetrics(SM_CXSMICON)`: the small-icon size in physical pixels (process is DPI-aware). 16 at 100% scaling.

### `Tray(uid=1, on_click=None)` (cutoff/tray.py)
- **What it does:** `show(hicon, tip)` adds or updates the icon and its hover text; `remove()` deletes it and its window. A left click (button up) calls `on_click`; right-click, double-click and hover do nothing (no menu, no quit/cancel: non-negotiable).
- **How it works:** owns a hidden message-only window of our own class `CutoffTrayWindow` (registered once, `_wndproc` kept alive for the process) as the icon's identity, so Tk re-creating its windows (the notice card turning borderless) can't orphan it. The shell sends `CALLBACK_MESSAGE` (`WM_APP+1`) to it; Tk's event loop dispatches it (same thread). **`on_click` must not call Tk:** it runs inside Tk's own message dispatch, and a Tk call there kills Python ("PyEval_RestoreThread … GIL is released", reproduced 2026-11-21). The UI's handler only sets a flag (`App.flag_click`) that `App.poll_clicks` picks up every 150 ms. Regression test runs the real mainloop in a child process. `show` tries MODIFY (or ADD if never shown), then the other one; if both fail it keeps `shown` unchanged and retries next tick. `remove` always sends DELETE. Killing the process leaves a ghost icon until hovered; the scheduled lock still fires.
- **Bug fixed 2026-11-21:** `Shell_NotifyIcon` fails transiently when Explorer is busy (right after logon). The old `show` then set `shown=False` and only ever retried ADD, which fails while the icon exists, so the icon froze for the rest of the session (seen 2026-11-20 at 16:24: "29:07 left" with ~13 min actually left). Regression tests: `tests/test_tray.py` (`test_recovers_after_windows_rejects_an_update`).
- **Reading the real tray:** Windows exposes each icon's accessible name as `<first tooltip> <current tooltip>`; the second part is the live one. Script used to verify: UI Automation over `Shell_TrayWnd` and `TopLevelWindowForOverflowXamlIsland`.
- **Gotcha:** Windows 11 puts new tray icons in the ^ overflow. Visibility is per executable (`HKCU\Control Panel\NotifyIconSettings\<id>\IsPromoted`): the real app runs as `pythonw3.13.exe`, dev runs as `python3.13.exe`, so they are separate entries. Shown by the user once in Settings → Personalization → Taskbar → Other system tray icons. Cutoff never edits this itself.

### `icon_label(left, warn) -> str` / `tooltip(left, session) -> str` (cutoff/ui.py)
- **What it does:** icon text: seconds during the notice (while <100 s), else minutes rounded up, `"1h"`… from 100 minutes. Hover text: `Cutoff · 14:30 left · locks at 15:56` ("shuts down at" for shutdown); during the notice `App.show_countdown` uses `Cutoff · Locking in 0:25` instead.

### `tray_painter(label, notice, size, fraction, dark)` / `tray_icon(...) -> HICON` (cutoff/scene.py)
- **What it does:** plate C · Glyph of `design/tray-icons.html` (picked 2026-11-21, replacing the yellow disc the human found unprofessional): the number in bold Segoe UI in the taskbar's own ink (`TRAY_INK_DARK` white / `TRAY_INK_LIGHT` near-black), a thin rounded bar underneath: faint ink track, sun-yellow fill = `fraction` of the time left. During the notice the number and bar are terracotta. `tray_icon` converts with `GdipCreateHICONFromBitmap` (keeps alpha).
- **How it works:** text size by label length (1 char 0.74, 2 chars 0.58, 3 chars 0.44) in a box wider than the icon so "25" isn't clipped at 16 px (it was, in the first plate). `App.show_countdown` keys icons by (label, notice, bar length in whole pixels, theme), so a new icon is made only when one of those changes, and destroys the previous one.

### `taskbar_is_dark() -> bool` (cutoff/tray.py)
- **What it does:** reads `HKCU\...\Themes\Personalize\SystemUsesLightTheme` (0 = dark, the default; dark if unreadable). Checked every tick, so switching Windows' theme recolours the icon within a second.

## Measured 2026-11-20 (1366×768, 100%)
- CPU with only the tray icon: 0.3% of one core.
- Hover text verified via the text Windows stored (`InitialTooltip`); synthetic mouse moves don't trigger tray tooltips, so no screenshot of it.
