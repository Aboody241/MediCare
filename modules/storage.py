"""SQLite adapter for the team's database branch."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from modules.user_store import DuplicateEmail, ROLES, StoreUnavailable, User


class SQLiteStore:
    def __init__(self, path, seed_demo=False):
        self.path = path
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='users'").fetchone():
                schema = (Path(__file__).resolve().parent.parent / "database" / "schema.sql").read_text()
                statement = ""
                for line in schema.splitlines(True):
                    statement += line
                    if sqlite3.complete_statement(statement):
                        db.execute(statement)
                        statement = ""
                if seed_demo:
                    from modules.authentication import hash_password
                    for role in ROLES:
                        db.execute("INSERT INTO users(username,password_hash,role) VALUES(?,?,?)",
                                   (role.lower()+"@medicare.example", hash_password("ClinicDemo!42"), role.lower()))
            self.upgrade(db)

    @staticmethod
    def upgrade(db):
        """Bring databases made from an older schema.sql up to date (safe to run every start)."""
        columns = {row[1] for row in db.execute("PRAGMA table_info(medications)")}
        for column, definition in (("dosage", "TEXT NOT NULL DEFAULT ''"),
                                   ("start_date", "TEXT"), ("end_date", "TEXT")):
            if column not in columns:
                db.execute(f"ALTER TABLE medications ADD COLUMN {column} {definition}")
        db.execute("""CREATE TABLE IF NOT EXISTS medication_times (
            time_id INTEGER PRIMARY KEY AUTOINCREMENT,
            medication_id INTEGER NOT NULL,
            dose_time TEXT NOT NULL,
            UNIQUE (medication_id, dose_time),
            FOREIGN KEY (medication_id) REFERENCES medications(medication_id) ON DELETE CASCADE)""")
        db.execute("CREATE INDEX IF NOT EXISTS idx_medication_times_medication_id"
                   " ON medication_times(medication_id)")
        # FR-03 dose logs: older databases may lack the table, logged_at, or the one-log-per-dose index.
        db.execute("""CREATE TABLE IF NOT EXISTS dose_logs (
            dose_log_id INTEGER PRIMARY KEY AUTOINCREMENT,
            medication_id INTEGER NOT NULL,
            dose_time TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('taken', 'skipped')),
            logged_at TEXT,
            FOREIGN KEY (medication_id) REFERENCES medications(medication_id) ON DELETE CASCADE)""")
        if "logged_at" not in {row[1] for row in db.execute("PRAGMA table_info(dose_logs)")}:
            db.execute("ALTER TABLE dose_logs ADD COLUMN logged_at TEXT")
        db.execute("""DELETE FROM dose_logs WHERE dose_log_id NOT IN
                      (SELECT MAX(dose_log_id) FROM dose_logs GROUP BY medication_id, dose_time)""")
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_dose_logs_dose ON dose_logs(medication_id, dose_time)")
        # Every patient account needs a patients row (older databases and demo seeds had none).
        db.execute("""INSERT INTO patients(user_id, name)
                      SELECT user_id, username FROM users
                      WHERE role = 'patient' AND user_id NOT IN (SELECT user_id FROM patients)""")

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
            user_id, username, role, encoded = row
            return User(str(user_id), username, role.capitalize(), encoded)

    def get_user_by_email(self, email):
        with self.connection() as db:
            rows = db.execute("SELECT user_id,username,role,password_hash FROM users WHERE username=? COLLATE NOCASE",
                              (email.strip().casefold(),)).fetchmany(2)
            return self.record(rows[0]) if len(rows) == 1 else None

    def get_user_by_id(self, user_id):
        with self.connection() as db:
            return self.record(db.execute("SELECT user_id,username,role,password_hash FROM users WHERE user_id=?",
                                          (user_id,)).fetchone())

    @staticmethod
    def insert(db, email, role, password_hash):
        email = email.strip().casefold()
        if not email or role not in ROLES or not password_hash:
            raise ValueError("Email, supported role and hash required.")
        if db.execute("SELECT 1 FROM users WHERE username=? COLLATE NOCASE", (email,)).fetchone():
            raise DuplicateEmail(email)
        cur = db.execute("INSERT INTO users(username,role,password_hash) VALUES(?,?,?)",
                         (email, role.lower(), password_hash))
        if role == "Patient":
            db.execute("INSERT INTO patients(user_id, name) VALUES(?,?)", (cur.lastrowid, email))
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
