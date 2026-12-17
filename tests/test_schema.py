import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path

from modules.authentication import hash_password
from modules.medication import add_medicine, get_medicines
from modules.storage import SQLiteStore

HASH = "pbkdf2_sha256$1$00$00"  # never checked here
ROOT = Path(__file__).resolve().parent.parent


def old_schema():
    """database/schema.sql as it was before the new schema (FR-03, feature/reminders)."""
    return subprocess.run(["git", "show", "ae54f74:database/schema.sql"], cwd=ROOT,
                          capture_output=True, text=True, check=True).stdout


class SchemaTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "test.sqlite3"

    def connect(self):
        db = sqlite3.connect(self.path)
        db.execute("PRAGMA foreign_keys=ON")
        self.addCleanup(db.close)
        return db

    def test_previous_schema_is_rebuilt_keeping_data(self):
        with sqlite3.connect(self.path) as db:
            db.executescript(old_schema())
            db.executescript("""
                INSERT INTO users(user_id, username, password_hash, role) VALUES
                    (1, 'pat@demo.example', 'h1', 'patient'), (2, 'doc@demo.example', 'h2', 'doctor');
                INSERT INTO patients(patient_id, user_id, name) VALUES (1, 1, 'pat@demo.example');
                INSERT INTO medications(medication_id, patient_id, name, dosage, start_date)
                    VALUES (5, 1, 'Panadol', '1 tablet', '2026-12-01');
                INSERT INTO medication_times(medication_id, dose_time) VALUES (5, '08:00'), (5, '20:00');
                INSERT INTO dose_logs(medication_id, dose_time, status, logged_at)
                    VALUES (5, '2026-12-17 08:00', 'taken', '2026-12-17T08:05:00');
                INSERT INTO appointments(patient_id, doctor_id, date_time) VALUES (1, 2, '2026-12-20 10:00');
                INSERT INTO demo_payments(appointment_id, amount) VALUES (1, 50);""")
        db.close()
        store = SQLiteStore(self.path)
        self.assertEqual(store.get_user_by_email("PAT@demo.example").id, "1")
        self.assertEqual(store.get_user_by_email("doc@demo.example").role, "Doctor")
        self.assertEqual([(m.name, m.times) for m in get_medicines(store, "1")],
                         [("Panadol", ("08:00", "20:00"))])
        db = self.connect()
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertNotIn("demo_payments", tables)
        self.assertFalse([t for t in tables if t.startswith("old_")])
        self.assertEqual(db.execute("SELECT dose_time, status, logged_at FROM dose_logs").fetchall(),
                         [("2026-12-17 08:00", "taken", "2026-12-17T08:05:00")])
        self.assertEqual(db.execute("SELECT doctor_id FROM doctors").fetchall(), [(2,)])
        self.assertEqual(db.execute("SELECT COUNT(*) FROM appointments").fetchone()[0], 1)
        self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
        # new rows still get fresh ids, and starting again changes nothing
        add_medicine(store, "1", "Aspirin", "75 mg", "09:00", "2026-12-01")
        before = db.execute("SELECT * FROM medications ORDER BY 1").fetchall()
        SQLiteStore(self.path)
        self.assertEqual(db.execute("SELECT * FROM medications ORDER BY 1").fetchall(), before)
        self.assertGreater(before[-1][0], 5)

    def test_demo_seed_and_doctor_accounts(self):
        store = SQLiteStore(self.path, seed_demo=True)
        self.assertEqual(store.get_user_by_email("doctor@medicare.example").role, "Doctor")
        doctor = store.create_user("new.doc@demo.example", "Doctor", hash_password("Strong!Pass1"))
        db = self.connect()
        self.assertEqual(db.execute("SELECT COUNT(*) FROM doctors").fetchone()[0], 4)  # 3 demo doctors + 1
        self.assertEqual(db.execute("SELECT COUNT(*) FROM patients").fetchone()[0], 1)
        with self.assertRaises(sqlite3.IntegrityError):  # a doctor cannot stop being one
            db.execute("UPDATE users SET role='patient' WHERE user_id=?", (doctor.id,))

    def test_rules(self):
        store = SQLiteStore(self.path)
        patient = store.create_user("pat@demo.example", "Patient", HASH).id
        doctor = store.create_user("doc@demo.example", "Doctor", HASH).id
        add_medicine(store, patient, "Panadol", "1 tablet", "08:00", "2026-12-01")
        db = self.connect()
        db.execute("INSERT INTO doctor_schedule(doctor_id, day_of_week, start_time, end_time)"
                   " VALUES(?, 0, '09:00', '13:00')", (doctor,))
        bad = [
            ("INSERT INTO dose_logs(medication_id, dose_time, status) VALUES(1, '08:00', 'taken')", ()),
            ("INSERT INTO dose_logs(medication_id, dose_time, status) VALUES(1, '2026-12-17 08:00', 'taken'),"
             " (1, '2026-12-17 08:00', 'skipped')", ()),
            ("INSERT INTO doctor_schedule(doctor_id, day_of_week, start_time, end_time)"
             " VALUES(?, 7, '09:00', '13:00')", (doctor,)),
            ("INSERT INTO doctor_schedule(doctor_id, day_of_week, start_time, end_time)"
             " VALUES(?, 1, '13:00', '09:00')", (doctor,)),
            ("INSERT INTO doctor_schedule(doctor_id, day_of_week, start_time, end_time)"
             " VALUES(?, 1, '09:00', '24:00')", (doctor,)),
            ("INSERT INTO doctors(doctor_id, full_name) VALUES(?, 'x')", (patient,)),
            ("UPDATE doctors SET doctor_id=?", (patient,)),
            ("INSERT INTO medical_records(patient_id, record_details, record_date) VALUES(1, 'x', '17/12/2026')", ()),
            ("INSERT INTO prescriptions(patient_id, doctor_id, prescription_details, prescription_date)"
             " VALUES(1, ?, 'x', 'today')", (doctor,)),
        ]
        for sql, params in bad:
            with self.subTest(sql=sql), self.assertRaises(sqlite3.IntegrityError):
                db.execute(sql, params)


if __name__ == "__main__":
    unittest.main()
