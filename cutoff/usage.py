"""Usage numbers for the "Your usage" screen, computed from Cutoff's history only (no Windows logs).

Pure functions: history (list of session dicts) + today -> plain data the UI draws.
A "break" is one finished running session. Its used minutes:
- ended (Cutoff ran the end action): the planned minutes.
- interrupted (shutdown/restart/sign-out) with `last_seen`: last_seen - started_at, capped to the plan.
- interrupted without `last_seen` (sessions from before 2026-11-21): the planned minutes, marked approximate.
"""
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

WEEKS = 20
RECENT_DAYS = 30
LATE_FROM, LATE_UNTIL = 23 * 60, 4 * 60  # breaks starting 23:00-04:00 count as late nights


@dataclass
class Break:
    start: datetime        # local, aware
    limit: int             # planned minutes
    used: float            # minutes actually used
    early: bool            # True = you stopped early (shutdown/restart/sign-out)
    approx: bool = False   # True = real end unknown (old record), counted as planned


@dataclass
class Piece:
    """The part of a break that falls on one calendar day (breaks across midnight are split)."""
    start_min: float       # minutes after that day's midnight
    minutes: float
    brk: Break


@dataclass
class Day:
    date: date
    has_data: bool                         # False before Cutoff's first record: "no data yet", not "zero"
    pieces: list = field(default_factory=list)

    @property
    def total(self):
        return sum(p.minutes for p in self.pieces)

    @property
    def breaks(self):
        seen, out = set(), []
        for p in self.pieces:
            if id(p.brk) not in seen:
                seen.add(id(p.brk))
                out.append(p.brk)
        return out

    @property
    def planned(self):
        return sum(b.limit for b in self.breaks)

    @property
    def longest(self):
        return max((b.used for b in self.breaks), default=0)


def breaks_from(history):
    out = []
    for h in history:
        if h.get("status") not in ("ended", "interrupted"):
            continue
        start = datetime.fromisoformat(h["started_at"]).astimezone()
        limit = int(h.get("minutes", 0))
        if h["status"] == "ended":
            out.append(Break(start, limit, float(limit), early=False))
        elif h.get("last_seen"):
            used = (datetime.fromisoformat(h["last_seen"]) - start).total_seconds() / 60
            out.append(Break(start, limit, max(0.0, min(float(limit), used)), early=True))
        else:
            out.append(Break(start, limit, float(limit), early=True, approx=True))
    return sorted(out, key=lambda b: b.start)


def split(brk):
    """(date, Piece) for each calendar day the break touches."""
    t, left, out = brk.start, brk.used, []
    while left > 0:
        midnight = datetime.combine(t.date() + timedelta(days=1), datetime.min.time(), t.tzinfo)
        part = min(left, (midnight - t).total_seconds() / 60)
        out.append((t.date(), Piece(t.hour * 60 + t.minute + t.second / 60, part, brk)))
        left -= part
        t = midnight
    if not out:  # zero-minute break still shows in the day's list
        out.append((t.date(), Piece(t.hour * 60 + t.minute, 0.0, brk)))
    return out


@dataclass
class Summary:
    days: list                 # WEEKS*7 Days ending today, oldest first
    today: date
    first: date | None         # first day with a record
    this_week: float
    week_delta: int | None     # % vs the same weekdays last week (None if last week had no data/use)
    avg: float | None          # average minutes per day over the recent days with data
    used_of_planned: int | None
    early: int
    late: int
    hours: list                # average minutes per clock hour over the recent days with data
    busiest_hour: int | None
    busiest_day: Day | None
    days_off: int              # days with data and no breaks

    def day(self, d):
        return next((x for x in self.days if x.date == d), None)

    def compare(self, day):
        """(text, tone) comparing a day with the average; tone is 'above' | 'below' | 'even' | 'off'."""
        if not day.total:
            return ("A day off.", "off")
        if self.avg is None:
            return ("", "even")
        diff = round(day.total - self.avg)
        if abs(diff) < 5:
            return ("Right on your average", "even")
        return (f"{fmt_minutes(abs(diff))} {'above' if diff > 0 else 'below'} your average", "above" if diff > 0 else "below")


def summarize(history, today):
    brks = breaks_from(history)
    first = min((b.start.date() for b in brks), default=None)
    start = today - timedelta(days=WEEKS * 7 - 1)
    days = {start + timedelta(days=i): Day(start + timedelta(days=i), first is not None and start + timedelta(days=i) >= first)
            for i in range(WEEKS * 7)}
    for b in brks:
        for d, piece in split(b):
            if d in days:
                days[d].pieces.append(piece)
    ordered = [days[d] for d in sorted(days)]
    for d in ordered:
        d.pieces.sort(key=lambda p: p.start_min)

    monday = today - timedelta(days=today.weekday())
    this_week = sum(d.total for d in ordered if d.date >= monday)
    last = [d for d in ordered if monday - timedelta(days=7) <= d.date <= today - timedelta(days=7)]
    last_total = sum(d.total for d in last)
    week_delta = round((this_week / last_total - 1) * 100) if last_total and all(d.has_data for d in last) else None

    recent = [d for d in ordered if d.date > today - timedelta(days=RECENT_DAYS) and d.has_data]
    recent_breaks = [b for d in recent for b in d.breaks]
    avg = sum(d.total for d in recent) / len(recent) if recent else None
    planned = sum(b.limit for b in recent_breaks)
    used_of_planned = round(sum(b.used for b in recent_breaks) / planned * 100) if planned else None
    late = sum(1 for b in recent_breaks
               if (b.start.hour * 60 + b.start.minute) >= LATE_FROM or (b.start.hour * 60 + b.start.minute) < LATE_UNTIL)
    hours = [0.0] * 24
    for d in recent:
        for p in d.pieces:
            t, end = p.start_min, p.start_min + p.minutes
            while t < end:
                h = int(t // 60)
                step = min(end, (h + 1) * 60) - t
                hours[h % 24] += step
                t += step
    if recent:
        hours = [m / len(recent) for m in hours]
    busiest_hour = max(range(24), key=lambda h: hours[h]) if any(hours) else None
    with_data = [d for d in ordered if d.has_data]
    busiest_day = max(with_data, key=lambda d: d.total) if with_data and any(d.total for d in with_data) else None
    return Summary(ordered, today, first, this_week, week_delta, avg, used_of_planned,
                   sum(1 for b in recent_breaks if b.early), late, hours, busiest_hour, busiest_day,
                   sum(1 for d in with_data if not d.total))


def fmt_minutes(m):
    m = round(m)
    if m < 60:
        return f"{m} min"
    h, r = divmod(m, 60)
    return f"{h} h {r:02d}" if r else f"{h} h"


def level(minutes):
    """Heat level 0-5 for a day's total (0 = none)."""
    return 0 if minutes <= 0 else 1 if minutes < 15 else 2 if minutes < 30 else 3 if minutes < 60 else 4 if minutes < 90 else 5
