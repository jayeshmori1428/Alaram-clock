import os
import tempfile
import unittest
from datetime import date, time
from pathlib import Path

from alarm_clock.models import Repeat
from alarm_clock.store import ENV_VAR, AlarmStore, StoreError, default_path


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "alarms.json"
        self.store = AlarmStore(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_file_is_empty(self):
        self.assertEqual(self.store.load(), [])

    def test_add_assigns_increasing_ids_and_persists(self):
        a = self.store.add(time(7, 0), Repeat.DAILY, "Wake")
        b = self.store.add(time(8, 0), Repeat.ONCE, on_date=date(2026, 12, 14))
        self.assertEqual((a.id, b.id), (1, 2))
        self.assertEqual(AlarmStore(self.path).load(), [a, b])

    def test_ids_not_reused_after_removing_last(self):
        self.store.add(time(7, 0), Repeat.DAILY)
        self.store.add(time(8, 0), Repeat.DAILY)
        self.store.remove(1)
        self.assertEqual(self.store.add(time(9, 0), Repeat.DAILY).id, 3)

    def test_remove(self):
        self.store.add(time(7, 0), Repeat.DAILY)
        self.assertTrue(self.store.remove(1))
        self.assertFalse(self.store.remove(1))
        self.assertEqual(self.store.load(), [])

    def test_update(self):
        a = self.store.add(time(7, 0), Repeat.DAILY)
        a.enabled = False
        self.store.update(a)
        self.assertFalse(self.store.load()[0].enabled)

    def test_corrupt_file_raises_and_is_not_overwritten(self):
        self.path.write_text("{not json", encoding="utf-8")
        with self.assertRaises(StoreError):
            self.store.load()
        with self.assertRaises(StoreError):
            self.store.add(time(7, 0), Repeat.DAILY)
        self.assertEqual(self.path.read_text(encoding="utf-8"), "{not json")

    def test_no_temp_files_left_behind(self):
        self.store.add(time(7, 0), Repeat.DAILY)
        self.assertEqual(os.listdir(self.tmp.name), ["alarms.json"])

    def test_env_var_overrides_default_path(self):
        old = os.environ.get(ENV_VAR)
        os.environ[ENV_VAR] = str(self.path)
        try:
            self.assertEqual(default_path(), self.path)
        finally:
            if old is None:
                del os.environ[ENV_VAR]
            else:
                os.environ[ENV_VAR] = old


if __name__ == "__main__":
    unittest.main()
