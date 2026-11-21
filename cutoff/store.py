"""State file: the single source of truth (architecture §2)."""
import json
import os
import tempfile
import uuid
from datetime import datetime, timedelta
from pathlib import Path

VERSION = 1
CHOOSE_SECONDS = 120  # time allowed on the limit prompt before it locks anyway
# Evening routine, hard-coded at the human's request (2026-11-21); changed only when they ask, never a setting.
EVENING_START = (19, 0)   # from 19:00 to midnight the laptop can't be used
EVENING_SECONDS = 30      # the "See you tomorrow" screen before the end action
END_ACTIONS = ("lock", "shutdown")

DEFAULT_SETTINGS = {
    "end_action": "lock",
    "presets_min": [10, 15, 25],
    "max_minutes": 60,
    "notice_seconds": 30,  # after time is up: seconds to save work before the end action
}
LEGACY_SETTINGS = ("warn_seconds",)  # replaced by notice_seconds (2026-11-21); dropped on load


class StateError(Exception):
    """state.json exists but can't be read or parsed."""


class RuleError(ValueError):
    """A request that the rules (§2) don't allow."""


def default_state():
    return {"version": VERSION, "settings": dict(DEFAULT_SETTINGS), "session": None, "history": []}


def real_home():
    """The production data dir. Not under AppData: Microsoft Store Python silently redirects AppData
    writes into its package folder, where schtasks and other programs can't see them."""
    return Path.home() / ".cutoff"


def default_home():
    env = os.environ.get("CUTOFF_HOME")
    return Path(env) if env else real_home()


def state_path(home):
    return Path(home) / "state.json"


def now():
    return datetime.now().astimezone()


def load(home):
    path = state_path(home)
    if not path.exists():
        return default_state()
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        settings = dict(DEFAULT_SETTINGS)
        settings.update(state.get("settings") or {})
        for key in LEGACY_SETTINGS:
            settings.pop(key, None)
        state["settings"] = settings
        state.setdefault("session", None)
        state.setdefault("history", [])
        return state
    except (OSError, ValueError, AttributeError) as exc:
        raise StateError(str(exc)) from exc


def save(home, state):
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=home, prefix="state.", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)
    os.replace(tmp, state_path(home))


def reset_corrupt(home):
    """Move an unreadable state.json aside and return a fresh state."""
    path = state_path(home)
    if path.exists():
        os.replace(path, path.with_name(f"state.corrupt-{now():%Y%m%d-%H%M%S}.json"))
    return default_state()


def _session(status, minutes, start, seconds, end_action, notice_seconds=0):
    return {
        "id": uuid.uuid4().hex,
        "status": status,
        "minutes": minutes,
        "started_at": start.isoformat(timespec="seconds"),
        "ends_at": (start + timedelta(seconds=seconds)).isoformat(timespec="seconds"),
        "end_action": end_action,
        "notice_seconds": notice_seconds,
    }


def evening_start(at):
    """Today's 19:00 (in `at`'s timezone)."""
    return at.replace(hour=EVENING_START[0], minute=EVENING_START[1], second=0, microsecond=0)


def is_evening(at):
    """True from one minute before 19:00 until midnight: no new session can start then."""
    return at >= evening_start(at) - timedelta(minutes=1)


def max_minutes_now(state, at):
    """Longest session allowed if started at `at`: the setting, capped so it ends by 19:00 (0 in the evening)."""
    if is_evening(at):
        return 0
    return min(state["settings"]["max_minutes"], int((evening_start(at) - at).total_seconds() // 60))


def begin_evening(state, at):
    """Evening (19:00-24:00): no choice, just EVENING_SECONDS of "See you tomorrow", then the end action."""
    if state["session"] and state["session"]["status"] == "running":
        raise RuleError("a session is already running")
    state["session"] = _session("evening", 0, at, EVENING_SECONDS, state["settings"]["end_action"])
    return state["session"]


def begin_choosing(state, at):
    """The limit prompt is showing: lock at `at + CHOOSE_SECONDS` unless a limit is picked."""
    if state["session"] and state["session"]["status"] == "running":
        raise RuleError("a session is already running")
    state["session"] = _session("choosing", 0, at, CHOOSE_SECONDS, state["settings"]["end_action"])
    return state["session"]


def start_session(state, minutes, at):
    session = state["session"]
    if session and session["status"] == "running":
        raise RuleError("a session is already running")
    if is_evening(at):
        raise RuleError("it's after 19:00: no more sessions today")
    cap = max_minutes_now(state, at)
    if not isinstance(minutes, int) or not 1 <= minutes <= cap:
        if cap < state["settings"]["max_minutes"]:
            raise RuleError(f"until 19:00 the longest is {cap} min")
        raise RuleError(f"minutes must be 1-{cap}")
    settings = state["settings"]
    state["session"] = _session("running", minutes, at, minutes * 60, settings["end_action"], settings["notice_seconds"])
    return state["session"]


def ends_at(session):
    """When the chosen time is up (the notice starts here for running sessions)."""
    return datetime.fromisoformat(session["ends_at"])


def enforce_at(session):
    """When the end action runs: ends_at plus the session's notice (0 for the prompt's grace deadline)."""
    return ends_at(session) + timedelta(seconds=session.get("notice_seconds", 0))


def remaining(session, at):
    """Seconds until ends_at; negative during the notice."""
    return (ends_at(session) - at).total_seconds()


def is_due(session, at):
    return bool(session) and session["status"] in ("choosing", "running", "evening") and at >= enforce_at(session)


def started_before(session, moment):
    """True if the session began before `moment` (e.g. before the current Windows logon)."""
    return bool(session) and moment is not None and datetime.fromisoformat(session["started_at"]) < moment


HEARTBEAT_SECONDS = 60


def touch(home, session_id, at):
    """Record that the running session is still in use ("last_seen"), so an early shutdown has a real end time.

    Skipped near the end (from 5 s before ends_at on): the enforcer may be saving the ended state, and a late
    heartbeat could write the session back. Returns True if written.
    """
    try:
        state = load(home)
    except StateError:
        return False
    session = state["session"]
    if not session or session["id"] != session_id or session["status"] != "running":
        return False
    if at >= ends_at(session) - timedelta(seconds=5):
        return False
    session["last_seen"] = at.isoformat(timespec="seconds")
    save(home, state)
    return True


def _close(state, at, status):
    session = state["session"]
    if session and session["status"] == "running":
        state["history"].append({**session, "status": status, "ended_at": at.isoformat(timespec="seconds")})
    state["session"] = None


def mark_ended(state, at):
    """The end action ran."""
    _close(state, at, "ended")


def interrupt(state, at):
    """The laptop was shut down / restarted / signed out mid-session: drop it, no end action."""
    _close(state, at, "interrupted")


def update_settings(state, changes):
    session = state["session"]
    if session and session["status"] == "running":
        raise RuleError("settings are locked while a session is running")
    new = {**state["settings"], **changes}
    if new["end_action"] not in END_ACTIONS:
        raise RuleError("end_action must be lock or shutdown")
    if not isinstance(new["max_minutes"], int) or not 1 <= new["max_minutes"] <= 600:
        raise RuleError("max minutes must be 1-600")
    if not isinstance(new["notice_seconds"], int) or not 5 <= new["notice_seconds"] <= 300:
        raise RuleError("time to save must be 5-300 seconds")
    presets = new["presets_min"]
    if not presets or len(presets) > 6 or any(not isinstance(p, int) or not 1 <= p <= new["max_minutes"] for p in presets):
        raise RuleError(f"presets: 1-6 numbers, each 1-{new['max_minutes']}")
    state["settings"] = new
    if session:  # a choosing session follows the new end action
        session["end_action"] = new["end_action"]
    return new
