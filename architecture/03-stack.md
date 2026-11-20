# §3 Stack

**Status: PROPOSED, awaiting the human's yes.** Not authoritative until CLAUDE.md "Stack" is updated.

| layer | proposal | why |
|---|---|---|
| Language | Python 3.13 (already installed) | No new toolchain; quick to iterate; stdlib covers everything needed. |
| UI | tkinter (stdlib) | Ships with Python, can do a full-screen always-on-top window; no dependencies. |
| Storage | one JSON file (§2) | One user, tiny state; a database would be overhead. |
| Enforcement | Windows Task Scheduler via `schtasks.exe`; end action via `rundll32 user32.dll,LockWorkStation` / `shutdown /s /t 0` | Survives the UI being killed; built into Windows; no admin rights needed for a per-user task. |
| Startup | per-user scheduled task on logon + on workstation unlock | Same mechanism as enforcement; re-prompts after each unlock. |
| Packaging | none at first (run with `pythonw`); later PyInstaller to a single .exe if wanted | Avoid a build step until the behaviour is right. |
| Tests | `unittest` (stdlib) | No dependencies; OS calls sit behind a small adapter so tests never lock the real laptop. |
| Hosting | none | Local only. |

Allowed external runtime dependencies (proposed): **none**.

Alternatives considered: C#/.NET WinForms (more native, but a new toolchain and SDK install); Electron/Tauri (heavy for one small window; Tauri needs Rust).
