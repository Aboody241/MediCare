import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path

from modules.medication import add_medicine, get_medicines, parse_times, validate
from modules.storage import SQLiteStore

TODAY = date(2026, 12, 17)
HASH = "pbkdf2_sha256$1$00$00"  # never checked here


class MedicationTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "test.sqlite3"
        self.store = SQLiteStore(self.path)
        self.patient = self.store.create_user("pat@demo.example", "Patient", HASH).id
        self.doctor = self.store.create_user("doc@demo.example", "Doctor", HASH).id

    def add(self, name, start="2026-12-01", end="", user=None, times="08:00", dosage="1 tablet"):
        return add_medicine(self.store, user or self.patient, name, dosage, times, start, end)

    def names(self, **filters):
        return [m.name for m in get_medicines(self.store, self.patient, today=TODAY, **filters)]

    def test_add_and_list(self):
        self.add("Panadol", times="20:30, 8:00, 08:00", dosage="500 mg")
        [med] = get_medicines(self.store, self.patient, today=TODAY)
        self.assertEqual((med.name, med.dosage, med.times, med.start_date, med.end_date),
                         ("Panadol", "500 mg", ("08:00", "20:30"), "2026-12-01", ""))
        self.assertEqual(med.status(TODAY), "Active")

    def test_search_and_status_filter(self):
        self.add("Panadol")
        self.add("Amoxicillin", start="2026-11-01", end="2026-11-10")
        self.add("Vitamin D", start="2027-01-01", dosage="1000 IU")
        self.assertEqual(self.names(), ["Amoxicillin", "Panadol", "Vitamin D"])
        self.assertEqual(self.names(search="pan"), ["Panadol"])
        self.assertEqual(self.names(search="iu"), ["Vitamin D"])  # dosage is searched too
        self.assertEqual(self.names(status="Active"), ["Panadol"])
        self.assertEqual(self.names(status="Upcoming"), ["Vitamin D"])
        self.assertEqual(self.names(status="Finished"), ["Amoxicillin"])
        self.assertEqual(self.names(search="a", status="Finished"), ["Amoxicillin"])

    def test_search_is_literal_text(self):
        self.add("Panadol")
        for text in ("%", "_", "' OR 1=1 --"):
            self.assertEqual(self.names(search=text), [])
        self.add("50% cream")
        self.assertEqual(self.names(search="%"), ["50% cream"])

    def test_patients_only_see_their_own(self):
        other = self.store.create_user("other@demo.example", "Patient", HASH).id
        self.add("Panadol")
        self.assertEqual(get_medicines(self.store, other), [])
        with self.assertRaises(PermissionError):
            self.add("Panadol", user=self.doctor)

    def test_validation(self):
        good = dict(name="Panadol", dosage="1", times="08:00", start_date="2026-12-01")
        bad = [dict(name="  "), dict(dosage=""), dict(name="x" * 101), dict(times=""),
               dict(times="25:00"), dict(times="8am"), dict(start_date="17/12/2026"),
               dict(start_date="2026-02-30"), dict(end_date="2026-11-30"),
               dict(times=",".join(f"{h:02d}:00" for h in range(9)))]
        for change in bad:
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate(**{**good, **change})
        self.assertEqual(parse_times("7:05;19:00"), ("07:05", "19:00"))
        self.assertEqual(get_medicines(self.store, self.patient), [])  # nothing saved on errors

    def test_deleting_patient_removes_times(self):
        self.add("Panadol", times="08:00, 20:00")
        with sqlite3.connect(self.path) as db:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("DELETE FROM users WHERE user_id=?", (self.patient,))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM medication_times").fetchone()[0], 0)

    def test_old_database_is_upgraded(self):
        old = Path(self.folder.name) / "old.sqlite3"
        with sqlite3.connect(old) as db:
            db.executescript("""
                CREATE TABLE users (user_id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL, role TEXT NOT NULL);
                CREATE TABLE patients (patient_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL UNIQUE, name TEXT NOT NULL, contact TEXT);
                CREATE TABLE medications (medication_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    patient_id INTEGER NOT NULL, name TEXT NOT NULL, instructions TEXT, schedule TEXT);
                INSERT INTO users(username, password_hash, role) VALUES ('patient@medicare.example', 'x', 'patient');
            """)
        db.close()
        store = SQLiteStore(old)
        user = store.get_user_by_email("patient@medicare.example").id
        add_medicine(store, user, "Panadol", "500 mg", "08:00", "2026-12-01")
        self.assertEqual([m.name for m in get_medicines(store, user)], ["Panadol"])
        SQLiteStore(old)  # running the upgrade again is harmless


if __name__ == "__main__":
    unittest.main()
