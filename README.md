# MediCare

Healthcare & medicine reminder desktop app (CET111 project). Python + CustomTkinter + SQLite.

## Project layout

```
main.py              Start here: opens the login window
requirements.txt
assets/              Logos used by the GUI
database/schema.sql  SQLite schema (team database design)
gui/
  login.py           Sign-in and create-account screens (App window)
  dashboard.py       Role-based dashboard with sidebar, opened after sign-in
  medicines.py       Patient "My Medicines" page: add, list, search and filter
modules/
  authentication.py  Password hashing (PBKDF2), sign in / sign out, patient registration
  authorization.py   Role permission checks
  user_store.py      User model and in-memory store (used by tests)
  storage.py         SQLite store; creates tables from database/schema.sql
  medication.py      Medicine input checks, add and list (FR-02)
  reminders.py       (stub) dose reminders
  appointment.py     (stub) booking and double-booking check
  medical_records.py (stub) records and prescription renewals
  dashboard_reports.py (stub) numbers for the dashboard cards
tests/               test_auth.py, test_medication.py
```

Each module owner works inside their file in `modules/` and its page in `gui/dashboard.py`.

## Run

Use Python 3.10+ with Tk (`python -m tkinter` should open a small window).

macOS / Linux:
```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

Windows:
```bat
py -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -r requirements.txt
python main.py
```

Run tests from the project folder: `python -m unittest discover -s tests -t . -v`

## Demo accounts

The first launch creates `medicare-demo.sqlite3` next to `main.py` and adds three demo accounts:
`admin@medicare.example`, `doctor@medicare.example`, `patient@medicare.example`, all with the password `ClinicDemo!42`.
After sign-in each role sees its own sidebar. "Create an account" always makes a Patient.
Database files are ignored by Git. An older database file is upgraded automatically on start
(new medication columns, the `medication_times` table, and a `patients` row for every patient account).

To use another SQLite file instead, set `MEDICARE_DB_PATH` to its path (no demo accounts are added then).
