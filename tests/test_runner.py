import io
import tempfile
import unittest
from datetime import date, datetime, time, timedelta
from pathlib import Path

from alarm_clock.models import Repeat
from alarm_clock.runner import MISSED, RANG, SNOOZE, Ringer, Runner
from alarm_clock.store import AlarmStore

T0 = datetime(2026, 12, 14, 6, 59, 58)  # Monday


class FakeClock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = AlarmStore(Path(self.tmp.name) / "alarms.json")
        self.clock = FakeClock(T0)
        self.answers = []
        self.messages = []
        self.screen = io.StringIO()
        self.runner = Runner(
            self.store,
            clock=self.clock,
            ringer=Ringer(out=self.screen, sound=False),
            ask=lambda prompt: self.answers.pop(0) if self.answers else "",
            say=self.messages.append,
        )

    def tearDown(self):
        self.tmp.cleanup()

    def at(self, h, m, s=0, day=14):
        self.clock.now = datetime(2026, 12, day, h, m, s)
        return self.runner.tick(self.clock.now)

    def kinds(self, events):
        return [e.kind for e in events]

    def test_rings_exactly_on_time_and_only_once(self):
        self.store.add(time(7, 0), Repeat.DAILY, "Wake")
        self.assertEqual(self.at(6, 59, 58), [])  # first tick only sets the window
        self.assertEqual(self.at(6, 59, 59), [])
        self.assertEqual(self.kinds(self.at(7, 0, 0)), [RANG])
        self.assertEqual(self.at(7, 0, 1), [])
        self.assertIn("ALARM #1", self.screen.getvalue())
        self.assertIn("Wake", self.screen.getvalue())

    def test_late_tick_within_grace_still_rings(self):
        self.store.add(time(7, 0), Repeat.DAILY)
        self.at(6, 59, 58)
        self.assertEqual(self.kinds(self.at(7, 3, 0)), [RANG])  # e.g. laptop slept 3 min

    def test_beyond_grace_is_reported_missed_not_rung(self):
        self.store.add(time(7, 0), Repeat.DAILY)
        self.at(6, 59, 58)
        self.assertEqual(self.kinds(self.at(7, 30, 0)), [MISSED])
        self.assertEqual(self.screen.getvalue(), "")
        self.assertTrue(any("Missed" in m for m in self.messages))

    def test_alarms_due_before_start_do_not_ring(self):
        self.store.add(time(6, 0), Repeat.DAILY)
        self.assertEqual(self.at(6, 30), [])
        self.assertEqual(self.at(6, 30, 1), [])

    def test_one_off_is_disabled_after_ringing_but_daily_is_not(self):
        self.store.add(time(7, 0), Repeat.ONCE, on_date=date(2026, 12, 14))
        self.store.add(time(7, 0), Repeat.DAILY)
        self.at(6, 59, 58)
        self.assertEqual(self.kinds(self.at(7, 0)), [RANG, RANG])
        once, daily = self.store.load()
        self.assertFalse(once.enabled)
        self.assertTrue(daily.enabled)
        self.assertEqual(self.kinds(self.at(7, 0, day=15)), [RANG])  # only the daily one

    def test_snooze_rings_again_after_snooze_period(self):
        self.store.add(time(7, 0), Repeat.ONCE, on_date=date(2026, 12, 14))
        self.answers = ["s", ""]  # snooze, then dismiss
        self.at(6, 59, 58)
        self.assertEqual(self.kinds(self.at(7, 0)), [RANG])
        self.assertEqual(self.at(7, 4, 59), [])
        self.assertEqual(self.kinds(self.at(7, 5, 0)), [SNOOZE])
        self.assertEqual(self.at(7, 10, 0), [])  # dismissed: no further rings

    def test_snoozing_twice(self):
        self.store.add(time(7, 0), Repeat.DAILY)
        self.answers = ["s", "S", ""]
        self.at(6, 59, 58)
        self.at(7, 0)
        self.assertEqual(self.kinds(self.at(7, 5)), [SNOOZE])
        self.assertEqual(self.kinds(self.at(7, 10)), [SNOOZE])
        self.assertEqual(self.at(7, 15), [])

    def test_alarm_added_while_running_is_picked_up(self):
        self.at(6, 59, 58)
        self.store.add(time(7, 0), Repeat.DAILY)  # as if from another terminal
        self.assertEqual(self.kinds(self.at(7, 0)), [RANG])

    def test_clock_going_backwards_does_not_ring_twice(self):
        self.store.add(time(7, 0), Repeat.DAILY)
        self.at(6, 59, 58)
        self.at(7, 0)
        self.assertEqual(self.at(6, 59, 0), [])  # e.g. NTP correction
        self.assertEqual(self.at(7, 0, 30), [])  # that occurrence already rang

    def test_large_backwards_jump_follows_the_new_clock(self):
        self.store.add(time(7, 0), Repeat.DAILY)
        self.at(9, 0)
        self.assertEqual(self.at(6, 59, 58), [])  # user set the clock back 2h
        self.assertEqual(self.kinds(self.at(7, 0)), [RANG])

    def test_eof_on_prompt_counts_as_dismiss(self):
        def eof(_prompt):
            raise EOFError
        self.runner.ask = eof
        self.store.add(time(7, 0), Repeat.DAILY)
        self.at(6, 59, 58)
        self.assertEqual(self.kinds(self.at(7, 0)), [RANG])
        self.assertIn("Dismissed.", self.messages)


if __name__ == "__main__":
    unittest.main()
