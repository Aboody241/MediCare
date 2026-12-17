# Appointment module (FR-04)
# Patients book a free 30-minute slot in a doctor's working hours and can cancel it.
# Doctors confirm, complete or cancel the appointments booked with them.
from dataclasses import dataclass
from datetime import datetime

SLOT_MINUTES = 30
# the statuses each role can set
ALLOWED = {"Patient": ("cancelled",), "Doctor": ("confirmed", "completed", "cancelled")}


@dataclass(frozen=True)
class Doctor:
    id: int
    name: str
    specialty: str


@dataclass(frozen=True)
class Appointment:
    id: int
    date_time: str   # 'YYYY-MM-DD HH:MM'
    status: str      # pending, confirmed, completed or cancelled
    with_name: str   # the doctor's name for a patient, the patient's name for a doctor


def get_doctors(store):
    return [Doctor(*row) for row in store.list_doctors()]


def make_slots(start, end):
    """'09:00', '10:30' -> ['09:00', '09:30', '10:00']"""
    slots = []
    minutes = int(start[:2]) * 60 + int(start[3:])
    stop = int(end[:2]) * 60 + int(end[3:])
    while minutes + SLOT_MINUTES <= stop:
        slots.append(f"{minutes // 60:02d}:{minutes % 60:02d}")
        minutes += SLOT_MINUTES
    return slots


def working_slots(store, doctor_id, day):
    """Every slot in the doctor's working hours on a day (a date)."""
    slots = []
    for start, end in store.working_hours(doctor_id, day.weekday()):
        slots += make_slots(start, end)
    return slots


def is_past(day, time, now=None):
    return f"{day.isoformat()} {time}" <= (now or datetime.now()).strftime("%Y-%m-%d %H:%M")


def available_slots(store, doctor_id, day, now=None):
    """Free times for a doctor on a day: in working hours, not booked, not past."""
    taken = store.booked_times(doctor_id, day.isoformat())
    return [t for t in working_slots(store, doctor_id, day)
            if t not in taken and not is_past(day, t, now)]


def book_appointment(store, user_id, doctor_id, day, time, now=None):
    """Book a slot for a patient. Raises ValueError with a message for the user,
    or SlotTaken (also a ValueError) when someone already booked that time."""
    if is_past(day, time, now):
        raise ValueError("That time has already passed.")
    if time not in working_slots(store, doctor_id, day):
        raise ValueError("The doctor does not work at that time.")
    return store.book_appointment(user_id, doctor_id, f"{day.isoformat()} {time}")


def get_appointments(store, identity):
    """The signed-in patient's or doctor's appointments, in time order."""
    return [Appointment(*row) for row in store.list_appointments(identity.id, identity.role)]


def change_status(store, identity, appointment_id, new_status):
    """A patient can cancel; a doctor can confirm, complete or cancel."""
    if new_status not in ALLOWED.get(identity.role, ()):
        raise ValueError(f"You cannot set an appointment to {new_status}.")
    row = store.appointment(appointment_id)   # (patient user_id, doctor_id, status)
    if not row or str(row[0] if identity.role == "Patient" else row[1]) != str(identity.id):
        raise LookupError("That appointment is not yours.")
    if row[2] in ("completed", "cancelled"):
        raise ValueError(f"This appointment is already {row[2]}.")
    store.set_appointment_status(appointment_id, new_status)
