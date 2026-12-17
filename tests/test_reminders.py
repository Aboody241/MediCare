import sqlite3
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from modules.medication import add_medicine
from modules.reminders import due_doses, log_dose, todays_doses
from modules.storage import SQLiteStore

NOW = datetime(2026, 12, 17, 13, 0)
HASH = "pbkdf2_sha256$1$00$00"  # never checked here


class ReminderTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "test.sqlite3"
        self.store = SQLiteStore(self.path)
        self.patient = self.store.create_user("pat@demo.example", "Patient", HASH).id

    def add(self, name, times, start="2026-12-01", end="", user=None):
        return add_medicine(self.store, user or self.patient, name, "1 tablet", times, start, end)

    def doses(self, now=NOW):
        return [(d.time, d.name, d.status) for d in todays_doses(self.store, self.patient, now)]

    def test_todays_schedule_and_due(self):
        self.add("Panadol", "08:00, 20:00")
        self.add("Aspirin", "13:00")
        self.add("Old course", "09:00", start="2026-11-01", end="2026-11-10")
        self.add("Next month", "09:00", start="2027-01-01")
        self.assertEqual(self.doses(), [("08:00", "Panadol", "due"), ("13:00", "Aspirin", "due"),
                                        ("20:00", "Panadol", "upcoming")])
        self.assertEqual([d.key for d in due_doses(self.store, self.patient, NOW)],
                         ["2026-12-17 08:00", "2026-12-17 13:00"])
        self.assertEqual(due_doses(self.store, self.patient, datetime(2026, 12, 17, 7, 59)), [])

    def test_log_taken_and_skipped(self):
        panadol = self.add("Panadol", "08:00, 20:00")
        log_dose(self.store, self.patient, panadol, "2026-12-17 08:00", "taken", NOW)
        self.assertEqual(self.doses()[0], ("08:00", "Panadol", "taken"))
        self.assertEqual(due_doses(self.store, self.patient, NOW), [])
        # changing the answer updates the same row
        log_dose(self.store, self.patient, panadol, "2026-12-17 08:00", "skipped", NOW)
        self.assertEqual(self.doses()[0], ("08:00", "Panadol", "skipped"))
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("SELECT dose_time, status, logged_at FROM dose_logs").fetchall(),
                             [("2026-12-17 08:00", "skipped", "2026-12-17T13:00:00")])
        db.close()
        # yesterday's log does not count for today
        tomorrow = datetime(2026, 12, 18, 9, 0)
        self.assertEqual(self.doses(tomorrow)[0], ("08:00", "Panadol", "due"))

    def test_bad_logs_are_refused(self):
        panadol = self.add("Panadol", "08:00, 20:00")
        other = self.store.create_user("other@demo.example", "Patient", HASH).id
        theirs = self.add("Theirs", "08:00", user=other)
        cases = [(self.patient, panadol, "2026-12-17 08:00", "maybe", ValueError),
                 (self.patient, panadol, "2026-12-17 20:00", "taken", ValueError),   # not due yet
                 (self.patient, panadol, "17/12/2026 08:00", "taken", ValueError),
                 (self.patient, panadol, "2026-12-17 09:00", "taken", LookupError),  # not a dose time
                 (self.patient, panadol, "2026-11-01 08:00", "taken", LookupError),  # before start
                 (self.patient, theirs, "2026-12-17 08:00", "taken", LookupError)]   # someone else's
        for user, med, key, status, error in cases:
            with self.subTest(key=key, status=status), self.assertRaises(error):
                log_dose(self.store, user, med, key, status, NOW)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM dose_logs").fetchone()[0], 0)
        db.close()

    def test_old_dose_logs_table_is_upgraded(self):
        with sqlite3.connect(self.path) as db:
            db.executescript("""DROP TABLE dose_logs;
                CREATE TABLE dose_logs (dose_log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    medication_id INTEGER NOT NULL, dose_time TEXT NOT NULL, status TEXT NOT NULL);""")
        db.close()
        panadol = self.add("Panadol", "08:00")
        with sqlite3.connect(self.path) as db:  # the old table allowed duplicates and bad times
            db.executemany("INSERT INTO dose_logs(medication_id, dose_time, status) VALUES(?,?,?)",
                           [(panadol, "2026-12-16 08:00", "skipped"), (panadol, "2026-12-16 08:00", "taken"),
                            (panadol, "yesterday", "taken")])
        db.close()
        store = SQLiteStore(self.path)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("SELECT dose_time, status FROM dose_logs").fetchall(),
                             [("2026-12-16 08:00", "taken")])  # newest kept, bad row left out
        db.close()
        log_dose(store, self.patient, panadol, "2026-12-17 08:00", "taken", NOW)
        log_dose(store, self.patient, panadol, "2026-12-17 08:00", "taken", NOW)
        self.assertEqual(self.doses(), [("08:00", "Panadol", "taken")])
        SQLiteStore(self.path)  # running the upgrade again is harmless


if __name__ == "__main__":
    unittest.main()
