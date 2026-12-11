"""SQLite adapter for the team's database branch."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from user_store import DuplicateEmail, ROLES, StoreUnavailable, User


class SQLiteStore:
    def __init__(self, path, seed_demo=False):
        self.path = path
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='users'").fetchone():
                schema = (Path(__file__).parent / "assets/team_schema.sql").read_text()
                statement = ""
                for line in schema.splitlines(True):
                    statement += line
                    if sqlite3.complete_statement(statement):
                        db.execute(statement)
                        statement = ""
                if seed_demo:
                    from authentication import hash_password
                    for role in ROLES:
                        db.execute("INSERT INTO users(username,password_hash,role) VALUES(?,?,?)",
                                   (role.lower()+"@medicare.example", hash_password("ClinicDemo!42"), role.lower()))
            db.execute("""CREATE TABLE IF NOT EXISTS auth_google_users (
                       subject TEXT PRIMARY KEY, user_id INTEGER NOT NULL UNIQUE
                       REFERENCES users(user_id) ON DELETE CASCADE)""")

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
        return User(str(cur.lastrowid), email, role, password_hash)

    def create_user(self, email, role, password_hash):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            return self.insert(db, email, role, password_hash)

    def google_user(self, subject, email):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("""SELECT u.user_id,username,role,password_hash FROM users u
                             JOIN auth_google_users g ON g.user_id=u.user_id WHERE g.subject=?""",
                             (subject,)).fetchone()
            if row:
                return self.record(row)
            user = self.insert(db, email, "Patient", "external-google")
            db.execute("INSERT INTO auth_google_users VALUES(?,?)", (subject, user.id))
            return user
