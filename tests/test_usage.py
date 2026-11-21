import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone

from cutoff import store, usage
from tests import pin_daytime

BRT = timezone(timedelta(hours=-3))
TODAY = date(2026, 11, 21)  # a Saturday


def rec(day, hh, mm, minutes, status="ended", last_seen_after=None):
    start = datetime(day.year, day.month, day.day, hh, mm, tzinfo=BRT)
    h = {"status": status, "minutes": minutes, "started_at": start.isoformat()}
    if last_seen_after is not None:
        h["last_seen"] = (start + timedelta(minutes=last_seen_after)).isoformat()
    return h


class BreaksTest(unittest.TestCase):
    def test_used_minutes_by_how_it_ended(self):
        b = usage.breaks_from([rec(TODAY, 10, 0, 30), rec(TODAY, 12, 0, 30, "interrupted", 7),
                               rec(TODAY, 14, 0, 30, "interrupted"), rec(TODAY, 16, 0, 30, "interrupted", 90)])
        self.assertEqual([(x.used, x.early, x.approx) for x in b],
                         [(30, False, False), (7, True, False), (30, True, True), (30, True, False)])  # capped to plan

    def test_choosing_and_unknown_records_ignored(self):
        self.assertEqual(usage.breaks_from([{"status": "choosing", "minutes": 0, "started_at": "2026-11-21T10:00:00-03:00"}]), [])

    def test_break_across_midnight_is_split(self):
        b = usage.breaks_from([rec(TODAY - timedelta(days=1), 23, 50, 30)])[0]
        parts = usage.split(b)
        self.assertEqual([(d, round(p.start_min), round(p.minutes)) for d, p in parts],
                         [(TODAY - timedelta(days=1), 23 * 60 + 50, 10), (TODAY, 0, 20)])


class SummaryTest(unittest.TestCase):
    def setUp(self):
        self.mon = TODAY - timedelta(days=TODAY.weekday())  # Monday 16 Nov
        hist = [
            rec(self.mon - timedelta(days=7), 20, 0, 60),   # last week Monday
            rec(self.mon, 20, 0, 30), rec(self.mon, 23, 30, 15),           # this Monday, one late night
            rec(TODAY, 12, 0, 25, "interrupted", 10),                      # today, stopped early after 10
        ]
        self.s = usage.summarize(hist, TODAY)

    def test_window_and_no_data_days(self):
        self.assertEqual(len(self.s.days), usage.WEEKS * 7)
        self.assertEqual(self.s.days[-1].date, TODAY)
        first = self.mon - timedelta(days=7)
        self.assertEqual(self.s.first, first)
        self.assertFalse(self.s.day(first - timedelta(days=1)).has_data)
        self.assertTrue(self.s.day(first).has_data)

    def test_week_totals_and_delta(self):
        self.assertEqual(self.s.this_week, 30 + 15 + 10)
        self.assertEqual(self.s.week_delta, round((55 / 60 - 1) * 100))

    def test_recent_metrics_only_count_days_with_data(self):
        days_with_data = (TODAY - (self.mon - timedelta(days=7))).days + 1  # 13
        self.assertAlmostEqual(self.s.avg, (60 + 45 + 10) / days_with_data)
        self.assertEqual(self.s.used_of_planned, round((60 + 30 + 15 + 10) / (60 + 30 + 15 + 25) * 100))
        self.assertEqual(self.s.early, 1)
        self.assertEqual(self.s.late, 1)
        self.assertEqual(self.s.busiest_hour, 20)
        self.assertEqual(self.s.busiest_day.date, self.mon - timedelta(days=7))
        self.assertEqual(self.s.days_off, days_with_data - 3)

    def test_day_detail(self):
        d = self.s.day(self.mon)
        self.assertEqual((d.total, d.planned, d.longest, len(d.breaks)), (45, 45, 30, 2))
        text, tone = self.s.compare(self.s.day(self.mon - timedelta(days=2)))
        self.assertEqual(tone, "off")

    def test_empty_history(self):
        s = usage.summarize([], TODAY)
        self.assertIsNone(s.first)
        self.assertIsNone(s.avg)
        self.assertIsNone(s.week_delta)
        self.assertIsNone(s.busiest_day)
        self.assertFalse(any(d.has_data for d in s.days))

    def test_week_delta_none_when_last_week_has_no_data(self):
        s = usage.summarize([rec(TODAY, 10, 0, 15)], TODAY)
        self.assertIsNone(s.week_delta)

    def test_format_and_levels(self):
        self.assertEqual([usage.fmt_minutes(m) for m in (7, 60, 75)], ["7 min", "1 h", "1 h 15"])
        self.assertEqual([usage.level(m) for m in (0, 5, 20, 45, 80, 200)], [0, 1, 2, 3, 4, 5])


class HeartbeatTest(unittest.TestCase):
    def setUp(self):
        pin_daytime(self)
    def test_touch_records_last_seen_and_interrupt_keeps_it(self):
        with tempfile.TemporaryDirectory() as home:
            state = store.default_state()
            t0 = store.now()
            s = store.start_session(state, 30, t0)
            store.save(home, state)
            self.assertTrue(store.touch(home, s["id"], t0 + timedelta(minutes=4)))
            state = store.load(home)
            store.interrupt(state, t0 + timedelta(hours=10))
            h = state["history"][-1]
            self.assertEqual(datetime.fromisoformat(h["last_seen"]), (t0 + timedelta(minutes=4)).replace(microsecond=0))
            self.assertAlmostEqual(usage.breaks_from([h])[0].used, 4, delta=1 / 60)

    def test_touch_skips_near_the_end_and_wrong_session(self):
        with tempfile.TemporaryDirectory() as home:
            state = store.default_state()
            t0 = store.now()
            s = store.start_session(state, 10, t0)
            store.save(home, state)
            self.assertFalse(store.touch(home, "other", t0))
            self.assertFalse(store.touch(home, s["id"], t0 + timedelta(minutes=10) - timedelta(seconds=4)))
            self.assertNotIn("last_seen", store.load(home)["session"])


if __name__ == "__main__":
    unittest.main()
