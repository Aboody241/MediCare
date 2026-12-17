import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

from modules.appointment import book_appointment, change_status
from modules.authentication import Identity
from modules.dashboard_reports import get_dashboard_summary
from modules.medication import add_medicine
from modules.renewal import get_prescriptions, request_renewal
from modules.storage import SQLiteStore

NOW = datetime(2026, 12, 17, 10, 10)   # Thursday 10:10


class DashboardTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = SQLiteStore(Path(folder.name) / "demo.sqlite3", seed_demo=True)
        self.patient = self.identity("patient@medicare.example")
        self.doctor = self.identity("doctor@medicare.example")    # Dr. Sara: Thursday 09:00-13:00
        self.admin = self.identity("admin@medicare.example")

    def identity(self, email):
        user = self.store.get_user_by_email(email)
        return Identity(user.id, user.email, user.role)

    def test_empty_counts(self):
        self.assertEqual(get_dashboard_summary(self.store, self.patient, NOW),
                         {"Today's Doses": 0, "Upcoming Appointments": 0, "Pending Renewals": 0})
        self.assertEqual(get_dashboard_summary(self.store, self.doctor, NOW),
                         {"Today's Appointments": 0, "Upcoming Appointments": 0, "Renewal Requests": 0})
        self.assertEqual(get_dashboard_summary(self.store, self.admin, NOW),
                         {"Patients": 1, "Doctors": 3, "All Users": 5})

    def test_real_counts(self):
        add_medicine(self.store, self.patient.id, "Panadol", "500 mg", "08:00, 20:00", "2026-12-01", "", "")
        today = book_appointment(self.store, self.patient.id, self.doctor.id, date(2026, 12, 17), "11:00", NOW)
        book_appointment(self.store, self.patient.id, self.doctor.id, date(2026, 12, 20), "09:00", NOW)
        request_renewal(self.store, self.patient, get_prescriptions(self.store, self.patient)[0].id)
        self.assertEqual(get_dashboard_summary(self.store, self.patient, NOW),
                         {"Today's Doses": 2, "Upcoming Appointments": 2, "Pending Renewals": 1})
        self.assertEqual(get_dashboard_summary(self.store, self.doctor, NOW),
                         {"Today's Appointments": 1, "Upcoming Appointments": 2, "Renewal Requests": 1})
        change_status(self.store, self.patient, today, "cancelled")   # cancelled ones do not count
        self.assertEqual(get_dashboard_summary(self.store, self.doctor, NOW)["Today's Appointments"], 0)


if __name__ == "__main__":
    unittest.main()
