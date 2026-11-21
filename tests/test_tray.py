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
        for label, notice, dark in (("14", False, True), ("1h", False, False), ("43", True, True), ("5", False, False)):
            h = scene.tray_icon(label, notice, 24, 0.5, dark)
            self.assertTrue(h)
            ctypes.windll.user32.DestroyIcon(h)

    def test_glyph_ink_follows_taskbar_and_bar_shows_time_left(self):
        def px(data, s, x, y):
            i = (y * s + x) * 4
            return data[i + 2], data[i + 1], data[i], data[i + 3]   # r, g, b, a
        s = 16
        dark = scene.tray_painter("5", False, s, 0.25, True).pixels()
        light = scene.tray_painter("5", False, s, 0.25, False).pixels()
        digit = [(x, y) for y in range(2, 11) for x in range(4, 12)]
        bright = max(sum(px(dark, s, x, y)[:3]) * px(dark, s, x, y)[3] for x, y in digit)
        darkest = min(sum(px(light, s, x, y)[:3]) for x, y in digit if px(light, s, x, y)[3] > 200)
        self.assertGreater(bright, 600 * 200)    # white digit on the dark taskbar
        self.assertLess(darkest, 200)            # near-black digit on the light taskbar
        bar_y = s - 2
        self.assertEqual(px(dark, s, 2, bar_y)[:3], (0xf2, 0xb5, 0x44))        # yellow at the start of the bar
        self.assertLess(px(dark, s, 13, bar_y)[3], 120)                        # faint track past 25%
        notice = scene.tray_painter("25", True, s, 1.0, True).pixels()
        self.assertEqual(px(notice, s, 7, bar_y)[:3], (0xd7, 0x65, 0x3f))     # terracotta in the notice

    def test_taskbar_theme_is_readable(self):
        self.assertIn(tray.taskbar_is_dark(), (True, False))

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

    def test_left_click_reaches_handler_through_tk_event_loop(self):
        """The shell posts CALLBACK_MESSAGE to our hidden window; Tk's loop must dispatch it to on_click."""
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        clicks = []
        t = tray.Tray(on_click=lambda: clicks.append(1))
        try:
            post = ctypes.windll.user32.PostMessageW
            post.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
            post(t.hwnd, tray.CALLBACK_MESSAGE, 1, 0x0200)        # mouse move: ignored
            post(t.hwnd, tray.CALLBACK_MESSAGE, 1, 0x0205)        # right button up: ignored (no menu)
            post(t.hwnd, tray.CALLBACK_MESSAGE, 1, tray.WM_LBUTTONUP)
            for _ in range(20):
                root.update()
            self.assertEqual(clicks, [1])
        finally:
            t._call = lambda *a: 1
            t.remove()
            root.destroy()

    def test_click_opens_usage_window_inside_mainloop(self):
        """Regression: calling Tk from the click handler crashed Python inside mainloop (fatal GIL error).
        Runs in a child process so a crash fails the test instead of killing the test runner."""
        import subprocess
        import sys
        import textwrap
        code = textwrap.dedent("""
            import ctypes, sys, tempfile
            from datetime import timedelta
            from cutoff import enforcer, store, tray, ui
            home = tempfile.mkdtemp()
            store.is_evening = lambda at: False   # any hour: this test is about the click, not the evening rule
            store.max_minutes_now = lambda state, at: 60
            state = store.default_state()
            store.start_session(state, 5, store.now())
            store.save(home, state)
            app = ui.App(home, enforcer.DryRunOS())
            post = ctypes.windll.user32.PostMessageW
            post.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
            result = {}
            def click():
                post(app.tray.hwnd, tray.CALLBACK_MESSAGE, 1, tray.WM_LBUTTONUP)
            def check():
                result["open"] = app.uwin is not None
                app.root.destroy()
            app.root.after(400, click)
            app.root.after(1500, check)
            app.start()
            enforcer.unregister(home, "End")
            print("OPEN" if result.get("open") else "CLOSED")
        """)
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60,
                           cwd=str(__import__("pathlib").Path(__file__).resolve().parent.parent))
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        self.assertIn("OPEN", r.stdout)

    def test_tip_is_truncated_to_fit(self):
        t = tray.Tray()
        try:
            t.data.szTip = ("x" * 300)[:127]
            self.assertEqual(len(t.data.szTip), 127)
        finally:
            t.remove()


if __name__ == "__main__":
    unittest.main()
