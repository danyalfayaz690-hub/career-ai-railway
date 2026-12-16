-- Reference schema for student accounts (the app applies the same DDL via backend/student_db.py).
-- Database file: database/students.sqlite3 (override with STUDENT_DB_PATH).
-- Profile pictures are stored as files in database/uploads/profile_pictures/ (override with STUDENT_UPLOAD_DIR);
-- the database keeps only the generated file name.

CREATE TABLE IF NOT EXISTS student_roster (
    registration_number TEXT PRIMARY KEY,
    full_name           TEXT NOT NULL,
    department          TEXT
);

CREATE TABLE IF NOT EXISTS students (
    student_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name           TEXT NOT NULL,
    registration_number TEXT NOT NULL UNIQUE,
    email               TEXT UNIQUE,
    password_hash       TEXT NOT NULL,              -- Argon2id, never plain text
    account_status      TEXT NOT NULL DEFAULT 'active' CHECK (account_status IN ('active', 'disabled')),
    token_version       INTEGER NOT NULL DEFAULT 0, -- bumped on logout / password change to revoke tokens
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS student_profiles (
    student_id               INTEGER PRIMARY KEY REFERENCES students (student_id) ON DELETE CASCADE,
    phone                    TEXT,
    city                     TEXT,
    country                  TEXT,
    date_of_birth            TEXT,
    department               TEXT,
    degree_program           TEXT,
    current_semester         INTEGER,
    admission_year           INTEGER,
    expected_graduation_year INTEGER,
    bio                      TEXT,
    skills                   TEXT,
    career_interests         TEXT,
    github_url               TEXT,
    linkedin_url             TEXT,
    portfolio_url            TEXT,
    profile_picture_file     TEXT,
    updated_at               TEXT NOT NULL
);
