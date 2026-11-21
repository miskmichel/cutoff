"""End actions and Windows Task Scheduler glue (architecture §1)."""
import ctypes
import getpass
import hashlib
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape

from . import store

REPO = Path(__file__).resolve().parent.parent
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


# ---- end actions -----------------------------------------------------------

class RealOS:
    dry_run = False

    def lock(self):
        if not ctypes.windll.user32.LockWorkStation():
            subprocess.run(["rundll32.exe", "user32.dll,LockWorkStation"], creationflags=NO_WINDOW)

    def shutdown(self):
        subprocess.run(["shutdown", "/s", "/f", "/t", "0"], creationflags=NO_WINDOW)


class DryRunOS:
    """Logs instead of acting, so development never locks the laptop."""
    dry_run = True

    def __init__(self):
        self.actions = []

    def lock(self):
        self.actions.append("lock")

    def shutdown(self):
        self.actions.append("shutdown")


def log(home, line):
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    with open(home / "enforce.log", "a", encoding="utf-8") as f:
        f.write(f"{store.now().isoformat(timespec='seconds')} {line}\n")


def log_error(home, text):
    """Append a crash report to <home>/error.log. pythonw has no console, so errors would otherwise vanish."""
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    with open(home / "error.log", "a", encoding="utf-8") as f:
        f.write(f"--- {store.now().isoformat(timespec='seconds')}\n{text.rstrip()}\n")


def perform(home, action, os_):
    log(home, f"{'DRY-RUN ' if os_.dry_run else ''}{action}")
    (os_.shutdown if action == "shutdown" else os_.lock)()


class _WTSINFOW(ctypes.Structure):
    _fields_ = [("State", ctypes.c_int)] + [(n, ctypes.c_uint32) for n in (
                    "SessionId", "IncomingBytes", "OutgoingBytes", "IncomingFrames", "OutgoingFrames",
                    "IncomingCompressedBytes", "OutgoingCompressedBytes")] + [
                ("WinStationName", ctypes.c_wchar * 32), ("Domain", ctypes.c_wchar * 17), ("UserName", ctypes.c_wchar * 21),
                ("ConnectTime", ctypes.c_longlong), ("DisconnectTime", ctypes.c_longlong),
                ("LastInputTime", ctypes.c_longlong), ("LogonTime", ctypes.c_longlong), ("CurrentTime", ctypes.c_longlong)]


def logon_time():
    """When the current Windows logon began (aware datetime), or None if Windows won't say.

    A shutdown, restart or sign-out always means a new logon; lock/unlock and sleep don't.
    Rejected: boot time from GetTickCount64, because Fast Startup keeps the kernel's uptime across shutdowns.
    """
    buf, size = ctypes.c_void_p(), ctypes.c_uint32()
    wts = ctypes.windll.wtsapi32
    if not wts.WTSQuerySessionInformationW(None, ctypes.c_uint32(0xFFFFFFFF), 24, ctypes.byref(buf), ctypes.byref(size)):
        return None
    try:
        filetime = ctypes.cast(buf, ctypes.POINTER(_WTSINFOW)).contents.LogonTime
    finally:
        wts.WTSFreeMemory(buf)
    if filetime <= 0:
        return None
    return (datetime(1601, 1, 1, tzinfo=timezone.utc) + timedelta(microseconds=filetime // 10)).astimezone()


def enforce_if_due(home, os_, at=None, session_id=None, logon=None):
    """Run the end action if the stored session is due. Returns what happened.

    A session that began before the current Windows logon is dropped without any action
    ("interrupted"): the laptop was turned off or signed out mid-session. `logon` defaults to logon_time().
    """
    at = at or store.now()
    try:
        state = store.load(home)
    except store.StateError:
        perform(home, "lock", os_)  # fail closed: unreadable state never means "free time"
        return "corrupt-locked"
    session = state["session"]
    if not session:
        return "no-session"
    if store.started_before(session, logon or logon_time()):
        store.interrupt(state, at)
        store.save(home, state)
        return "interrupted"
    if session_id and session_id != session["id"]:
        return "stale"
    if not store.is_due(session, at):
        return "not-due"
    action = session["end_action"]
    store.mark_ended(state, at)
    store.save(home, state)  # save first: shutdown may kill this process
    perform(home, action, os_)
    return "enforced"


# ---- Task Scheduler --------------------------------------------------------

def task_folder(home):
    """'Cutoff' for the real install; a per-home name for worktrees/tests so they never collide."""
    home = Path(home).resolve()
    if str(home).lower() == str(store.real_home().resolve()).lower():
        return "Cutoff"
    return "Cutoff-" + hashlib.sha1(str(home).lower().encode()).hexdigest()[:8]


def pythonw():
    exe = Path(sys.executable)
    w = exe.with_name("pythonw.exe")
    return str(w if w.exists() else exe)


def user_id():
    return f"{os.environ.get('USERDOMAIN', '')}\\{getpass.getuser()}".lstrip("\\")


def cli_args(command, home, dry_run, *extra):
    args = ["-m", "cutoff", command, "--home", f'"{home}"', *extra]
    if dry_run:
        args.append("--dry-run")
    return " ".join(args)


def task_xml(triggers, arguments, description):
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>{escape(description)}</Description></RegistrationInfo>
  <Triggers>{triggers}</Triggers>
  <Principals><Principal id="Author"><UserId>{escape(user_id())}</UserId><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RestartOnFailure><Interval>PT1M</Interval><Count>3</Count></RestartOnFailure>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author"><Exec>
    <Command>{escape(pythonw())}</Command>
    <Arguments>{escape(arguments)}</Arguments>
    <WorkingDirectory>{escape(str(REPO))}</WorkingDirectory>
  </Exec></Actions>
</Task>"""


def register(home, name, xml, run=subprocess.run):
    path = Path(home) / f"task-{name}.xml"
    Path(home).mkdir(parents=True, exist_ok=True)
    path.write_text(xml, encoding="utf-16")
    try:
        result = run(["schtasks", "/Create", "/TN", f"{task_folder(home)}\\{name}", "/XML", str(path), "/F"],
                     capture_output=True, text=True, creationflags=NO_WINDOW)
    finally:
        path.unlink(missing_ok=True)
    if result.returncode != 0:
        raise RuntimeError(f"schtasks failed: {result.stderr.strip() or result.stdout.strip()}")


def unregister(home, name, run=subprocess.run):
    run(["schtasks", "/Delete", "/TN", f"{task_folder(home)}\\{name}", "/F"],
        capture_output=True, text=True, creationflags=NO_WINDOW)


def schedule_end(home, session, dry_run, run=subprocess.run):
    """One-shot task at the session's enforce time (end + notice). Replaces any previous one (one name, /F)."""
    start = store.enforce_at(session).astimezone().strftime("%Y-%m-%dT%H:%M:%S")  # local time, no offset
    trigger = f"<TimeTrigger><StartBoundary>{start}</StartBoundary><Enabled>true</Enabled></TimeTrigger>"
    args = cli_args("enforce", home, dry_run, "--session", session["id"])
    register(home, "End", task_xml(trigger, args, "Cutoff: end the current session"), run)
