# Reminders module (FR-03)
# Works out which of today's doses are due and logs a dose as taken or skipped.
from dataclasses import dataclass
from datetime import datetime

LOG_STATUSES = ("taken", "skipped")
SNOOZE_MINUTES = 10


@dataclass(frozen=True)
class Dose:
    medication_id: int
    name: str
    dosage: str
    instructions: str
    day: str      # YYYY-MM-DD
    time: str     # HH:MM, 24-hour
    status: str   # "taken", "skipped", "due" (time has come, not logged yet) or "upcoming"

    @property
    def key(self):
        """The value saved in dose_logs.dose_time, e.g. '2026-12-17 08:00'."""
        return f"{self.day} {self.time}"


def todays_doses(store, user_id, now=None):
    """Every dose of the patient's active medicines for today, in time order."""
    now = now or datetime.now()
    day, clock = now.date().isoformat(), now.strftime("%H:%M")
    return [Dose(med_id, name, dosage, instructions or "", day, time,
                 status or ("due" if time <= clock else "upcoming"))
            for med_id, name, dosage, instructions, time, status in store.doses_for_day(user_id, day)]


def due_doses(store, user_id, now=None):
    """Today's doses whose time has come and that the patient has not logged yet."""
    return [dose for dose in todays_doses(store, user_id, now) if dose.status == "due"]


def log_dose(store, user_id, medication_id, dose_key, status, now=None):
    """Save a dose as 'taken' or 'skipped'. Logging again changes the earlier answer."""
    if status not in LOG_STATUSES:
        raise ValueError("A dose can only be logged as taken or skipped.")
    try:
        when = datetime.strptime(dose_key, "%Y-%m-%d %H:%M")
    except ValueError:
        raise ValueError("Unknown dose time.") from None
    now = now or datetime.now()
    if when > now:
        raise ValueError("This dose is not due yet.")
    store.log_dose(user_id, medication_id, dose_key, status, now.isoformat(timespec="seconds"))
