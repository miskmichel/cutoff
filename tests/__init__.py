from unittest import mock

from cutoff import store


def pin_daytime(test):
    """For tests that start sessions at the real current time: ignore the blocked hours (19:00-12:00),
    so the suite passes at any hour. The routine itself is tested with fixed times (test_store)."""
    for name, fake in (("is_blocked", lambda at: False),
                       ("max_minutes_now", lambda state, at: state["settings"]["max_minutes"])):
        patcher = mock.patch.object(store, name, side_effect=fake)
        patcher.start()
        test.addCleanup(patcher.stop)
