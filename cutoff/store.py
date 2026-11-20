"""State file: the single source of truth (architecture §2)."""
import json
import os
import tempfile
import uuid
from datetime import datetime, timedelta
from pathlib import Path

VERSION = 1
CHOOSE_SECONDS = 120  # time allowed on the limit prompt before it locks anyway
END_ACTIONS = ("lock", "shutdown")

DEFAULT_SETTINGS = {
    "end_action": "lock",
    "presets_min": [10, 15, 25],
    "max_minutes": 60,
    "warn_seconds": 60,
}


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


def _session(status, minutes, start, seconds, end_action):
    return {
        "id": uuid.uuid4().hex,
        "status": status,
        "minutes": minutes,
        "started_at": start.isoformat(timespec="seconds"),
        "ends_at": (start + timedelta(seconds=seconds)).isoformat(timespec="seconds"),
        "end_action": end_action,
    }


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
    if not isinstance(minutes, int) or not 1 <= minutes <= state["settings"]["max_minutes"]:
        raise RuleError(f"minutes must be 1-{state['settings']['max_minutes']}")
    state["session"] = _session("running", minutes, at, minutes * 60, state["settings"]["end_action"])
    return state["session"]


def ends_at(session):
    return datetime.fromisoformat(session["ends_at"])


def remaining(session, at):
    return (ends_at(session) - at).total_seconds()


def is_due(session, at):
    return bool(session) and session["status"] in ("choosing", "running") and at >= ends_at(session)


def mark_ended(state, at):
    session = state["session"]
    if session and session["status"] == "running":
        state["history"].append({**session, "status": "ended", "ended_at": at.isoformat(timespec="seconds")})
    state["session"] = None


def update_settings(state, changes):
    session = state["session"]
    if session and session["status"] == "running":
        raise RuleError("settings are locked while a session is running")
    new = {**state["settings"], **changes}
    if new["end_action"] not in END_ACTIONS:
        raise RuleError("end_action must be lock or shutdown")
    if not isinstance(new["max_minutes"], int) or not 1 <= new["max_minutes"] <= 600:
        raise RuleError("max minutes must be 1-600")
    if not isinstance(new["warn_seconds"], int) or not 0 <= new["warn_seconds"] <= 600:
        raise RuleError("warning must be 0-600 seconds")
    presets = new["presets_min"]
    if not presets or len(presets) > 6 or any(not isinstance(p, int) or not 1 <= p <= new["max_minutes"] for p in presets):
        raise RuleError(f"presets: 1-6 numbers, each 1-{new['max_minutes']}")
    state["settings"] = new
    if session:  # a choosing session follows the new end action
        session["end_action"] = new["end_action"]
    return new
