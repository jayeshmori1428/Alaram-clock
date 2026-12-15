import unittest
from datetime import date, datetime, time, timedelta

from alarm_clock.models import Alarm, Repeat, next_date_for
from alarm_clock.parsing import ParseError, humanize, parse_clock, parse_duration

MON = datetime(2026, 12, 14, 6, 0)  # Monday 06:00, fixed anchor
FRI = datetime(2026, 12, 18, 8, 0)  # Friday 08:00


class NextTriggerTests(unittest.TestCase):
    def test_daily_later_today(self):
        a = Alarm(1, time(7, 0), Repeat.DAILY)
        self.assertEqual(a.next_trigger(MON), datetime(2026, 12, 14, 7, 0))

    def test_daily_already_passed_goes_to_tomorrow(self):
        a = Alarm(1, time(5, 0), Repeat.DAILY)
        self.assertEqual(a.next_trigger(MON), datetime(2026, 12, 15, 5, 0))

    def test_strictly_after_exact_time(self):
        a = Alarm(1, time(6, 0), Repeat.DAILY)
        self.assertEqual(a.next_trigger(MON), datetime(2026, 12, 15, 6, 0))

    def test_weekdays_skip_weekend(self):
        a = Alarm(1, time(7, 0), Repeat.WEEKDAYS)
        self.assertEqual(a.next_trigger(FRI), datetime(2026, 12, 21, 7, 0))  # Monday

    def test_weekends(self):
        a = Alarm(1, time(9, 0), Repeat.WEEKENDS)
        self.assertEqual(a.next_trigger(MON), datetime(2026, 12, 19, 9, 0))  # Saturday

    def test_once_future_and_past(self):
        a = Alarm(1, time(7, 0), Repeat.ONCE, on_date=date(2026, 12, 14))
        self.assertEqual(a.next_trigger(MON), datetime(2026, 12, 14, 7, 0))
        self.assertIsNone(a.next_trigger(MON + timedelta(hours=2)))

    def test_disabled_never_rings(self):
        a = Alarm(1, time(7, 0), Repeat.DAILY, enabled=False)
        self.assertIsNone(a.next_trigger(MON))

    def test_once_requires_date_and_repeat_forbids_it(self):
        with self.assertRaises(ValueError):
            Alarm(1, time(7, 0), Repeat.ONCE)
        with self.assertRaises(ValueError):
            Alarm(1, time(7, 0), Repeat.DAILY, on_date=date(2026, 12, 14))

    def test_next_date_for(self):
        self.assertEqual(next_date_for(time(7, 0), MON), date(2026, 12, 14))
        self.assertEqual(next_date_for(time(6, 0), MON), date(2026, 12, 15))

    def test_dict_roundtrip(self):
        a = Alarm(3, time(7, 30, 15), Repeat.ONCE, "Gym", False, date(2026, 12, 14))
        self.assertEqual(Alarm.from_dict(a.to_dict()), a)


class ParsingTests(unittest.TestCase):
    def test_clock_formats(self):
        cases = {
            "07:30": time(7, 30), "7:30": time(7, 30), "23:05:10": time(23, 5, 10),
            "7:30pm": time(19, 30), "6am": time(6, 0), "12am": time(0, 0),
            "12pm": time(12, 0), "12:15 a.m.": time(0, 15), " 9:00PM ": time(21, 0),
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(parse_clock(text), expected)

    def test_clock_rejects_bad_input(self):
        for text in ["7", "24:00", "7:60", "13pm", "0am", "abc", "", "7:5"]:
            with self.subTest(text=text), self.assertRaises(ParseError):
                parse_clock(text)

    def test_durations(self):
        self.assertEqual(parse_duration("+10m"), timedelta(minutes=10))
        self.assertEqual(parse_duration("+1h30m"), timedelta(hours=1, minutes=30))
        self.assertEqual(parse_duration("+90s"), timedelta(seconds=90))
        for text in ["10m", "+", "+0m", "+10x", "+m"]:
            with self.subTest(text=text), self.assertRaises(ParseError):
                parse_duration(text)

    def test_humanize(self):
        self.assertEqual(humanize(timedelta(hours=2, minutes=5)), "2h 5m")
        self.assertEqual(humanize(timedelta(seconds=45)), "45s")
        self.assertEqual(humanize(timedelta(0)), "0s")
        self.assertEqual(humanize(timedelta(days=1, hours=1, seconds=3)), "1d 1h")


if __name__ == "__main__":
    unittest.main()
