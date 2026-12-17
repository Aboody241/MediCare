import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path

from modules.authentication import Identity
from modules.renewal import get_pending_requests, get_prescriptions, request_renewal, review_renewal
from modules.storage import SQLiteStore

HASH = "pbkdf2_sha256$1$00$00"  # never checked here


class RenewalTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "test.sqlite3"
        self.store = SQLiteStore(self.path)
        self.patient = self.identity("pat@demo.example", "Patient")
        self.other = self.identity("other@demo.example", "Patient")
        self.doctor = self.identity("doc@demo.example", "Doctor")
        self.other_doctor = self.identity("doc2@demo.example", "Doctor")
        with sqlite3.connect(self.path) as db:
            db.execute("""INSERT INTO prescriptions(patient_id, doctor_id, prescription_details, prescription_date)
                          SELECT patient_id, ?, 'Metformin 500 mg', '2026-11-01' FROM patients WHERE user_id = ?""",
                       (self.doctor.id, self.patient.id))
        db.close()
        [self.prescription] = get_prescriptions(self.store, self.patient)

    def identity(self, email, role):
        user = self.store.create_user(email, role, HASH)
        return Identity(user.id, user.email, role)

    def test_patient_sees_own_prescriptions(self):
        p = self.prescription
        self.assertEqual((p.details, p.date, p.doctor, p.request), ("Metformin 500 mg", "2026-11-01", "doc@demo.example", ""))
        self.assertEqual(get_prescriptions(self.store, self.other), [])

    def test_request_and_approve(self):
        request_renewal(self.store, self.patient, self.prescription.id)
        self.assertEqual(get_prescriptions(self.store, self.patient)[0].request, "pending")
        with self.assertRaises(ValueError):       # only one waiting request
            request_renewal(self.store, self.patient, self.prescription.id)
        self.assertEqual(get_pending_requests(self.store, self.other_doctor), [])
        [request] = get_pending_requests(self.store, self.doctor)
        self.assertEqual((request.patient, request.details), ("pat@demo.example", "Metformin 500 mg"))
        review_renewal(self.store, self.doctor, request.id, approved=True)
        p = get_prescriptions(self.store, self.patient)[0]
        self.assertEqual((p.request, p.date), ("approved", date.today().isoformat()))
        self.assertEqual(get_pending_requests(self.store, self.doctor), [])
        with self.assertRaises(ValueError):       # already decided
            review_renewal(self.store, self.doctor, request.id, approved=False)

    def test_reject_with_reason_then_ask_again(self):
        request_renewal(self.store, self.patient, self.prescription.id)
        [request] = get_pending_requests(self.store, self.doctor)
        review_renewal(self.store, self.doctor, request.id, approved=False, reason="Please book a check-up first")
        p = get_prescriptions(self.store, self.patient)[0]
        self.assertEqual((p.request, p.reason, p.date), ("rejected", "Please book a check-up first", "2026-11-01"))
        request_renewal(self.store, self.patient, self.prescription.id)   # can ask again
        self.assertEqual(get_prescriptions(self.store, self.patient)[0].request, "pending")

    def test_not_yours(self):
        with self.assertRaises(LookupError):      # another patient's prescription
            request_renewal(self.store, self.other, self.prescription.id)
        request_renewal(self.store, self.patient, self.prescription.id)
        [request] = get_pending_requests(self.store, self.doctor)
        with self.assertRaises(LookupError):      # another doctor's request
            review_renewal(self.store, self.other_doctor, request.id, approved=True)

    def test_demo_prescriptions(self):
        store = SQLiteStore(Path(self.folder.name) / "demo.sqlite3", seed_demo=True)
        patient = store.get_user_by_email("patient@medicare.example")
        found = get_prescriptions(store, Identity(patient.id, patient.email, "Patient"))
        self.assertEqual([p.doctor for p in found], ["Dr. Sara Hassan", "Dr. Sara Hassan"])


if __name__ == "__main__":
    unittest.main()
