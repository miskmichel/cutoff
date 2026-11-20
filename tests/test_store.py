import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cutoff import store

T0 = datetime(2026, 11, 20, 15, 0, 0, tzinfo=timezone(timedelta(hours=-3)))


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
        self.assertFalse(store.is_due(s, T0 + timedelta(minutes=14, seconds=59)))
        self.assertTrue(store.is_due(s, T0 + timedelta(minutes=15)))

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
        for bad in ({"end_action": "sleep"}, {"max_minutes": 0}, {"warn_seconds": -1},
                    {"presets_min": []}, {"presets_min": [90]}, {"presets_min": [1, 2, 3, 4, 5, 6, 7]}):
            with self.assertRaises(store.RuleError, msg=bad):
                store.update_settings(state, bad)
        self.assertEqual(state["settings"], store.DEFAULT_SETTINGS)


if __name__ == "__main__":
    unittest.main()
