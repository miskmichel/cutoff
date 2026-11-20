"""Register/remove the tasks that launch Cutoff at logon and unlock (architecture §4)."""
import subprocess
from xml.sax.saxutils import escape

from . import enforcer


def launch_triggers():
    uid = escape(enforcer.user_id())
    return (f"<LogonTrigger><Enabled>true</Enabled><UserId>{uid}</UserId></LogonTrigger>"
            f"<SessionStateChangeTrigger><Enabled>true</Enabled><StateChange>SessionUnlock</StateChange>"
            f"<UserId>{uid}</UserId></SessionStateChangeTrigger>")


def install(home, dry_run, run=subprocess.run):
    args = enforcer.cli_args("ui", home, dry_run)
    xml = enforcer.task_xml(launch_triggers(), args, "Cutoff: ask for a time limit at logon and unlock")
    enforcer.register(home, "Launch", xml, run)
    return f"{enforcer.task_folder(home)}\\Launch"


def uninstall(home, run=subprocess.run):
    # An empty task folder is left behind; schtasks can't delete folders and it's harmless.
    for name in ("Launch", "End"):
        enforcer.unregister(home, name, run)
