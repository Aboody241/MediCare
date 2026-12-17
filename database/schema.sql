PRAGMA foreign_keys = ON;

-- MediCare database. modules/storage.py builds a new database from this file, and
-- rebuilds an older one to match it on startup, keeping the rows that fit.
-- Dates are 'YYYY-MM-DD', clock times 'HH:MM' (24-hour).

CREATE TABLE users (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,  -- the sign-in name
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('patient', 'doctor', 'admin')),
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE patients (
    patient_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE,
    name TEXT NOT NULL,
    contact TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE TABLE doctors (
    doctor_id INTEGER PRIMARY KEY,
    full_name TEXT NOT NULL,
    specialty TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (doctor_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE TRIGGER trg_doctors_role
BEFORE INSERT ON doctors
WHEN (SELECT role FROM users WHERE user_id = NEW.doctor_id) IS NOT 'doctor'
BEGIN
    SELECT RAISE(ABORT, 'user is not a doctor');
END;

CREATE TRIGGER trg_doctors_role_update
BEFORE UPDATE OF doctor_id ON doctors
WHEN (SELECT role FROM users WHERE user_id = NEW.doctor_id) IS NOT 'doctor'
BEGIN
    SELECT RAISE(ABORT, 'user is not a doctor');
END;

-- A user with a doctors row must stay a doctor.
CREATE TRIGGER trg_users_doctor_role
BEFORE UPDATE OF role ON users
WHEN NEW.role IS NOT 'doctor' AND EXISTS (SELECT 1 FROM doctors WHERE doctor_id = NEW.user_id)
BEGIN
    SELECT RAISE(ABORT, 'user is a doctor');
END;

-- Weekly working hours. day_of_week: 0 = Monday ... 6 = Sunday (Python's weekday()).
CREATE TABLE doctor_schedule (
    schedule_id INTEGER PRIMARY KEY AUTOINCREMENT,
    doctor_id INTEGER NOT NULL,
    day_of_week INTEGER NOT NULL CHECK (day_of_week BETWEEN 0 AND 6),
    start_time TEXT NOT NULL
        CHECK (start_time GLOB '[0-2][0-9]:[0-5][0-9]' AND start_time <= '23:59'),
    end_time TEXT NOT NULL
        CHECK (end_time GLOB '[0-2][0-9]:[0-5][0-9]' AND end_time <= '23:59'),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    CHECK (start_time < end_time),
    UNIQUE (doctor_id, day_of_week, start_time),
    FOREIGN KEY (doctor_id) REFERENCES doctors(doctor_id) ON DELETE CASCADE
);

CREATE TABLE medications (
    medication_id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    dosage TEXT NOT NULL,
    instructions TEXT,
    start_date TEXT NOT NULL
        CHECK (start_date GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'),
    end_date TEXT
        CHECK (end_date IS NULL OR end_date GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (patient_id) REFERENCES patients(patient_id) ON DELETE CASCADE
);

CREATE TABLE medication_times (
    time_id INTEGER PRIMARY KEY AUTOINCREMENT,
    medication_id INTEGER NOT NULL,
    dose_time TEXT NOT NULL
        CHECK (dose_time GLOB '[0-2][0-9]:[0-5][0-9]' AND dose_time <= '23:59'),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (medication_id, dose_time),
    FOREIGN KEY (medication_id) REFERENCES medications(medication_id) ON DELETE CASCADE
);

CREATE TABLE appointments (
    appointment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL,
    doctor_id INTEGER NOT NULL,
    date_time TEXT NOT NULL
        CHECK (date_time GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9] [0-2][0-9]:[0-5][0-9]'),
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'confirmed', 'completed', 'cancelled')),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (patient_id) REFERENCES patients(patient_id) ON DELETE CASCADE,
    FOREIGN KEY (doctor_id) REFERENCES doctors(doctor_id)
);

CREATE TABLE staff_assignments (
    assignment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    patient_id INTEGER NOT NULL,
    assignment_details TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (user_id, patient_id),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    FOREIGN KEY (patient_id) REFERENCES patients(patient_id) ON DELETE CASCADE
);

-- One row per scheduled dose: dose_time is the dose's 'YYYY-MM-DD HH:MM', and
-- logged_at is when the patient answered (changing the answer updates the row).
CREATE TABLE dose_logs (
    dose_log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    medication_id INTEGER NOT NULL,
    dose_time TEXT NOT NULL
        CHECK (dose_time GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9] [0-2][0-9]:[0-5][0-9]'),
    status TEXT NOT NULL
        CHECK (status IN ('taken', 'skipped', 'missed')),
    logged_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (medication_id, dose_time),
    FOREIGN KEY (medication_id) REFERENCES medications(medication_id) ON DELETE CASCADE
);

CREATE TABLE medical_records (
    record_id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL,
    doctor_id INTEGER,
    record_details TEXT NOT NULL,
    record_date TEXT
        CHECK (record_date IS NULL OR record_date GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (patient_id) REFERENCES patients(patient_id) ON DELETE CASCADE,
    FOREIGN KEY (doctor_id) REFERENCES doctors(doctor_id)
);

CREATE TABLE prescriptions (
    prescription_id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL,
    doctor_id INTEGER NOT NULL,
    medication_id INTEGER,
    prescription_details TEXT NOT NULL,
    prescription_date TEXT
        CHECK (prescription_date IS NULL OR prescription_date GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (patient_id) REFERENCES patients(patient_id) ON DELETE CASCADE,
    FOREIGN KEY (doctor_id) REFERENCES doctors(doctor_id),
    FOREIGN KEY (medication_id) REFERENCES medications(medication_id)
);

CREATE TABLE renewal_requests (
    request_id INTEGER PRIMARY KEY AUTOINCREMENT,
    prescription_id INTEGER NOT NULL,
    patient_id INTEGER NOT NULL,
    request_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (request_status IN ('pending', 'approved', 'rejected')),
    reviewed_by INTEGER,
    requested_at TEXT NOT NULL DEFAULT (datetime('now')),
    decided_at TEXT,
    rejection_reason TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (prescription_id) REFERENCES prescriptions(prescription_id) ON DELETE CASCADE,
    FOREIGN KEY (patient_id) REFERENCES patients(patient_id) ON DELETE CASCADE,
    FOREIGN KEY (reviewed_by) REFERENCES doctors(doctor_id)
);

CREATE TABLE notifications (
    notification_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    message TEXT NOT NULL,
    notification_time TEXT,
    is_read INTEGER NOT NULL DEFAULT 0 CHECK (is_read IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE UNIQUE INDEX uq_appointments_doctor_slot
    ON appointments(doctor_id, date_time)
    WHERE status <> 'cancelled';

CREATE INDEX idx_users_role ON users(role);
CREATE INDEX idx_medications_patient_id ON medications(patient_id);
CREATE INDEX idx_medication_times_medication_id ON medication_times(medication_id);
CREATE INDEX idx_appointments_patient_id ON appointments(patient_id);
CREATE INDEX idx_appointments_doctor_id ON appointments(doctor_id);
