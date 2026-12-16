import unittest
from unittest.mock import Mock
from modules.authentication import Auth, hash_password
from modules.authorization import can_view_setup, view_setup
from modules.user_store import DuplicateEmail, MemoryStore, ROLES, User


class AuthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = MemoryStore()
        cls.encoded = hash_password("test password")
        for role in ROLES:
            cls.store.create_user(role + "@demo.example", role, cls.encoded)

    def setUp(self):
        self.auth = Auth(self.store)

    def test_all_roles_and_action(self):
        for role in ROLES:
            with self.subTest(role=role):
                identity = self.auth.sign_in(" " + role + "@demo.example ", "test password")
                self.assertEqual(identity.role, role)
                self.assertEqual(can_view_setup(identity), role == "Admin")
                if role == "Admin":
                    self.assertIn("administrator", view_setup(self.auth))
                else:
                    with self.assertRaises(PermissionError):
                        view_setup(self.auth)

    def test_bad_credentials_clear_session(self):
        for email in ["admin@demo.example", "unknown@demo.example"]:
            self.auth.sign_in("admin@demo.example", "test password")
            self.assertIsNone(self.auth.sign_in(email, "wrong"))
            self.assertIsNone(self.auth.current)

    def test_unknown_role_from_adapter(self):
        store = Mock()
        store.get_user_by_email.return_value = User("x", "x@demo.example", "Other", self.encoded)
        self.assertIsNone(Auth(store).sign_in("x@demo.example", "test password"))

    def test_logout(self):
        self.auth.sign_in("admin@demo.example", "test password")
        self.auth.sign_out()
        with self.assertRaises(PermissionError):
            view_setup(self.auth)

    def test_store_contract(self):
        user = self.store.get_user_by_email("ADMIN@demo.example")
        self.assertEqual(user, self.store.get_user_by_id(user.id))
        self.assertIsNone(self.store.get_user_by_id("absent"))
        with self.assertRaises(DuplicateEmail):
            self.store.create_user(user.email.upper(), "Admin", self.encoded)
        with self.assertRaises(ValueError):
            self.store.create_user("x@demo.example", "Other", self.encoded)
