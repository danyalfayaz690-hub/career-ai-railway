"""Administrator tool: issue a one-time password reset code for a student.

Run from the backend folder:
    python issue_reset_token.py EXAMPLE-0001

The code is printed once and only its hash is stored. Deliver it to the student through a
verified channel (in person with ID, or through the Student Affairs office). The code expires
in 30 minutes and works once. Issuing a new code invalidates earlier unused codes.
"""

import secrets
import sys
from datetime import datetime, timedelta, timezone

from student_db import get_db, normalize_registration_number
from student_routes import RESET_CODE_MINUTES, hash_reset_code


def issue(registration_number: str) -> str:
    reg = normalize_registration_number(registration_number)
    with get_db() as conn:
        student = conn.execute(
            "SELECT student_id FROM students WHERE registration_number = ?", (reg,)
        ).fetchone()
        if student is None:
            raise SystemExit(f"No account found for registration number {reg}.")
        now = datetime.now(timezone.utc)
        conn.execute(
            "UPDATE password_reset_tokens SET used_at = ? WHERE student_id = ? AND used_at IS NULL",
            (now.isoformat(timespec="seconds"), student["student_id"]),
        )
        code = secrets.token_urlsafe(18)
        conn.execute(
            "INSERT INTO password_reset_tokens (student_id, token_hash, expires_at, created_at) "
            "VALUES (?, ?, ?, ?)",
            (student["student_id"], hash_reset_code(code),
             (now + timedelta(minutes=RESET_CODE_MINUTES)).isoformat(timespec="seconds"),
             now.isoformat(timespec="seconds")),
        )
    return code


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python issue_reset_token.py REGISTRATION_NUMBER")
    code = issue(sys.argv[1])
    print(f"Reset code for {normalize_registration_number(sys.argv[1])} (valid {RESET_CODE_MINUTES} minutes, one use):")
    print(code)
