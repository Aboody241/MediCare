"""Proposed database boundary and disposable in-memory implementation."""
from dataclasses import dataclass
from typing import Protocol
from uuid import uuid4

ROLES = ("Admin", "Doctor", "Patient")


@dataclass(frozen=True)
class User:
    id: str
    email: str
    role: str
    password_hash: str


class DuplicateEmail(ValueError):
    pass


class StoreUnavailable(RuntimeError):
    """Adapters translate database outages into this exception."""


class UserStore(Protocol):
    def google_user(self, subject: str, email: str) -> User: ...
    def get_user_by_email(self, email: str) -> User | None: ...
    def get_user_by_id(self, user_id: str) -> User | None: ...
    def create_user(self, email: str, role: str, password_hash: str) -> User: ...


class MemoryStore:
    def __init__(self):
        self.users = {}
        self.google_ids = {}

    def google_user(self, subject, email):
        if subject not in self.google_ids:
            self.google_ids[subject] = self.create_user(email, "Patient", "external-google").id
        return self.users[self.google_ids[subject]]

    def get_user_by_email(self, email):
        key = email.strip().casefold()
        return next((u for u in self.users.values() if u.email == key), None)

    def get_user_by_id(self, user_id):
        return self.users.get(user_id)

    def create_user(self, email, role, password_hash):
        email = email.strip().casefold()
        if not email or role not in ROLES or not password_hash:
            raise ValueError("Email, supported role and password hash required.")
        if self.get_user_by_email(email):
            raise DuplicateEmail(email)
        user = User(str(uuid4()), email, role, password_hash)
        self.users[user.id] = user
        return user
