"""Command line: python -m cutoff {ui,enforce,status,install,uninstall} [--home DIR] [--dry-run]"""
import argparse
import json
import sys

from . import enforcer, install, store


def main(argv=None):
    p = argparse.ArgumentParser(prog="cutoff")
    p.add_argument("command", choices=["ui", "enforce", "status", "install", "uninstall"])
    p.add_argument("--home", help="data dir (default %%LOCALAPPDATA%%\\Cutoff or CUTOFF_HOME)")
    p.add_argument("--dry-run", action="store_true", help="log the end action instead of doing it")
    p.add_argument("--session", help="enforce: only act if this is still the current session")
    a = p.parse_args(argv)
    home = a.home or store.default_home()
    os_ = enforcer.DryRunOS() if a.dry_run else enforcer.RealOS()

    if a.command == "ui":
        from . import ui  # tkinter only where needed
        return ui.run(home, os_)
    if a.command == "enforce":
        result = enforcer.enforce_if_due(home, os_, session_id=a.session)
        enforcer.log(home, f"enforce {a.session or '-'}: {result}")
        print(result)
        return 0
    if a.command == "status":
        print(json.dumps(store.load(home), indent=2))
        return 0
    if a.command == "install":
        print("registered", install.install(home, a.dry_run))
        return 0
    install.uninstall(home)
    print("removed tasks in", enforcer.task_folder(home))
    return 0


if __name__ == "__main__":
    sys.exit(main())
