import contextlib
import io
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from alarm_clock.cli import main
from alarm_clock.store import AlarmStore

NOW = datetime(2026, 12, 14, 6, 0, 0)  # Monday 06:00


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "alarms.json"

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["--file", str(self.path), *argv], clock=lambda: NOW)
        return code, out.getvalue(), err.getvalue()

    def test_add_list_remove_flow(self):
        code, out, _ = self.run_cli("add", "7:30am", "-l", "Gym", "-r", "weekdays")
        self.assertEqual(code, 0)
        self.assertIn("Added alarm #1 at 07:30 (weekdays)", out)
        self.assertIn("in 1h 30m", out)

        code, out, _ = self.run_cli("list")
        self.assertEqual(code, 0)
        self.assertIn("Gym", out)
        self.assertIn("weekdays", out)

        self.assertEqual(self.run_cli("remove", "1")[0], 0)
        self.assertIn("No alarms", self.run_cli("list")[1])

    def test_one_off_in_the_past_is_scheduled_for_tomorrow(self):
        self.run_cli("add", "05:00")
        alarm = AlarmStore(self.path).load()[0]
        self.assertEqual(str(alarm.on_date), "2026-12-15")

    def test_relative_time(self):
        code, out, _ = self.run_cli("add", "+1h30m")
        self.assertEqual(code, 0)
        self.assertIn("07:30", out)

    def test_relative_time_cannot_repeat(self):
        code, _, err = self.run_cli("add", "+10m", "-r", "daily")
        self.assertEqual(code, 1)
        self.assertIn("one-off", err)

    def test_bad_time_is_a_clean_error(self):
        code, out, err = self.run_cli("add", "25:00")
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertTrue(err.startswith("error:"))

    def test_remove_unknown_id(self):
        code, _, err = self.run_cli("remove", "42")
        self.assertEqual(code, 1)
        self.assertIn("no alarm with id 42", err)

    def test_corrupt_file_is_a_clean_error(self):
        self.path.write_text("garbage", encoding="utf-8")
        code, _, err = self.run_cli("list")
        self.assertEqual(code, 1)
        self.assertIn("not a valid alarm file", err)

    def test_list_marks_fired_one_offs_done(self):
        store = AlarmStore(self.path)
        self.run_cli("add", "07:00")
        alarm = store.load()[0]
        alarm.enabled = False
        store.update(alarm)
        self.assertIn("done", self.run_cli("list")[1])


if __name__ == "__main__":
    unittest.main()
