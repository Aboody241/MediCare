import sqlite3
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

from modules.appointment import available_slots, book_appointment, change_status, get_appointments, get_doctors
from modules.authentication import Identity
from modules.storage import SQLiteStore, SlotTaken

HASH = "pbkdf2_sha256$1$00$00"  # never checked here
NOW = datetime(2026, 12, 17, 10, 10)   # Thursday 10:10
TODAY, FRIDAY, SATURDAY = date(2026, 12, 17), date(2026, 12, 18), date(2026, 12, 19)


class AppointmentTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "test.sqlite3"
        self.store = SQLiteStore(self.path)
        self.patient = self.identity("pat@demo.example", "Patient")
        self.other = self.identity("other@demo.example", "Patient")
        self.doctor = self.identity("doc@demo.example", "Doctor")
        with sqlite3.connect(self.path) as db:  # Thursday 09:00-11:00, Friday 16:00-17:00
            db.execute("INSERT INTO doctor_schedule(doctor_id, day_of_week, start_time, end_time)"
                       " VALUES(?, 3, '09:00', '11:00'), (?, 4, '16:00', '17:00')", (self.doctor.id, self.doctor.id))
        db.close()

    def identity(self, email, role):
        user = self.store.create_user(email, role, HASH)
        return Identity(user.id, user.email, role)

    def book(self, who=None, day=FRIDAY, time="16:00"):
        return book_appointment(self.store, (who or self.patient).id, self.doctor.id, day, time, NOW)

    def test_free_times(self):
        self.assertEqual(available_slots(self.store, self.doctor.id, FRIDAY, NOW), ["16:00", "16:30"])
        self.assertEqual(available_slots(self.store, self.doctor.id, TODAY, NOW), ["10:30"])  # rest passed
        self.assertEqual(available_slots(self.store, self.doctor.id, SATURDAY, NOW), [])       # day off
        self.book()
        self.assertEqual(available_slots(self.store, self.doctor.id, FRIDAY, NOW), ["16:30"])

    def test_book_and_see(self):
        self.book()
        [mine] = get_appointments(self.store, self.patient)
        self.assertEqual((mine.date_time, mine.status, mine.with_name),
                         ("2026-12-18 16:00", "pending", "doc@demo.example"))
        self.assertEqual(get_appointments(self.store, self.other), [])
        [seen] = get_appointments(self.store, self.doctor)
        self.assertEqual(seen.with_name, "pat@demo.example")

    def test_taken_slot_gives_clear_error(self):
        self.book()
        with self.assertRaisesRegex(SlotTaken, "just booked"):
            self.book(self.other)

    def test_cancelled_slot_is_free_again(self):
        first = self.book()
        change_status(self.store, self.patient, first, "cancelled")
        self.book(self.other)

    def test_bad_times(self):
        for day, time in ((TODAY, "09:00"), (FRIDAY, "09:00"), (FRIDAY, "16:15"), (FRIDAY, "17:00")):
            with self.subTest(day=day, time=time), self.assertRaises(ValueError):
                self.book(day=day, time=time)
        with self.assertRaises(PermissionError):  # only patients book
            self.book(self.doctor)

    def test_status_changes(self):
        appointment = self.book()
        with self.assertRaises(ValueError):    # a patient cannot confirm
            change_status(self.store, self.patient, appointment, "confirmed")
        with self.assertRaises(LookupError):   # another patient cannot cancel it
            change_status(self.store, self.other, appointment, "cancelled")
        change_status(self.store, self.doctor, appointment, "confirmed")
        change_status(self.store, self.doctor, appointment, "completed")
        with self.assertRaises(ValueError):    # finished: no more changes
            change_status(self.store, self.patient, appointment, "cancelled")
        self.assertEqual(get_appointments(self.store, self.patient)[0].status, "completed")

    def test_demo_doctors(self):
        store = SQLiteStore(Path(self.folder.name) / "demo.sqlite3", seed_demo=True)
        self.assertEqual([d.name for d in get_doctors(store)],
                         ["Dr. Mona Adel", "Dr. Omar Farouk", "Dr. Sara Hassan"])


if __name__ == "__main__":
    unittest.main()
