# §3 Stack

**Status: APPROVED 2026-11-20.** The authoritative summary is the Stack paragraph in CLAUDE.md.

| layer | choice | why |
|---|---|---|
| Language | Python 3.13 (Microsoft Store install) | Already installed; stdlib covers everything. |
| UI | tkinter (stdlib) | Full-screen, always-on-top window with no dependencies. |
| Storage | one JSON file (§2) | One user, tiny state. |
| Enforcement | Task Scheduler via `schtasks /Create /XML`; `LockWorkStation` (ctypes) / `shutdown /s /f /t 0` | Survives the UI being killed; per-user, no admin. XML needed for battery and missed-run settings (§1). |
| Launch | per-user task on logon + session unlock | Same mechanism; re-prompts after every unlock. |
| Python path in tasks | `pythonw.exe` next to `sys.executable` (the WindowsApps alias) | Verified 2026-11-20: Task Scheduler runs it, no console window. |
| Packaging | none (`python -m cutoff`) | No build step until behaviour is settled. |
| Tests | `unittest`; OS calls behind `RealOS`/`DryRunOS` and an injectable `run` | Tests never lock the laptop or touch real tasks. |
| Design tokens | `cutoff/theme.py` | One place for colors/fonts. |
| Anti-aliased drawing | Windows GDI+ via `ctypes` (`cutoff/gdiplus.py`), images handed to Tk as PPM/PNG | Tk canvas shapes are jagged; GDI+ ships with Windows (added 2026-11-20 for the Sunrise look). |
| Fonts | Sitka Display (question), Segoe UI Variable (text); both ship with Windows 11 | No font files to bundle. |

Allowed external runtime dependencies: **none**.

Rejected: C#/.NET WinForms (new toolchain); Electron/Tauri (heavy for one window).
