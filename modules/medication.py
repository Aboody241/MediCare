# Medication module (FR-02)
# Checks what the patient typed, then saves and reads medicines through the SQLite store.
import re
from dataclasses import dataclass
from datetime import date

STATUSES = ("All", "Active", "Upcoming", "Finished")
MAX_TIMES = 8


@dataclass(frozen=True)
class Medicine:
    id: int
    name: str
    dosage: str
    times: tuple
    start_date: str
    end_date: str
    instructions: str

    def status(self, today=None):
        today = (today or date.today()).isoformat()
        if self.start_date > today:
            return "Upcoming"
        if self.end_date and self.end_date < today:
            return "Finished"
        return "Active"


def parse_date(text, label):
    try:
        return date.fromisoformat(text.strip())
    except ValueError:
        raise ValueError(f"{label} must be a date like 2026-12-31.") from None


def parse_times(text):
    """'8:00, 20:30' -> ('08:00', '20:30'): 24-hour times, sorted, no duplicates."""
    times = set()
    for part in text.replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        match = re.fullmatch(r"(\d{1,2}):(\d{2})", part)
        if not match or int(match[1]) > 23 or int(match[2]) > 59:
            raise ValueError(f'"{part}" is not a time. Use 24-hour times like 08:00, 20:30.')
        times.add(f"{int(match[1]):02d}:{match[2]}")
    if not times:
        raise ValueError("Enter at least one time, like 08:00.")
    if len(times) > MAX_TIMES:
        raise ValueError(f"Use at most {MAX_TIMES} times a day.")
    return tuple(sorted(times))


def validate(name, dosage, times, start_date, end_date="", instructions=""):
    """Return cleaned values or raise ValueError with a message for the user."""
    name, dosage, instructions = name.strip(), dosage.strip(), instructions.strip()
    if not name:
        raise ValueError("Enter the medicine name.")
    if len(name) > 100:
        raise ValueError("Medicine name is too long (100 characters at most).")
    if not dosage:
        raise ValueError("Enter the dosage, like 500 mg or 1 tablet.")
    if len(dosage) > 50:
        raise ValueError("Dosage is too long (50 characters at most).")
    if len(instructions) > 300:
        raise ValueError("Instructions are too long (300 characters at most).")
    start = parse_date(start_date, "Start date")
    end = parse_date(end_date, "End date") if end_date.strip() else None
    if end and end < start:
        raise ValueError("End date cannot be before the start date.")
    return (name, dosage, parse_times(times), start.isoformat(),
            end.isoformat() if end else None, instructions or None)


def add_medicine(store, user_id, name, dosage, times, start_date, end_date="", instructions=""):
    """Validate and save a medicine for the signed-in patient. Returns its id."""
    return store.add_medication(user_id, *validate(name, dosage, times, start_date, end_date, instructions))


def get_medicines(store, user_id, search="", status="All", today=None):
    """The patient's medicines, filtered by text in the name/dosage and by status."""
    if status not in STATUSES:
        raise ValueError("Unknown status filter.")
    rows = store.list_medications(user_id, search.strip(), status, (today or date.today()).isoformat())
    return [Medicine(row[0], row[1], row[2], tuple(sorted(row[6].split(","))) if row[6] else (),
                     row[4] or "", row[5] or "", row[3] or "") for row in rows]


def mark_dose_taken(medicine_id):
    """Mark a dose as taken. (Not built yet)"""
    pass
