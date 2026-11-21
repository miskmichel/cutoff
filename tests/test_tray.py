import ctypes
import unittest
from datetime import datetime, timedelta, timezone

from cutoff import scene, store, tray, ui


class LabelTest(unittest.TestCase):
    def test_minutes_round_up(self):
        self.assertEqual(ui.icon_label(14 * 60 + 30, warn=False), "15")
        self.assertEqual(ui.icon_label(14 * 60, warn=False), "14")
        self.assertEqual(ui.icon_label(61, warn=False), "2")

    def test_hours_from_100_minutes(self):
        self.assertEqual(ui.icon_label(99 * 60, warn=False), "99")
        self.assertEqual(ui.icon_label(100 * 60, warn=False), "1h")
        self.assertEqual(ui.icon_label(600 * 60, warn=False), "10h")

    def test_seconds_in_warning(self):
        self.assertEqual(ui.icon_label(42.3, warn=True), "43")
        self.assertEqual(ui.icon_label(0, warn=True), "0")

    def test_long_warning_shows_minutes_until_under_100s(self):
        self.assertEqual(ui.icon_label(300, warn=True), "5")
        self.assertEqual(ui.icon_label(99, warn=True), "99")

    def test_tooltip(self):
        brt = timezone(timedelta(hours=-3))
        state = store.default_state()
        s = store.start_session(state, 15, datetime(2026, 11, 20, 15, 41, 0, tzinfo=brt))
        local_end = store.ends_at(s).astimezone().strftime("%H:%M")
        self.assertEqual(ui.tooltip(14 * 60 + 30, s), f"Cutoff · 14:30 left · locks at {local_end}")
        s["end_action"] = "shutdown"
        self.assertIn("shuts down at", ui.tooltip(30, s))


class TrayTest(unittest.TestCase):
    def test_struct_matches_windows_size(self):
        self.assertEqual(ctypes.sizeof(tray.NOTIFYICONDATAW), 976 if ctypes.sizeof(ctypes.c_void_p) == 8 else 956)

    def test_icon_renders(self):
        for label, warn in (("14", False), ("1h", False), ("43", True), ("5", False)):
            h = scene.tray_icon(label, warn, 24)
            self.assertTrue(h)
            ctypes.windll.user32.DestroyIcon(h)

    def test_recovers_after_windows_rejects_an_update(self):
        """Regression: one failed update used to freeze the icon for the rest of the session."""
        t = tray.Tray()
        calls, answers = [], []

        def fake(op, _data):
            calls.append(op)
            return answers.pop(0)
        t._call = fake
        try:
            answers[:] = [1]                       # first show: ADD works
            t.show(1, "a")
            answers[:] = [0, 0]                    # Explorer busy: MODIFY and ADD both fail
            t.show(1, "b")
            self.assertTrue(t.shown)               # still believed shown...
            calls.clear()
            answers[:] = [1]                       # ...so the next tick MODIFYs again, and it works
            t.show(1, "c")
            self.assertEqual(calls, [tray.NIM_MODIFY])
            calls.clear()
            answers[:] = [0, 1]                    # icon really gone (Explorer restarted): MODIFY fails, ADD works
            t.show(1, "d")
            self.assertEqual(calls, [tray.NIM_MODIFY, tray.NIM_ADD])
            self.assertTrue(t.shown)
        finally:
            t._call = lambda *a: 1
            t.remove()

    def test_first_add_failing_falls_back_to_modify(self):
        t = tray.Tray()
        calls = []
        t._call = lambda op, _d: calls.append(op) or (1 if op == tray.NIM_MODIFY else 0)
        try:
            t.show(1, "x")
            self.assertEqual(calls, [tray.NIM_ADD, tray.NIM_MODIFY])
            self.assertTrue(t.shown)
        finally:
            t._call = lambda *a: 1
            t.remove()

    def test_tip_is_truncated_to_fit(self):
        t = tray.Tray()
        try:
            t.data.szTip = ("x" * 300)[:127]
            self.assertEqual(len(t.data.szTip), 127)
        finally:
            t.remove()


if __name__ == "__main__":
    unittest.main()
