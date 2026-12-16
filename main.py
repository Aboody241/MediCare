from modules.authentication import Auth, hash_password
import os
from pathlib import Path
from modules.storage import SQLiteStore
from gui.login import App
from modules.user_store import MemoryStore, ROLES


def demo_store():
    store = MemoryStore()
    for role in ROLES:
        store.create_user(f"{role.lower()}@medicare.example", role, hash_password("ClinicDemo!42"))
    return store


if __name__ == "__main__":
    configured = os.environ.get("MEDICARE_DB_PATH")
    path = configured or Path(__file__).with_name("medicare-demo.sqlite3")
    App(Auth(SQLiteStore(path, seed_demo=not configured))).mainloop()
