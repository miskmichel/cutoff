import ctypes
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from cutoff import enforcer, install, store

NS = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}


class FakeRun:
    def __init__(self, returncode=0):
        self.calls, self.xml, self.returncode = [], [], returncode

    def __call__(self, args, **kw):
        self.calls.append(args)
        if "/XML" in args:
            self.xml.append(Path(args[args.index("/XML") + 1]).read_text(encoding="utf-16"))
        return SimpleNamespace(returncode=self.returncode, stdout="", stderr="boom")


LONG_AGO = datetime(2000, 1, 1, tzinfo=timezone.utc)


class EnforceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.os = enforcer.DryRunOS()
        # Tests mustn't depend on when this laptop logged on: pretend it was long ago.
        patcher = mock.patch.object(enforcer, "logon_time", return_value=LONG_AGO)
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def running(self, minutes=10, action="lock"):
        """A running session whose time AND notice are both over."""
        state = store.default_state()
        state["settings"]["end_action"] = action
        back = timedelta(minutes=minutes, seconds=state["settings"]["notice_seconds"] + 1)
        s = store.start_session(state, minutes, store.now() - back)
        store.save(self.home, state)
        return s

    def test_not_due_during_notice(self):
        state = store.default_state()
        store.start_session(state, 10, store.now() - timedelta(minutes=10, seconds=5))  # 5 s into the notice
        store.save(self.home, state)
        self.assertEqual(enforcer.enforce_if_due(self.home, self.os), "not-due")
        self.assertEqual(self.os.actions, [])

    def test_session_from_before_logon_is_interrupted_not_enforced(self):
        s = self.running(action="shutdown")  # overdue, like a session left running when the laptop was turned off
        logon = store.now() - timedelta(seconds=30)
        self.assertEqual(enforcer.enforce_if_due(self.home, self.os, session_id=s["id"], logon=logon), "interrupted")
        self.assertEqual(self.os.actions, [])
        state = store.load(self.home)
        self.assertIsNone(state["session"])
        self.assertEqual(state["history"][-1]["status"], "interrupted")

    def test_choosing_from_before_logon_is_dropped(self):
        state = store.default_state()
        store.begin_choosing(state, store.now() - timedelta(minutes=10))
        store.save(self.home, state)
        result = enforcer.enforce_if_due(self.home, self.os, logon=store.now() - timedelta(minutes=1))
        self.assertEqual(result, "interrupted")
        self.assertEqual(self.os.actions, [])
        self.assertEqual(store.load(self.home)["history"], [])

    def test_due_session_is_enforced_once(self):
        s = self.running()
        self.assertEqual(enforcer.enforce_if_due(self.home, self.os, session_id=s["id"]), "enforced")
        self.assertEqual(self.os.actions, ["lock"])
        self.assertIsNone(store.load(self.home)["session"])
        self.assertEqual(enforcer.enforce_if_due(self.home, self.os, session_id=s["id"]), "no-session")
        self.assertEqual(self.os.actions, ["lock"])

    def test_shutdown_action(self):
        self.running(action="shutdown")
        enforcer.enforce_if_due(self.home, self.os)
        self.assertEqual(self.os.actions, ["shutdown"])

    def test_not_due(self):
        state = store.default_state()
        store.start_session(state, 10, store.now())
        store.save(self.home, state)
        self.assertEqual(enforcer.enforce_if_due(self.home, self.os), "not-due")
        self.assertEqual(self.os.actions, [])

    def test_stale_task_does_nothing(self):
        self.running()
        self.assertEqual(enforcer.enforce_if_due(self.home, self.os, session_id="old"), "stale")
        self.assertEqual(self.os.actions, [])

    def test_corrupt_state_fails_closed(self):
        store.state_path(self.home).write_text("garbage")
        self.assertEqual(enforcer.enforce_if_due(self.home, self.os), "corrupt-locked")
        self.assertEqual(self.os.actions, ["lock"])

    def test_choosing_grace_expired_locks(self):
        state = store.default_state()
        store.begin_choosing(state, store.now() - timedelta(seconds=store.CHOOSE_SECONDS + 1))
        store.save(self.home, state)
        self.assertEqual(enforcer.enforce_if_due(self.home, self.os), "enforced")
        self.assertEqual(self.os.actions, ["lock"])

    def test_log_written(self):
        self.running()
        enforcer.enforce_if_due(self.home, self.os)
        self.assertIn("DRY-RUN lock", (self.home / "enforce.log").read_text())


class LogonTimeTest(unittest.TestCase):
    def test_real_logon_time_is_after_boot_and_before_now(self):
        logon = enforcer.logon_time()
        self.assertIsNotNone(logon)
        self.assertIsNotNone(logon.tzinfo)
        boot = datetime.now().astimezone() - timedelta(milliseconds=ctypes.windll.kernel32.GetTickCount64())
        self.assertLess(logon, store.now())
        self.assertGreater(logon, boot - timedelta(minutes=1))


class TaskTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_real_home_uses_real_task_folder_outside_appdata(self):
        self.assertEqual(enforcer.task_folder(store.real_home()), "Cutoff")
        self.assertNotIn("appdata", str(store.real_home()).lower())  # Store Python redirects AppData writes

    def test_test_homes_never_use_the_real_task_folder(self):
        self.assertNotEqual(enforcer.task_folder(self.home), "Cutoff")
        self.assertTrue(enforcer.task_folder(self.home).startswith("Cutoff-"))

    def test_schedule_end_xml(self):
        state = store.default_state()
        s = store.start_session(state, 15, store.now())
        run = FakeRun()
        enforcer.schedule_end(self.home, s, dry_run=True, run=run)
        args = run.calls[0]
        self.assertEqual(args[:3], ["schtasks", "/Create", "/TN"])
        self.assertEqual(args[3], enforcer.task_folder(self.home) + "\\End")
        root = ET.fromstring(run.xml[0].split("?>", 1)[1])
        start = root.find("t:Triggers/t:TimeTrigger/t:StartBoundary", NS).text
        # The task fires after the notice, not at the end of the chosen time.
        self.assertEqual(start, store.enforce_at(s).astimezone().strftime("%Y-%m-%dT%H:%M:%S"))
        self.assertEqual(store.enforce_at(s) - store.ends_at(s), timedelta(seconds=30))
        self.assertEqual(root.find("t:Settings/t:DisallowStartIfOnBatteries", NS).text, "false")
        self.assertEqual(root.find("t:Settings/t:StartWhenAvailable", NS).text, "true")
        arguments = root.find("t:Actions/t:Exec/t:Arguments", NS).text
        self.assertIn(f"enforce --home \"{self.home}\" --session {s['id']} --dry-run", arguments)
        self.assertEqual([p.name for p in self.home.iterdir()], [])  # temp xml removed

    def test_schedule_failure_raises(self):
        s = store.start_session(store.default_state(), 15, store.now())
        with self.assertRaises(RuntimeError):
            enforcer.schedule_end(self.home, s, dry_run=True, run=FakeRun(returncode=1))

    def test_install_registers_logon_and_unlock(self):
        run = FakeRun()
        install.install(self.home, dry_run=False, run=run)
        root = ET.fromstring(run.xml[0].split("?>", 1)[1])
        self.assertIsNotNone(root.find("t:Triggers/t:LogonTrigger", NS))
        self.assertEqual(root.find("t:Triggers/t:SessionStateChangeTrigger/t:StateChange", NS).text, "SessionUnlock")
        self.assertNotIn("--dry-run", root.find("t:Actions/t:Exec/t:Arguments", NS).text)

    def test_uninstall_deletes_both_tasks(self):
        run = FakeRun()
        install.uninstall(self.home, run=run)
        names = [c[3] for c in run.calls]
        folder = enforcer.task_folder(self.home)
        self.assertEqual(names, [folder + "\\Launch", folder + "\\End"])


if __name__ == "__main__":
    unittest.main()
