"""SQLite adapter for the team's database branch."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from modules.user_store import DuplicateEmail, ROLES, StoreUnavailable, User


SCHEMA_FILE = Path(__file__).resolve().parent.parent / "database" / "schema.sql"

# Copying rows from an older database. Each column is copied from the old column of the
# same name, else from its RENAMED source; FILLS gives the value when it is empty or missing.
# Any other column only in the new schema takes its default.
RENAMED = {("users", "email"): "username"}  # older schemas kept the email in username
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
