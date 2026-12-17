# Prescription renewal module (FR-05)
# A patient asks to renew one of their prescriptions.
# The doctor who wrote it approves or rejects the request (with an optional reason).
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Prescription:
    id: int
    details: str
    date: str          # 'YYYY-MM-DD' (moves to the renewal day when a renewal is approved)
    doctor: str
    request: str       # status of the latest renewal request: '', pending, approved or rejected
    reason: str        # the doctor's reason when it was rejected


@dataclass(frozen=True)
class RenewalRequest:
    id: int
    patient: str
    details: str
    requested_at: str


def get_prescriptions(store, identity):
    """The signed-in patient's prescriptions."""
    return [Prescription(*row) for row in store.list_prescriptions(identity.id)]


def request_renewal(store, identity, prescription_id):
    """Send a renewal request. Only one request can wait at a time for a prescription."""
    row = store.prescription(prescription_id)   # (patient's user_id, latest request status)
    if not row or str(row[0]) != str(identity.id):
        raise LookupError("That prescription is not yours.")
    if row[1] == "pending":
        raise ValueError("You already asked to renew this prescription. Please wait for the doctor.")
    return store.add_renewal_request(prescription_id)


def get_pending_requests(store, identity):
    """Requests that wait for the signed-in doctor."""
    return [RenewalRequest(*row) for row in store.pending_renewals(identity.id)]


def review_renewal(store, identity, request_id, approved, reason=""):
    """The doctor who wrote the prescription approves or rejects a pending request."""
    row = store.renewal_request(request_id)   # (doctor_id, status)
    if not row or str(row[0]) != str(identity.id):
        raise LookupError("That request is not for you.")
    if row[1] != "pending":
        raise ValueError(f"This request is already {row[1]}.")
    if approved:
        store.decide_renewal(request_id, identity.id, "approved", None, date.today().isoformat())
    else:
        store.decide_renewal(request_id, identity.id, "rejected", reason.strip() or None, None)
