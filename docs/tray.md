# Tray timer (`cutoff/tray.py`, parts of `cutoff/ui.py`, `cutoff/scene.py`)

During a running session nothing is on screen: a tray icon next to the clock shows the time left. In the last `warn_seconds` the icon turns terracotta and counts seconds, and the warning chip pops up (docs/ui.md).

Why the tray: Windows 11 has no way to put text in the taskbar itself (deskbands/toolbars were removed). The human chose the tray over a taskbar button with a progress bar (2026-11-20).

### `NOTIFYICONDATAW`, `GUID` (cutoff/tray.py)
- **What it does:** ctypes layout of the shell structure; 976 bytes on 64-bit (test-enforced).

### `icon_size() -> int` (cutoff/tray.py)
- **What it does:** `GetSystemMetrics(SM_CXSMICON)`: the small-icon size in physical pixels (process is DPI-aware). 16 at 100% scaling.

### `Tray(uid=1)` (cutoff/tray.py)
- **What it does:** `show(hicon, tip)` adds or updates the icon and its hover text; `remove()` deletes it and its window.
- **How it works:** owns a hidden message-only window (`HWND_MESSAGE`, class `STATIC`) as the icon's identity, so Tk re-creating its windows (the chip turning borderless) can't orphan it. No click handling at all: nothing to click (no quit/cancel, non-negotiable). Without a callback window we can't hear Explorer's `TaskbarCreated`, so `show` re-adds whenever `NIM_MODIFY` fails. Killing the process leaves a ghost icon until hovered; the scheduled lock still fires.
- **Gotcha:** Windows 11 puts new tray icons in the ^ overflow. Visibility is per executable (`HKCU\Control Panel\NotifyIconSettings\<id>\IsPromoted`): the real app runs as `pythonw3.13.exe`, dev runs as `python3.13.exe`, so they are separate entries. Shown by the user once in Settings → Personalization → Taskbar → Other system tray icons. Cutoff never edits this itself.

### `icon_label(left, warn) -> str` / `tooltip(left, session) -> str` (cutoff/ui.py)
- **What it does:** icon text: seconds in the warning (while <100 s), else minutes rounded up, `"1h"`… from 100 minutes. Hover text: `Cutoff · 14:30 left · locks at 15:56` ("shuts down at" for shutdown).

### `tray_icon(label, warn, size) -> HICON` (cutoff/scene.py)
- **What it does:** a sun-yellow (warning: terracotta) disc with the label in bold Segoe UI, drawn with GDI+ and converted with `GdipCreateHICONFromBitmap` (keeps alpha).
- **How it works:** text size by label length (1 char 0.74, 2 chars 0.6, 3 chars 0.44 of the icon), checked at 6× zoom on the real tray. `App.show_countdown` caches one icon per label and destroys the previous one once replaced.

## Measured 2026-11-20 (1366×768, 100%)
- CPU with only the tray icon: 0.3% of one core.
- Hover text verified via the text Windows stored (`InitialTooltip`); synthetic mouse moves don't trigger tray tooltips, so no screenshot of it.
