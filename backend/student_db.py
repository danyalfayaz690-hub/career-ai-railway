"""SQLite storage for student accounts and profiles: schema, migrations and connections.

The database file defaults to database/students.sqlite3 and can be moved with STUDENT_DB_PATH.
Public career-counselling endpoints never touch this module.
"""

import os
import re
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

ROOT_DIR = Path(__file__).resolve().parent.parent

_init_lock = threading.Lock()
_initialized_paths: set[str] = set()

# Append new migrations with the next version number; never edit an applied one.
MIGRATIONS: list[tuple[int, str]] = [
    (
        1,
        """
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
            password_hash       TEXT NOT NULL,
            account_status      TEXT NOT NULL DEFAULT 'active'
                                CHECK (account_status IN ('active', 'disabled')),
            token_version       INTEGER NOT NULL DEFAULT 0,
            created_at          TEXT NOT NULL,
            updated_at          TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS student_profiles (
            student_id              INTEGER PRIMARY KEY
                                    REFERENCES students (student_id) ON DELETE CASCADE,
            phone                   TEXT,
            city                    TEXT,
            country                 TEXT,
            date_of_birth           TEXT,
            department              TEXT,
            degree_program          TEXT,
            current_semester        INTEGER,
            admission_year          INTEGER,
            expected_graduation_year INTEGER,
            bio                     TEXT,
            skills                  TEXT,
            career_interests        TEXT,
            github_url              TEXT,
            linkedin_url            TEXT,
            portfolio_url           TEXT,
            profile_picture_file    TEXT,
            updated_at              TEXT NOT NULL
        );
        """,
    ),
    (
        2,
        """
        ALTER TABLE students ADD COLUMN verification_status TEXT NOT NULL DEFAULT 'verified'
            CHECK (verification_status IN ('pending', 'verified', 'rejected'));

        CREATE TABLE IF NOT EXISTS student_conversations (
            conversation_id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id      INTEGER NOT NULL REFERENCES students (student_id) ON DELETE CASCADE,
            title           TEXT NOT NULL,
            created_at      TEXT NOT NULL,
            updated_at      TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_conversations_student
            ON student_conversations (student_id, updated_at);

        CREATE TABLE IF NOT EXISTS student_messages (
            message_id      INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id INTEGER NOT NULL
                            REFERENCES student_conversations (conversation_id) ON DELETE CASCADE,
            role            TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
            content         TEXT NOT NULL,
            sources         TEXT NOT NULL DEFAULT '[]',
            created_at      TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_messages_conversation
            ON student_messages (conversation_id, message_id);

        CREATE TABLE IF NOT EXISTS password_reset_tokens (
            token_id    INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id  INTEGER NOT NULL REFERENCES students (student_id) ON DELETE CASCADE,
            token_hash  TEXT NOT NULL UNIQUE,
            expires_at  TEXT NOT NULL,
            used_at     TEXT,
            created_at  TEXT NOT NULL
        );
        """,
    ),
    (
        3,
        """
        CREATE TABLE IF NOT EXISTS saved_searches (
            saved_search_id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id      INTEGER NOT NULL REFERENCES students (student_id) ON DELETE CASCADE,
            name            TEXT NOT NULL,
            keywords        TEXT NOT NULL DEFAULT '',
            location        TEXT NOT NULL DEFAULT 'Pakistan',
            filters         TEXT NOT NULL DEFAULT '{}',
            created_at      TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_saved_searches_student
            ON saved_searches (student_id, saved_search_id);
        """,
    ),
    (
        4,
        """
        ALTER TABLE students ADD COLUMN last_login TEXT;
        """,
    ),
]

_REG_NUMBER_CLEAN = re.compile(r"\s+")


def normalize_registration_number(raw: str) -> str:
    """Upper-case and strip spaces so 'uot-2021 001' and 'UOT-2021001' are not treated differently."""
    return _REG_NUMBER_CLEAN.sub("", raw or "").upper()


def db_path() -> Path:
    raw = os.getenv("STUDENT_DB_PATH", "").strip()
    return Path(raw) if raw else ROOT_DIR / "database" / "students.sqlite3"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _connect() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _migrate(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        " version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"
    )
    applied = {row["version"] for row in conn.execute("SELECT version FROM schema_migrations")}
    for version, sql in MIGRATIONS:
        if version in applied:
            continue
        conn.executescript(sql)
        conn.execute(
            "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
            (version, utc_now()),
        )
        conn.commit()


@contextmanager
def get_db() -> Iterator[sqlite3.Connection]:
    """Yield a connection that commits on success and rolls back on any exception."""
    key = str(db_path())
    with _init_lock:
        if key not in _initialized_paths:
            conn = _connect()
            try:
                _migrate(conn)
                conn.commit()
            finally:
                conn.close()
            _initialized_paths.add(key)

    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
