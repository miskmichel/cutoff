import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cutoff import store

T0 = datetime(2026, 11, 20, 16, 0, 0, tzinfo=timezone(timedelta(hours=-3)))  # inside the open window


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_file_gives_defaults(self):
        state = store.load(self.home)
        self.assertEqual(state["settings"]["end_action"], "lock")
        self.assertIsNone(state["session"])

    def test_save_load_roundtrip_and_no_temp_left(self):
        state = store.default_state()
        store.start_session(state, 15, T0)
        store.save(self.home, state)
        self.assertEqual(store.load(self.home), state)
        self.assertEqual([p.name for p in self.home.iterdir()], ["state.json"])

    def test_corrupt_file_raises_and_reset_moves_it_aside(self):
        store.state_path(self.home).write_text("{nope", encoding="utf-8")
        with self.assertRaises(store.StateError):
            store.load(self.home)
        state = store.reset_corrupt(self.home)
        self.assertIsNone(state["session"])
        self.assertTrue(any(p.name.startswith("state.corrupt-") for p in self.home.iterdir()))

    def test_missing_settings_keys_filled_from_defaults(self):
        store.state_path(self.home).write_text(json.dumps({"version": 1, "settings": {"end_action": "shutdown"}}))
        state = store.load(self.home)
        self.assertEqual(state["settings"]["end_action"], "shutdown")
        self.assertEqual(state["settings"]["max_minutes"], 60)

    def test_start_session_sets_deadline(self):
        state = store.default_state()
        s = store.start_session(state, 15, T0)
        self.assertEqual(store.ends_at(s), T0 + timedelta(minutes=15))
        self.assertEqual(store.remaining(s, T0 + timedelta(minutes=5)), 600)
        self.assertFalse(store.is_due(s, T0 + timedelta(minutes=15)))               # time's up, notice starts
        self.assertTrue(store.is_due(s, T0 + timedelta(minutes=15, seconds=30)))    # notice over

    def test_start_session_limits(self):
        state = store.default_state()
        for bad in (0, 61, "15", 1.5):
            with self.assertRaises(store.RuleError):
                store.start_session(state, bad, T0)

    def test_no_second_session_while_running(self):
        state = store.default_state()
        store.start_session(state, 15, T0)
        with self.assertRaises(store.RuleError):
            store.start_session(state, 10, T0)
        with self.assertRaises(store.RuleError):
            store.begin_choosing(state, T0)

    def test_choosing_is_due_after_grace(self):
        state = store.default_state()
        s = store.begin_choosing(state, T0)
        self.assertFalse(store.is_due(s, T0 + timedelta(seconds=store.CHOOSE_SECONDS - 1)))
        self.assertTrue(store.is_due(s, T0 + timedelta(seconds=store.CHOOSE_SECONDS)))

    def test_start_replaces_choosing(self):
        state = store.default_state()
        c = store.begin_choosing(state, T0)
        s = store.start_session(state, 10, T0)
        self.assertNotEqual(c["id"], s["id"])
        self.assertEqual(s["status"], "running")

    def test_end_action_copied_at_start(self):
        state = store.default_state()
        state["settings"]["end_action"] = "shutdown"
        s = store.start_session(state, 10, T0)
        self.assertEqual(s["end_action"], "shutdown")

    def test_mark_ended_records_history_only_for_running(self):
        state = store.default_state()
        store.begin_choosing(state, T0)
        store.mark_ended(state, T0)
        self.assertEqual(state["history"], [])
        store.start_session(state, 10, T0)
        store.mark_ended(state, T0 + timedelta(minutes=10))
        self.assertIsNone(state["session"])
        self.assertEqual(state["history"][0]["status"], "ended")

    def test_settings_locked_while_running(self):
        state = store.default_state()
        store.start_session(state, 10, T0)
        with self.assertRaises(store.RuleError):
            store.update_settings(state, {"end_action": "shutdown"})

    def test_settings_change_updates_choosing_session(self):
        state = store.default_state()
        s = store.begin_choosing(state, T0)
        store.update_settings(state, {"end_action": "shutdown"})
        self.assertEqual(s["end_action"], "shutdown")

    def test_settings_validation(self):
        state = store.default_state()
        for bad in ({"end_action": "sleep"}, {"max_minutes": 0}, {"notice_seconds": 4}, {"notice_seconds": 301},
                    {"presets_min": []}, {"presets_min": [90]}, {"presets_min": [1, 2, 3, 4, 5, 6, 7]}):
            with self.assertRaises(store.RuleError, msg=bad):
                store.update_settings(state, bad)
        self.assertEqual(state["settings"], store.DEFAULT_SETTINGS)


class RoutineTest(unittest.TestCase):
    """Open 16:00-19:00; blocked 19:00 to 16:00 the next day."""
    def at(self, hh, mm, ss=0):
        return T0.replace(hour=hh, minute=mm, second=ss)

    def test_boundaries(self):
        self.assertTrue(store.is_blocked(self.at(0, 0)))           # night
        self.assertTrue(store.is_blocked(self.at(9, 0)))           # morning
        self.assertTrue(store.is_blocked(self.at(13, 0)))          # early afternoon is blocked too (since 2026-12-08)
        self.assertTrue(store.is_blocked(self.at(15, 59, 59)))
        self.assertFalse(store.is_blocked(self.at(16, 0)))         # opens at 16:00
        self.assertFalse(store.is_blocked(self.at(18, 58, 59)))
        self.assertTrue(store.is_blocked(self.at(18, 59)))         # under a minute before 19:00 counts
        self.assertTrue(store.is_blocked(self.at(19, 0)))
        self.assertTrue(store.is_blocked(self.at(23, 59, 59)))

    def test_no_sessions_in_the_morning(self):
        with self.assertRaises(store.RuleError):
            store.start_session(store.default_state(), 5, self.at(9, 0))
        self.assertEqual(store.max_minutes_now(store.default_state(), self.at(15, 30)), 0)

    def test_cap_until_19(self):
        state = store.default_state()
        self.assertEqual(store.max_minutes_now(state, self.at(16, 0)), 60)
        self.assertEqual(store.max_minutes_now(state, self.at(18, 50)), 10)
        self.assertEqual(store.max_minutes_now(state, self.at(18, 50, 30)), 9)   # whole minutes only
        self.assertEqual(store.max_minutes_now(state, self.at(19, 30)), 0)

    def test_screen_times_come_from_the_constants(self):
        self.assertEqual(store.hm(store.OPEN_FROM), "16:00")
        self.assertEqual(store.hm(store.OPEN_UNTIL), "19:00")

    def test_session_capped_and_ends_at_19(self):
        state = store.default_state()
        with self.assertRaises(store.RuleError) as e:
            store.start_session(state, 15, self.at(18, 50))
        self.assertIn("until 19:00 the longest is 10 min", str(e.exception))
        s = store.start_session(state, 10, self.at(18, 50))
        self.assertEqual(store.ends_at(s), self.at(19, 0))

    def test_no_sessions_in_the_evening(self):
        with self.assertRaises(store.RuleError):
            store.start_session(store.default_state(), 5, self.at(20, 0))

    def test_legacy_evening_status_still_enforces(self):
        s = {"status": "evening", "ends_at": self.at(20, 0).isoformat(), "started_at": self.at(20, 0).isoformat()}
        self.assertTrue(store.is_due(s, self.at(20, 0, 1)))

    def test_blocked_session_is_due_after_30s_and_not_history(self):
        state = store.default_state()
        state["settings"]["end_action"] = "shutdown"
        s = store.begin_blocked(state, self.at(20, 0))
        self.assertEqual((s["status"], s["end_action"]), ("blocked", "shutdown"))
        self.assertFalse(store.is_due(s, self.at(20, 0, 29)))
        self.assertTrue(store.is_due(s, self.at(20, 0, 30)))
        store.mark_ended(state, self.at(20, 0, 30))
        self.assertEqual(state["history"], [])


class NoticeAndInterruptTest(unittest.TestCase):
    def test_legacy_warn_seconds_dropped_on_load(self):
        with tempfile.TemporaryDirectory() as d:
            store.state_path(d).write_text(json.dumps({"version": 1, "settings": {"warn_seconds": 60}}))
            settings = store.load(d)["settings"]
            self.assertNotIn("warn_seconds", settings)
            self.assertEqual(settings["notice_seconds"], 30)

    def test_running_session_gets_notice_before_enforcement(self):
        state = store.default_state()
        s = store.start_session(state, 15, T0)
        self.assertEqual(s["notice_seconds"], 30)
        self.assertEqual(store.enforce_at(s), T0 + timedelta(minutes=15, seconds=30))
        self.assertEqual(store.remaining(s, T0 + timedelta(minutes=15, seconds=10)), -10)  # in the notice
        self.assertFalse(store.is_due(s, T0 + timedelta(minutes=15, seconds=29)))
        self.assertTrue(store.is_due(s, T0 + timedelta(minutes=15, seconds=30)))

    def test_prompt_grace_has_no_notice(self):
        state = store.default_state()
        c = store.begin_choosing(state, T0)
        self.assertEqual(store.enforce_at(c), store.ends_at(c))

    def test_sessions_without_notice_field_still_work(self):
        s = {"status": "running", "ends_at": T0.isoformat(), "started_at": T0.isoformat()}
        self.assertEqual(store.enforce_at(s), T0)

    def test_started_before(self):
        s = store.start_session(store.default_state(), 15, T0)
        self.assertTrue(store.started_before(s, T0 + timedelta(seconds=1)))
        self.assertFalse(store.started_before(s, T0))
        self.assertFalse(store.started_before(s, None))
        self.assertFalse(store.started_before(None, T0))

    def test_interrupt_records_history_without_ending(self):
        state = store.default_state()
        store.start_session(state, 15, T0)
        store.interrupt(state, T0 + timedelta(minutes=3))
        self.assertIsNone(state["session"])
        self.assertEqual(state["history"][-1]["status"], "interrupted")


if __name__ == "__main__":
    unittest.main()
