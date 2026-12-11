# MediCare Auth starter
Team: Seif, Lujy and Radwa. Choose work owners at the meeting.

Extract the project and open this folder in a terminal. Use Python 3.10+ with Tk. Run `python -m tkinter` to check Tk after activation.

## macOS / Linux
```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

## Windows Command Prompt
```bat
py -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -r requirements.txt
python main.py
```

Run `python -m unittest -v` from this folder. With the environment active, restart using `python main.py`.

## Demo
Use admin@medicare.example, doctor@medicare.example or patient@medicare.example. Each uses the public demo password `ClinicDemo!42`. Only Admin can view demo setup. Sign out to switch accounts. The first local launch creates medicare-demo.sqlite3 beside main.py and seeds those three demo accounts once. Keep database files outside Git. New accounts and password hashes survive restart.

## Team database integration
assets/team_schema.sql comes directly from Aboody241/MediCare, database revision c371cd4. Set MEDICARE_DB_PATH to a writable team SQLite file to use it instead of the local demo. This mode never seeds demo credentials. Existing usernames are used as login identifiers. New patient accounts store the normalized email in users.username. The adapter maps lowercase database roles to GUI roles and user_id to the session ID. Patient clinical profiles are separate records linked by patients.user_id and require a name during clinical onboarding. The team SQL contains no demo INSERTs. Existing password hashes must match the format supported by authentication.matches. The auth-specific auth_google_users table maps verified Google subjects to user IDs.

## Create an account
Select Create an account, enter a fictional email and a password of at least eight characters, then select Create account. Sign in with the same credentials to open the Patient dashboard. Public registration always creates a Patient. New accounts remain available after sign-out and after restarting the app.

Registration includes a confirmation field. Google sign-in requires the team's own Desktop OAuth client JSON with the consent screen configured for the testers. Install google-auth-oauthlib and requests in the active environment, set MEDICARE_GOOGLE_CLIENT_FILE to the private JSON path, then restart. Keep that file outside the repository. The system browser handles sign-in and returns to localhost. The app verifies the token and creates a Patient. An existing password account with the same email must use its password. SQLite persists the Google subject mapping in the same transaction as account creation.
