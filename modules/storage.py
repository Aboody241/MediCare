"""SQLite adapter for the team's database branch."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from modules.user_store import DuplicateEmail, ROLES, StoreUnavailable, User


class SlotTaken(ValueError):
    def __init__(self):
        super().__init__("Sorry, that time was just booked. Please choose another time.")


SCHEMA_FILE = Path(__file__).resolve().parent.parent / "database" / "schema.sql"

# Copying rows from an older database. Each column is copied from the old column of the
# same name, else from its RENAMED source; FILLS gives the value when it is empty or missing.
# Any other column only in the new schema takes its default.
RENAMED = {("users", "email"): "username"}  # older schemas kept the email in username
# Demo doctors: (email, name, specialty, (working days, start, end)); 0 = Monday ... 6 = Sunday
DEMO_DOCTORS = (("doctor@medicare.example", "Dr. Sara Hassan", "General Practice", ((6, 0, 1, 2, 3), "09:00", "13:00")),
                ("cardio@medicare.example", "Dr. Omar Farouk", "Cardiology", ((0, 2, 5), "16:00", "20:00")),
                ("derma@medicare.example", "Dr. Mona Adel", "Dermatology", ((1, 3, 6), "11:00", "15:00")))
# Demo prescriptions for the demo patient, written by the first demo doctor: (details, date)
DEMO_PRESCRIPTIONS = (("Metformin 500 mg, one tablet twice a day", "2026-11-01"),
                      ("Atorvastatin 20 mg, one tablet at night", "2026-10-15"))
FILLS = {("medications", "dosage"): "''", ("medications", "start_date"): "date('now')"}


def run_schema(db):
    statement = ""
    for line in SCHEMA_FILE.read_text().splitlines(True):
        statement += line
        if sqlite3.complete_statement(statement):
            db.execute(statement)
            statement = ""


def schema_objects(db):
    """{(type, name): CREATE sql} of the tables, indexes and triggers in a database."""
    return {(kind, name): sql for kind, name, sql in db.execute(
        "SELECT type, name, sql FROM sqlite_master WHERE type IN ('table','index','trigger')"
        " AND sql IS NOT NULL AND name NOT LIKE 'sqlite_%'")}


class SQLiteStore:
    def __init__(self, path, seed_demo=False):
        self.path = path
        with self.connection() as db:
            db.execute("PRAGMA foreign_keys=OFF")  # only while the tables are rebuilt
            db.execute("BEGIN IMMEDIATE")
            is_new = not db.execute("SELECT 1 FROM sqlite_master WHERE name='users'").fetchone()
            self.upgrade(db)
            if is_new and seed_demo:
                from modules.authentication import hash_password
                for role in ROLES:
                    self.insert(db, role.lower() + "@medicare.example", role, hash_password("ClinicDemo!42"))
            if seed_demo:
                self.seed_demo_doctors(db)
                self.seed_demo_prescriptions(db)

    @staticmethod
    def seed_demo_doctors(db):
        """Add demo doctors with working hours, once (when no doctor has hours yet)."""
        if db.execute("SELECT 1 FROM doctor_schedule").fetchone():
            return
        from modules.authentication import hash_password
        for email, name, specialty, hours in DEMO_DOCTORS:
            row = db.execute("SELECT user_id FROM users WHERE email=?", (email,)).fetchone()
            doctor_id = row[0] if row else SQLiteStore.insert(
                db, email, "Doctor", hash_password("ClinicDemo!42")).id
            db.execute("UPDATE doctors SET full_name=?, specialty=? WHERE doctor_id=?",
                       (name, specialty, doctor_id))
            for day in hours[0]:
                db.execute("INSERT INTO doctor_schedule(doctor_id, day_of_week, start_time, end_time)"
                           " VALUES(?,?,?,?)", (doctor_id, day, hours[1], hours[2]))

    @staticmethod
    def seed_demo_prescriptions(db):
        """Give the demo patient two prescriptions, once (when there are no prescriptions yet)."""
        if db.execute("SELECT 1 FROM prescriptions").fetchone():
            return
        patient = db.execute("""SELECT p.patient_id FROM patients p JOIN users u ON u.user_id = p.user_id
                                WHERE u.email = 'patient@medicare.example'""").fetchone()
        doctor = db.execute("SELECT user_id FROM users WHERE email=?", (DEMO_DOCTORS[0][0],)).fetchone()
        if patient and doctor:
            for details, day in DEMO_PRESCRIPTIONS:
                db.execute("INSERT INTO prescriptions(patient_id, doctor_id, prescription_details,"
                           " prescription_date) VALUES(?,?,?,?)", (patient[0], doctor[0], details, day))

    @staticmethod
    def upgrade(db):
        """Make the database match schema.sql (safe to run every start).

        When any table, index or trigger differs from schema.sql, every table is rebuilt from
        it and the old rows are copied over; rows that break the new rules are left out."""
        reference = sqlite3.connect(":memory:")
        run_schema(reference)
        wanted = schema_objects(reference)
        reference.close()
        current = schema_objects(db)
        if current != wanted:
            for kind, name in current:
                if kind in ("index", "trigger"):
                    db.execute(f'DROP {kind.upper()} IF EXISTS "{name}"')
            old_tables = [name for kind, name in current if kind == "table"]
            for name in old_tables:
                db.execute(f'ALTER TABLE "{name}" RENAME TO "old_{name}"')
            run_schema(db)
            for kind, table in wanted:
                if kind != "table" or table not in old_tables:
                    continue
                old = {row[1] for row in db.execute(f'PRAGMA table_info("old_{table}")')}
                pairs = []
                for (column,) in db.execute(f'SELECT name FROM pragma_table_info("{table}")'):
                    source = column if column in old else RENAMED.get((table, column))
                    fill = FILLS.get((table, column))
                    if source not in old:
                        source = None
                    if source and fill:
                        pairs.append((column, f'COALESCE("{source}", {fill})'))
                    elif source or fill:
                        pairs.append((column, f'"{source}"' if source else fill))
                if pairs:
                    # Newest rows first, so a later duplicate (like a re-logged dose) wins.
                    db.execute(f'INSERT OR IGNORE INTO "{table}" ({",".join(c for c, _ in pairs)})'
                               f' SELECT {",".join(e for _, e in pairs)} FROM "old_{table}"'
                               f' ORDER BY rowid DESC')
            for name in old_tables:
                db.execute(f'DROP TABLE "old_{name}"')
        # Every patient and doctor account needs its own row (older databases had none).
        db.execute("""INSERT INTO patients(user_id, name)
                      SELECT user_id, email FROM users
                      WHERE role = 'patient' AND user_id NOT IN (SELECT user_id FROM patients)""")
        db.execute("""INSERT INTO doctors(doctor_id, full_name)
                      SELECT user_id, email FROM users
                      WHERE role = 'doctor' AND user_id NOT IN (SELECT doctor_id FROM doctors)""")
        if current != wanted:  # drop copied rows that point at something that no longer exists
            for table, rowid, *_ in db.execute("PRAGMA foreign_key_check").fetchall():
                db.execute(f'DELETE FROM "{table}" WHERE rowid=?', (rowid,))

    @contextmanager
    def connection(self):
        db = None
        try:
            db = sqlite3.connect(self.path)
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                yield db
        except sqlite3.Error as error:
            raise StoreUnavailable("SQLite user store unavailable.") from error
        finally:
            if db is not None:
                db.close()

    @staticmethod
    def record(row):
        if row:
            user_id, email, role, encoded = row
            return User(str(user_id), email, role.capitalize(), encoded)

    def get_user_by_email(self, email):
        with self.connection() as db:
            rows = db.execute("SELECT user_id,email,role,password_hash FROM users WHERE email=?",
                              (email.strip().casefold(),)).fetchmany(2)
            return self.record(rows[0]) if len(rows) == 1 else None

    def get_user_by_id(self, user_id):
        with self.connection() as db:
            return self.record(db.execute("SELECT user_id,email,role,password_hash FROM users WHERE user_id=?",
                                          (user_id,)).fetchone())

    @staticmethod
    def insert(db, email, role, password_hash):
        email = email.strip().casefold()
        if not email or role not in ROLES or not password_hash:
            raise ValueError("Email, supported role and hash required.")
        if db.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            raise DuplicateEmail(email)
        cur = db.execute("INSERT INTO users(email,role,password_hash) VALUES(?,?,?)",
                         (email, role.lower(), password_hash))
        if role == "Patient":
            db.execute("INSERT INTO patients(user_id, name) VALUES(?,?)", (cur.lastrowid, email))
        elif role == "Doctor":
            db.execute("INSERT INTO doctors(doctor_id, full_name) VALUES(?,?)", (cur.lastrowid, email))
        return User(str(cur.lastrowid), email, role, password_hash)

    def create_user(self, email, role, password_hash):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            return self.insert(db, email, role, password_hash)

    # ---- FR-02 medications (values are validated in modules/medication.py) ----

    @staticmethod
    def patient_id(db, user_id):
        row = db.execute("SELECT patient_id FROM patients WHERE user_id=?", (user_id,)).fetchone()
        if not row:
            raise PermissionError("Only patient accounts have a medicine list.")
        return row[0]

    def add_medication(self, user_id, name, dosage, times, start_date, end_date, instructions):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            cur = db.execute(
                "INSERT INTO medications(patient_id,name,dosage,instructions,start_date,end_date)"
                " VALUES(?,?,?,?,?,?)",
                (self.patient_id(db, user_id), name, dosage, instructions, start_date, end_date))
            db.executemany("INSERT INTO medication_times(medication_id,dose_time) VALUES(?,?)",
                           [(cur.lastrowid, t) for t in times])
            return cur.lastrowid

    def list_medications(self, user_id, search="", status="All", today=""):
        """Rows of (id, name, dosage, instructions, start, end, "HH:MM,HH:MM") for one patient."""
        sql = ["""SELECT m.medication_id, m.name, m.dosage, m.instructions, m.start_date, m.end_date,
                         GROUP_CONCAT(t.dose_time, ',')
                  FROM medications m LEFT JOIN medication_times t ON t.medication_id = m.medication_id
                  WHERE m.patient_id = ?"""]
        with self.connection() as db:
            params = [self.patient_id(db, user_id)]
            if search:
                pattern = "%" + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
                sql.append("AND (m.name LIKE ? ESCAPE '\\' OR m.dosage LIKE ? ESCAPE '\\')")
                params += [pattern, pattern]
            if status == "Active":
                sql.append("AND m.start_date <= ? AND (m.end_date IS NULL OR m.end_date >= ?)")
                params += [today, today]
            elif status == "Upcoming":
                sql.append("AND m.start_date > ?")
                params.append(today)
            elif status == "Finished":
                sql.append("AND m.end_date < ?")
                params.append(today)
            sql.append("GROUP BY m.medication_id ORDER BY m.name COLLATE NOCASE, m.medication_id")
            return db.execute(" ".join(sql), params).fetchall()

    # ---- FR-03 dose reminders (values are checked in modules/reminders.py) ----

    def doses_for_day(self, user_id, day):
        """Rows of (medication_id, name, dosage, instructions, "HH:MM", logged status or None)
        for every dose time of the patient's medicines that are active on day."""
        with self.connection() as db:
            return db.execute(
                """SELECT m.medication_id, m.name, m.dosage, m.instructions, t.dose_time, l.status
                   FROM medications m
                   JOIN medication_times t ON t.medication_id = m.medication_id
                   LEFT JOIN dose_logs l ON l.medication_id = m.medication_id
                                        AND l.dose_time = ? || ' ' || t.dose_time
                   WHERE m.patient_id = ? AND m.start_date <= ? AND (m.end_date IS NULL OR m.end_date >= ?)
                   ORDER BY t.dose_time, m.name COLLATE NOCASE, m.medication_id""",
                (day, self.patient_id(db, user_id), day, day)).fetchall()

    def log_dose(self, user_id, medication_id, dose_time, status, logged_at):
        """Save or change the log of one scheduled dose ('YYYY-MM-DD HH:MM')."""
        day, clock = dose_time.split(" ")
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            scheduled = db.execute(
                """SELECT 1 FROM medications m JOIN medication_times t ON t.medication_id = m.medication_id
                   WHERE m.medication_id = ? AND m.patient_id = ? AND t.dose_time = ?
                     AND m.start_date <= ? AND (m.end_date IS NULL OR m.end_date >= ?)""",
                (medication_id, self.patient_id(db, user_id), clock, day, day)).fetchone()
            if not scheduled:
                raise LookupError("That dose is not on your schedule.")
            db.execute("""INSERT INTO dose_logs(medication_id, dose_time, status, logged_at) VALUES(?,?,?,?)
                          ON CONFLICT(medication_id, dose_time)
                          DO UPDATE SET status = excluded.status, logged_at = excluded.logged_at""",
                       (medication_id, dose_time, status, logged_at))

    # ---- FR-04 appointments (values are checked in modules/appointment.py) ----

    def list_doctors(self):
        """Rows of (doctor_id, full_name, specialty)."""
        with self.connection() as db:
            return db.execute("SELECT doctor_id, full_name, IFNULL(specialty, '') FROM doctors"
                              " ORDER BY full_name").fetchall()

    def working_hours(self, doctor_id, day_of_week):
        """Rows of (start, end) for one doctor on one weekday."""
        with self.connection() as db:
            return db.execute("SELECT start_time, end_time FROM doctor_schedule"
                              " WHERE doctor_id=? AND day_of_week=?", (doctor_id, day_of_week)).fetchall()

    def booked_times(self, doctor_id, day):
        """'HH:MM' of the doctor's appointments on a day that are not cancelled."""
        with self.connection() as db:
            rows = db.execute("SELECT date_time FROM appointments WHERE doctor_id=?"
                              " AND status<>'cancelled' AND date_time LIKE ?", (doctor_id, day + " %"))
            return [row[0][11:] for row in rows]

    def book_appointment(self, user_id, doctor_id, date_time):
        with self.connection() as db:
            try:
                cur = db.execute("INSERT INTO appointments(patient_id, doctor_id, date_time) VALUES(?,?,?)",
                                 (self.patient_id(db, user_id), doctor_id, date_time))
            except sqlite3.IntegrityError:  # uq_appointments_doctor_slot: the slot is taken
                raise SlotTaken() from None
            return cur.lastrowid

    def list_appointments(self, user_id, role):
        """Rows of (id, date_time, status, the other person's name) in time order."""
        with self.connection() as db:
            if role == "Patient":
                return db.execute("""SELECT a.appointment_id, a.date_time, a.status, d.full_name
                                     FROM appointments a JOIN doctors d ON d.doctor_id = a.doctor_id
                                     WHERE a.patient_id = ? ORDER BY a.date_time""",
                                  (self.patient_id(db, user_id),)).fetchall()
            return db.execute("""SELECT a.appointment_id, a.date_time, a.status, p.name
                                 FROM appointments a JOIN patients p ON p.patient_id = a.patient_id
                                 WHERE a.doctor_id = ? ORDER BY a.date_time""", (user_id,)).fetchall()

    def appointment(self, appointment_id):
        """(patient's user_id, doctor_id, status) or None."""
        with self.connection() as db:
            return db.execute("""SELECT p.user_id, a.doctor_id, a.status
                                 FROM appointments a JOIN patients p ON p.patient_id = a.patient_id
                                 WHERE a.appointment_id = ?""", (appointment_id,)).fetchone()

    def set_appointment_status(self, appointment_id, status):
        with self.connection() as db:
            db.execute("UPDATE appointments SET status=? WHERE appointment_id=?", (status, appointment_id))

    # ---- FR-05 prescription renewal (values are checked in modules/renewal.py) ----

    def list_prescriptions(self, user_id):
        """Rows of (id, details, date, doctor's name, latest request status, rejection reason)."""
        with self.connection() as db:
            return db.execute(
                """SELECT p.prescription_id, p.prescription_details, IFNULL(p.prescription_date, ''),
                          d.full_name, IFNULL(r.request_status, ''), IFNULL(r.rejection_reason, '')
                   FROM prescriptions p
                   JOIN doctors d ON d.doctor_id = p.doctor_id
                   LEFT JOIN renewal_requests r ON r.request_id =
                       (SELECT MAX(request_id) FROM renewal_requests WHERE prescription_id = p.prescription_id)
                   WHERE p.patient_id = ? ORDER BY p.prescription_id""",
                (self.patient_id(db, user_id),)).fetchall()

    def prescription(self, prescription_id):
        """(patient's user_id, latest request status or None) or None."""
        with self.connection() as db:
            return db.execute(
                """SELECT pt.user_id, (SELECT request_status FROM renewal_requests
                                       WHERE prescription_id = p.prescription_id
                                       ORDER BY request_id DESC LIMIT 1)
                   FROM prescriptions p JOIN patients pt ON pt.patient_id = p.patient_id
                   WHERE p.prescription_id = ?""", (prescription_id,)).fetchone()

    def add_renewal_request(self, prescription_id):
        with self.connection() as db:
            cur = db.execute("""INSERT INTO renewal_requests(prescription_id, patient_id)
                                SELECT prescription_id, patient_id FROM prescriptions
                                WHERE prescription_id = ?""", (prescription_id,))
            return cur.lastrowid

    def pending_renewals(self, doctor_id):
        """Rows of (request_id, patient's name, prescription details, requested_at), oldest first."""
        with self.connection() as db:
            return db.execute(
                """SELECT r.request_id, pt.name, p.prescription_details, r.requested_at
                   FROM renewal_requests r
                   JOIN prescriptions p ON p.prescription_id = r.prescription_id
                   JOIN patients pt ON pt.patient_id = r.patient_id
                   WHERE p.doctor_id = ? AND r.request_status = 'pending'
                   ORDER BY r.request_id""", (doctor_id,)).fetchall()

    def renewal_request(self, request_id):
        """(doctor_id of the prescription, status) or None."""
        with self.connection() as db:
            return db.execute("""SELECT p.doctor_id, r.request_status FROM renewal_requests r
                                 JOIN prescriptions p ON p.prescription_id = r.prescription_id
                                 WHERE r.request_id = ?""", (request_id,)).fetchone()

    def decide_renewal(self, request_id, doctor_id, status, reason, new_date):
        """Save the doctor's answer. new_date (when approved) becomes the prescription's date."""
        with self.connection() as db:
            db.execute("""UPDATE renewal_requests SET request_status=?, reviewed_by=?, rejection_reason=?,
                          decided_at=datetime('now') WHERE request_id=?""",
                       (status, doctor_id, reason, request_id))
            if new_date:
                db.execute("""UPDATE prescriptions SET prescription_date=? WHERE prescription_id =
                              (SELECT prescription_id FROM renewal_requests WHERE request_id=?)""",
                           (new_date, request_id))

    # ---- dashboard numbers ----

    def count_users(self, role=None):
        """How many accounts there are, of one role ('patient', 'doctor', 'admin') or in all."""
        with self.connection() as db:
            if role:
                return db.execute("SELECT COUNT(*) FROM users WHERE role=?", (role,)).fetchone()[0]
            return db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
