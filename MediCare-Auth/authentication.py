"""Email/password verification and the signed-in user's in-memory session."""
import hashlib
import hmac
import secrets
import re
from dataclasses import dataclass
from user_store import ROLES, UserStore

ROUNDS = 600_000


def digest(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ROUNDS).hex()


def hash_password(password):
    salt = secrets.token_bytes(16)
    return f"pbkdf2_sha256${ROUNDS}${salt.hex()}${digest(password, salt)}"


def matches(password, encoded):
    try:
        method, rounds, salt, expected = encoded.split("$")
        return (method == "pbkdf2_sha256" and rounds == str(ROUNDS)
                and hmac.compare_digest(digest(password, bytes.fromhex(salt)), expected))
    except (TypeError, ValueError):
        return False


@dataclass(frozen=True)
class Identity:
    id: str
    email: str
    role: str


class Auth:
    def __init__(self, store: UserStore):
        self.store = store
        self.current = None

    def start_google_session(self, subject, email):
        # Called only after the provider verifies the token. Never link by email.
        user = self.store.google_user(subject, email)
        if user is None or user.role not in ROLES:
            raise ValueError("Account unavailable.")
        self.current = Identity(user.id, user.email, user.role)
        return self.current

    def register_patient(self, email, password):
        email = email.strip().casefold()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise ValueError("Enter a valid email address.")
        if len(password) < 8 or not password.strip():
            raise ValueError("Use a password with at least 8 characters.")
        self.store.create_user(email, "Patient", hash_password(password))

    def sign_in(self, email, password):
        self.sign_out()
        user = self.store.get_user_by_email(email)
        if user and matches(password, user.password_hash) and user.role in ROLES:
            self.current = Identity(user.id, user.email, user.role)
        return self.current

    def sign_out(self):
        self.current = None
