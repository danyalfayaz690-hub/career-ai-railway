"""Student account endpoints: registration, login, profile, profile picture and password.

Every endpoint except register and login depends on get_current_student, and every query
filters by the authenticated student_id. No endpoint accepts a student id from the client.
"""

import hashlib
import io
import json
import logging
import os
import re
import secrets
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Any, Dict, List, Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator, model_validator

from career_agent import generate_counselling_reply
from routes import _get_client_ip, check_daily_cap, check_rate_limit
from student_auth import (
    MAX_PASSWORD_LENGTH,
    burn_verify_time,
    ensure_sign_in_configured,
    open_registration_enabled,
    clear_login_failures,
    create_access_token,
    get_current_student,
    hash_password,
    login_is_blocked,
    password_problems,
    public_student,
    record_login_failure,
    verify_password,
)
from student_db import ROOT_DIR, get_db, normalize_registration_number, utc_now

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/student", tags=["Student Accounts"])

MAX_PICTURE_BYTES = 2 * 1024 * 1024
PICTURE_MAX_SIDE = 512
MAX_SOURCE_PIXELS = 20_000_000
_PICTURE_NAME_RE = re.compile(r"^[0-9]+_[0-9a-f]{24}\.jpg$")

_REG_RE = re.compile(r"^[A-Z0-9][A-Z0-9/\-]{2,29}$")
_NAME_RE = re.compile(r"^[^\W\d_][\w .'\-]{1,99}$")
_EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s]{2,}$")
_PHONE_RE = re.compile(r"^\+?[0-9][0-9 \-]{6,18}$")

_PROFILE_COLUMNS = {
    "phone", "city", "country", "date_of_birth", "department", "degree_program",
    "current_semester", "admission_year", "expected_graduation_year", "bio", "skills",
    "career_interests", "github_url", "linkedin_url", "portfolio_url",
}


# ---------- field validators ----------

def _clean_text(value: Optional[str], max_len: int, label: str) -> Optional[str]:
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    if len(value) > max_len:
        raise ValueError(f"{label} must be {max_len} characters or fewer.")
    if any(ord(ch) < 32 and ch not in "\n\t" for ch in value):
        raise ValueError(f"{label} contains invalid characters.")
    return value


def _text(max_len: int, label: str):
    return AfterValidator(lambda v: _clean_text(v, max_len, label))


def _name(value: Optional[str]) -> Optional[str]:
    cleaned = _clean_text(value, 100, "Full name")
    if cleaned is not None and not _NAME_RE.match(cleaned):
        raise ValueError("Full name may contain only letters, spaces, dots, apostrophes and hyphens.")
    return cleaned


def _registration(value: str) -> str:
    normalized = normalize_registration_number(value)
    if not _REG_RE.match(normalized):
        raise ValueError("Registration number must be 3-30 letters or digits (slashes and hyphens allowed).")
    return normalized


def _email(value: Optional[str]) -> Optional[str]:
    cleaned = _clean_text(value, 254, "Email")
    if cleaned is None:
        return None
    cleaned = cleaned.lower()
    if not _EMAIL_RE.match(cleaned):
        raise ValueError("Enter a valid email address.")
    return cleaned


def _phone(value: Optional[str]) -> Optional[str]:
    cleaned = _clean_text(value, 20, "Phone number")
    if cleaned is not None and not _PHONE_RE.match(cleaned):
        raise ValueError("Enter a valid phone number (digits, spaces or hyphens, optional leading +).")
    return cleaned


def _url_checker(allowed_hosts: Optional[List[str]], label: str):
    def check(value: Optional[str]) -> Optional[str]:
        cleaned = _clean_text(value, 200, label)
        if cleaned is None:
            return None
        parsed = urlparse(cleaned)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError(f"{label} must be a full https:// link without login details.")
        if allowed_hosts and not any(
            parsed.hostname == h or parsed.hostname.endswith("." + h) for h in allowed_hosts
        ):
            raise ValueError(f"{label} must point to {' or '.join(allowed_hosts)}.")
        return cleaned

    return check


def _year_in_range(value: Optional[int], low: int, high_offset: int, label: str) -> Optional[int]:
    if value is None:
        return None
    high = date.today().year + high_offset
    if not (low <= value <= high):
        raise ValueError(f"{label} must be between {low} and {high}.")
    return value


def _dob(value: Optional[date]) -> Optional[date]:
    if value is None:
        return None
    if value < date(1950, 1, 1) or value > date.today() - timedelta(days=365 * 10):
        raise ValueError("Enter a realistic date of birth.")
    return value


# ---------- request models ----------

class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Optional: a student on the roster is always named from the roster, and open
    # registration falls back to the registration number when no name is given.
    full_name: Annotated[Optional[str], AfterValidator(_name)] = Field(None, max_length=100)
    registration_number: Annotated[str, AfterValidator(_registration)] = Field(..., max_length=60)
    password: str = Field(..., min_length=1, max_length=MAX_PASSWORD_LENGTH)
    confirm_password: str = Field(..., min_length=1, max_length=MAX_PASSWORD_LENGTH)
    email: Annotated[Optional[str], AfterValidator(_email)] = None
    phone: Annotated[Optional[str], AfterValidator(_phone)] = None
    department: Annotated[Optional[str], _text(120, "Department")] = None
    degree_program: Annotated[Optional[str], _text(120, "Degree program")] = None
    current_semester: Optional[int] = Field(None, ge=1, le=12)
    admission_year: Optional[int] = None

    @model_validator(mode="after")
    def _check_passwords(self):
        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        problems = password_problems(self.password)
        if problems:
            raise ValueError(" ".join(problems))
        self.admission_year = _year_in_range(self.admission_year, 1990, 1, "Admission year")
        return self


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    registration_number: str = Field(..., min_length=1, max_length=60)
    password: str = Field(..., min_length=1, max_length=MAX_PASSWORD_LENGTH)


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: Annotated[Optional[str], AfterValidator(_name)] = Field(None, max_length=100)
    email: Annotated[Optional[str], AfterValidator(_email)] = None
    phone: Annotated[Optional[str], AfterValidator(_phone)] = None
    city: Annotated[Optional[str], _text(100, "City")] = None
    country: Annotated[Optional[str], _text(100, "Country")] = None
    date_of_birth: Annotated[Optional[date], AfterValidator(_dob)] = None
    department: Annotated[Optional[str], _text(120, "Department")] = None
    degree_program: Annotated[Optional[str], _text(120, "Degree program")] = None
    current_semester: Optional[int] = Field(None, ge=1, le=12)
    admission_year: Optional[int] = None
    expected_graduation_year: Optional[int] = None
    bio: Annotated[Optional[str], _text(500, "Bio")] = None
    skills: Annotated[Optional[str], _text(300, "Skills")] = None
    career_interests: Annotated[Optional[str], _text(300, "Career interests")] = None
    github_url: Annotated[Optional[str], AfterValidator(_url_checker(["github.com"], "GitHub URL"))] = None
    linkedin_url: Annotated[Optional[str], AfterValidator(_url_checker(["linkedin.com"], "LinkedIn URL"))] = None
    portfolio_url: Annotated[Optional[str], AfterValidator(_url_checker(None, "Portfolio URL"))] = None

    @model_validator(mode="after")
    def _check_years(self):
        if "admission_year" in self.model_fields_set and self.admission_year is not None:
            self.admission_year = _year_in_range(self.admission_year, 1990, 1, "Admission year")
        if "expected_graduation_year" in self.model_fields_set and self.expected_graduation_year is not None:
            self.expected_graduation_year = _year_in_range(
                self.expected_graduation_year, 1990, 10, "Expected graduation year"
            )
        return self


class PasswordChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(..., min_length=1, max_length=MAX_PASSWORD_LENGTH)
    new_password: str = Field(..., min_length=1, max_length=MAX_PASSWORD_LENGTH)
    confirm_password: str = Field(..., min_length=1, max_length=MAX_PASSWORD_LENGTH)

    @model_validator(mode="after")
    def _check(self):
        if self.new_password != self.confirm_password:
            raise ValueError("New passwords do not match.")
        if self.new_password == self.current_password:
            raise ValueError("Choose a password that is different from your current one.")
        problems = password_problems(self.new_password)
        if problems:
            raise ValueError(" ".join(problems))
        return self


# ---------- helpers ----------

def _ensure_profile_row(conn: sqlite3.Connection, student_id: int) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO student_profiles (student_id, updated_at) VALUES (?, ?)",
        (student_id, utc_now()),
    )


def _profile_payload(conn: sqlite3.Connection, student_id: int) -> Dict[str, Any]:
    _ensure_profile_row(conn, student_id)
    row = conn.execute(
        "SELECT s.student_id, s.full_name, s.registration_number, s.email, s.account_status, "
        "s.created_at, s.updated_at AS account_updated_at, p.* "
        "FROM students s JOIN student_profiles p ON p.student_id = s.student_id "
        "WHERE s.student_id = ?",
        (student_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student account not found.")
    data = {
        key: row[key]
        for key in row.keys()
        if key not in {"student_id", "profile_picture_file", "updated_at"}
    }
    data["student_id"] = row["student_id"]
    data["picture_url"] = (
        "/api/student/profile/picture" if _safe_picture_path(row["profile_picture_file"]) else None
    )
    data["profile_updated_at"] = row["updated_at"]
    return data


def picture_dir() -> Path:
    raw = os.getenv("STUDENT_UPLOAD_DIR", "").strip()
    base = Path(raw) if raw else ROOT_DIR / "database" / "uploads" / "profile_pictures"
    base.mkdir(parents=True, exist_ok=True)
    return base.resolve()


def _safe_picture_path(filename: Optional[str]) -> Optional[Path]:
    """Map a stored file name to a path inside the picture folder, or None if it is not ours."""
    if not filename or not _PICTURE_NAME_RE.match(filename):
        return None
    candidate = (picture_dir() / filename).resolve()
    if candidate.parent != picture_dir() or not candidate.is_file():
        return None
    return candidate


def _process_picture(raw: bytes) -> bytes:
    """Validate a JPG/PNG by decoding it, then re-encode as a fresh JPEG.

    Re-encoding drops metadata and any embedded payload, and enforces the real image type
    regardless of the file name or the Content-Type the browser sent.
    """
    if not raw:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The uploaded file is empty.")
    if len(raw) > MAX_PICTURE_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Image must be 2 MB or smaller.")
    try:
        with Image.open(io.BytesIO(raw)) as probe:
            if probe.format not in {"JPEG", "PNG"}:
                raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Only JPG and PNG images are allowed.")
            width, height = probe.size
            if width * height > MAX_SOURCE_PIXELS:
                raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Image dimensions are too large.")
            probe.load()
            image = ImageOps.exif_transpose(probe)
            if image.mode in {"RGBA", "LA"} or (image.mode == "P" and "transparency" in image.info):
                rgba = image.convert("RGBA")
                background = Image.new("RGB", rgba.size, (255, 255, 255))
                background.paste(rgba, mask=rgba.getchannel("A"))
                image = background
            else:
                image = image.convert("RGB")
            image.thumbnail((PICTURE_MAX_SIDE, PICTURE_MAX_SIDE))
            out = io.BytesIO()
            image.save(out, "JPEG", quality=88, optimize=True)
            return out.getvalue()
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The file is not a valid JPG or PNG image.")


def _unlink_quietly(path: Optional[Path]) -> None:
    if path is not None:
        try:
            path.unlink()
        except OSError:
            logger.warning("Could not remove old profile picture file")


# ---------- authentication ----------

@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, request: Request):
    ensure_sign_in_configured()  # checked before anything is written
    client_ip = _get_client_ip(request)
    gate_key = body.registration_number
    if login_is_blocked(client_ip, gate_key):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many attempts. Please wait 15 minutes.")

    now = utc_now()
    try:
        with get_db() as conn:
            on_roster = conn.execute(
                "SELECT full_name FROM student_roster WHERE registration_number = ?",
                (body.registration_number,),
            ).fetchone()
            if on_roster is None and not open_registration_enabled():
                record_login_failure(client_ip, gate_key)
                raise HTTPException(
                    status.HTTP_403_FORBIDDEN,
                    "This registration number is not on the university student list. "
                    "Please contact the Student Affairs office.",
                )
            if on_roster is not None:
                full_name = on_roster["full_name"]  # the university record is the source of truth
            else:
                if not body.full_name:
                    raise HTTPException(422,
                                        "Please enter your full name to create your account.")
                full_name = body.full_name
            cursor = conn.execute(
                "INSERT INTO students (full_name, registration_number, email, password_hash, "
                "account_status, token_version, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, 'active', 0, ?, ?)",
                (full_name, body.registration_number, body.email,
                 hash_password(body.password), now, now),
            )
            student_id = cursor.lastrowid
            conn.execute(
                "INSERT INTO student_profiles (student_id, phone, department, degree_program, "
                "current_semester, admission_year, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (student_id, body.phone, body.department, body.degree_program,
                 body.current_semester, body.admission_year, now),
            )
            conn.execute(
                "UPDATE students SET last_login = ? WHERE student_id = ?",
                (now, student_id),
            )
            row = conn.execute("SELECT * FROM students WHERE student_id = ?", (student_id,)).fetchone()
    except sqlite3.IntegrityError as exc:
        message = str(exc)
        if "registration_number" in message:
            raise HTTPException(status.HTTP_409_CONFLICT,
                                "An account already exists for this registration number. Please sign in.")
        if "email" in message:
            raise HTTPException(status.HTTP_409_CONFLICT, "This email address is already registered.")
        raise

    clear_login_failures(client_ip, gate_key)
    return {
        "access_token": create_access_token(student_id, 0),
        "token_type": "bearer",
        "student": public_student(row),
    }


@router.post("/login")
def login(body: LoginRequest, request: Request):
    ensure_sign_in_configured()
    client_ip = _get_client_ip(request)
    reg = normalize_registration_number(body.registration_number)
    if login_is_blocked(client_ip, reg):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            "Too many failed sign-in attempts. Please wait 15 minutes and try again.")

    invalid = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid registration number or password.")
    with get_db() as conn:
        row = conn.execute("SELECT * FROM students WHERE registration_number = ?", (reg,)).fetchone()
        if row is None:
            burn_verify_time(body.password)
            record_login_failure(client_ip, reg)
            raise invalid
        if not verify_password(row["password_hash"], body.password):
            record_login_failure(client_ip, reg)
            raise invalid
        if row["account_status"] != "active":
            raise HTTPException(status.HTTP_403_FORBIDDEN,
                                "This account is disabled. Please contact the Student Affairs office.")
        if row["verification_status"] != "verified":
            raise HTTPException(status.HTTP_403_FORBIDDEN,
                                "Your account is awaiting university verification. Please contact Student Affairs.")
        conn.execute(
            "UPDATE students SET last_login = ? WHERE student_id = ?",
            (utc_now(), row["student_id"]),
        )
    clear_login_failures(client_ip, reg)
    return {
        "access_token": create_access_token(row["student_id"], row["token_version"]),
        "token_type": "bearer",
        "student": public_student(row),
    }


@router.post("/logout")
def logout(current: Dict[str, Any] = Depends(get_current_student)):
    with get_db() as conn:
        conn.execute(
            "UPDATE students SET token_version = token_version + 1, updated_at = ? WHERE student_id = ?",
            (utc_now(), current["student_id"]),
        )
    return {"message": "You have been signed out."}


@router.get("/me")
def me(current: Dict[str, Any] = Depends(get_current_student)):
    return {"student": {k: v for k, v in current.items() if not k.startswith("_")}}


# ---------- profile ----------

@router.get("/profile")
def get_profile(current: Dict[str, Any] = Depends(get_current_student)):
    with get_db() as conn:
        return _profile_payload(conn, current["student_id"])


@router.put("/profile")
def update_profile(body: ProfileUpdate, current: Dict[str, Any] = Depends(get_current_student)):
    student_id = current["student_id"]
    data = body.model_dump(exclude_unset=True)
    if "full_name" in data and data["full_name"] is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Full name cannot be empty.")

    student_updates = {k: data.pop(k) for k in ("full_name", "email") if k in data}
    profile_updates = {}
    for key, value in data.items():
        if key not in _PROFILE_COLUMNS:
            continue
        profile_updates[key] = value.isoformat() if isinstance(value, date) else value
    now = utc_now()

    try:
        with get_db() as conn:
            if student_updates:
                assignments = ", ".join(f"{col} = ?" for col in student_updates)
                conn.execute(
                    f"UPDATE students SET {assignments}, updated_at = ? WHERE student_id = ?",
                    (*student_updates.values(), now, student_id),
                )
            _ensure_profile_row(conn, student_id)
            if profile_updates:
                assignments = ", ".join(f"{col} = ?" for col in profile_updates)
                conn.execute(
                    f"UPDATE student_profiles SET {assignments}, updated_at = ? WHERE student_id = ?",
                    (*profile_updates.values(), now, student_id),
                )
            return _profile_payload(conn, student_id)
    except sqlite3.IntegrityError as exc:
        if "email" in str(exc):
            raise HTTPException(status.HTTP_409_CONFLICT, "This email address is already registered.")
        raise


@router.post("/profile/picture")
def upload_profile_picture(
    file: UploadFile = File(...),
    current: Dict[str, Any] = Depends(get_current_student),
):
    jpeg_bytes = _process_picture(file.file.read(MAX_PICTURE_BYTES + 1))
    student_id = current["student_id"]
    filename = f"{student_id}_{secrets.token_hex(12)}.jpg"
    (picture_dir() / filename).write_bytes(jpeg_bytes)

    with get_db() as conn:
        _ensure_profile_row(conn, student_id)
        old = conn.execute(
            "SELECT profile_picture_file FROM student_profiles WHERE student_id = ?", (student_id,)
        ).fetchone()
        conn.execute(
            "UPDATE student_profiles SET profile_picture_file = ?, updated_at = ? WHERE student_id = ?",
            (filename, utc_now(), student_id),
        )
    if old is not None and old["profile_picture_file"] != filename:
        _unlink_quietly(_safe_picture_path(old["profile_picture_file"]))
    return {"picture_url": "/api/student/profile/picture"}


@router.get("/profile/picture")
def get_profile_picture(current: Dict[str, Any] = Depends(get_current_student)):
    with get_db() as conn:
        row = conn.execute(
            "SELECT profile_picture_file FROM student_profiles WHERE student_id = ?",
            (current["student_id"],),
        ).fetchone()
    path = _safe_picture_path(row["profile_picture_file"] if row else None)
    if path is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No profile picture has been uploaded.")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, no-store"})


@router.delete("/profile/picture")
def delete_profile_picture(current: Dict[str, Any] = Depends(get_current_student)):
    student_id = current["student_id"]
    with get_db() as conn:
        _ensure_profile_row(conn, student_id)
        row = conn.execute(
            "SELECT profile_picture_file FROM student_profiles WHERE student_id = ?", (student_id,)
        ).fetchone()
        conn.execute(
            "UPDATE student_profiles SET profile_picture_file = NULL, updated_at = ? WHERE student_id = ?",
            (utc_now(), student_id),
        )
    _unlink_quietly(_safe_picture_path(row["profile_picture_file"]) if row else None)
    return {"message": "Profile picture removed."}


# ---------- password ----------

@router.post("/password/change")
def change_password(body: PasswordChangeRequest, request: Request,
                    current: Dict[str, Any] = Depends(get_current_student)):
    ensure_sign_in_configured()
    student_id = current["student_id"]
    client_ip = _get_client_ip(request)
    reg = current["registration_number"]
    if login_is_blocked(client_ip, reg):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            "Too many failed attempts. Please wait 15 minutes and try again.")

    with get_db() as conn:
        row = conn.execute(
            "SELECT password_hash, token_version FROM students WHERE student_id = ?", (student_id,)
        ).fetchone()
        if row is None or not verify_password(row["password_hash"], body.current_password):
            record_login_failure(client_ip, reg)
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Your current password is incorrect.")
        new_version = row["token_version"] + 1
        conn.execute(
            "UPDATE students SET password_hash = ?, token_version = ?, updated_at = ? WHERE student_id = ?",
            (hash_password(body.new_password), new_version, utc_now(), student_id),
        )
    clear_login_failures(client_ip, reg)
    # Older sessions stop working; this one is replaced so the student stays signed in here.
    return {
        "message": "Your password has been changed.",
        "access_token": create_access_token(student_id, new_version),
        "token_type": "bearer",
    }


# ---------- password reset (administrator-issued codes) ----------

RESET_CODE_MINUTES = 30


class PasswordResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    registration_number: str = Field(..., min_length=1, max_length=60)
    reset_code: str = Field(..., min_length=10, max_length=200)
    new_password: str = Field(..., min_length=1, max_length=MAX_PASSWORD_LENGTH)
    confirm_password: str = Field(..., min_length=1, max_length=MAX_PASSWORD_LENGTH)

    @model_validator(mode="after")
    def _check(self):
        if self.new_password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        problems = password_problems(self.new_password)
        if problems:
            raise ValueError(" ".join(problems))
        return self


def hash_reset_code(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


@router.post("/password/reset")
def reset_password(body: PasswordResetRequest, request: Request):
    client_ip = _get_client_ip(request)
    reg = normalize_registration_number(body.registration_number)
    if login_is_blocked(client_ip, reg):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            "Too many attempts. Please wait 15 minutes and try again.")

    invalid = HTTPException(status.HTTP_400_BAD_REQUEST,
                            "This reset code is invalid or has expired. Request a new code from Student Affairs.")
    now = datetime.now(timezone.utc)
    with get_db() as conn:
        student = conn.execute(
            "SELECT student_id, token_version FROM students WHERE registration_number = ?", (reg,)
        ).fetchone()
        token = None
        if student is not None:
            token = conn.execute(
                "SELECT token_id, expires_at, used_at FROM password_reset_tokens "
                "WHERE student_id = ? AND token_hash = ?",
                (student["student_id"], hash_reset_code(body.reset_code)),
            ).fetchone()
        if student is None or token is None or token["used_at"] is not None \
                or datetime.fromisoformat(token["expires_at"]) < now:
            record_login_failure(client_ip, reg)
            raise invalid
        conn.execute("UPDATE password_reset_tokens SET used_at = ? WHERE token_id = ?",
                     (now.isoformat(timespec="seconds"), token["token_id"]))
        conn.execute(
            "UPDATE students SET password_hash = ?, token_version = ?, updated_at = ? WHERE student_id = ?",
            (hash_password(body.new_password), student["token_version"] + 1, utc_now(), student["student_id"]),
        )
    clear_login_failures(client_ip, reg)
    return {"message": "Your password has been reset. You can now sign in with your new password."}


# ---------- AI counselling chat (login required, conversations stored per student) ----------

CHAT_HISTORY_MESSAGES = 14
CONVERSATION_LIST_LIMIT = 30


class StudentChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(..., min_length=2, max_length=1500)
    conversation_id: Optional[int] = Field(None, ge=1)
    regenerate: bool = False

    @field_validator("message")
    @classmethod
    def _strip(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Please enter a valid question or message (at least 2 characters).")
        return cleaned


def _owned_conversation(conn: sqlite3.Connection, student_id: int, conversation_id: int) -> sqlite3.Row:
    """Fetch a conversation only if it belongs to this student; otherwise behave as if it does not exist."""
    row = conn.execute(
        "SELECT * FROM student_conversations WHERE conversation_id = ? AND student_id = ?",
        (conversation_id, student_id),
    ).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found.")
    return row


@router.post("/chat")
async def student_chat(
    body: StudentChatRequest,
    request: Request,
    current: Dict[str, Any] = Depends(get_current_student),
):
    check_rate_limit(request)
    check_daily_cap()
    student_id = current["student_id"]
    now = utc_now()

    history: List[Dict[str, str]] = []
    rows: List[sqlite3.Row] = []
    question = body.message
    replaced_ids: List[int] = []
    existing_id: Optional[int] = body.conversation_id

    if existing_id is not None:
        with get_db() as conn:
            _owned_conversation(conn, student_id, existing_id)
            rows = conn.execute(
                "SELECT message_id, role, content FROM student_messages WHERE conversation_id = ? "
                "ORDER BY message_id",
                (existing_id,),
            ).fetchall()

    if body.regenerate:
        # Re-ask the last question: the stored pair (user, assistant) is replaced, not duplicated.
        if existing_id is None or len(rows) < 2 or rows[-1]["role"] != "assistant" or rows[-2]["role"] != "user":
            raise HTTPException(status.HTTP_409_CONFLICT, "There is no reply to regenerate.")
        question = rows[-2]["content"]
        replaced_ids = [rows[-2]["message_id"], rows[-1]["message_id"]]
        rows = rows[:-2]

    if existing_id is not None:
        history = [{"role": r["role"], "content": r["content"]} for r in rows[-CHAT_HISTORY_MESSAGES:]]

    try:
        reply, sources = await generate_counselling_reply(user_message=question, history=history)
    except HTTPException:
        raise
    except RuntimeError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except Exception:
        logger.exception("Unexpected error while generating a student chat reply")
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Something went wrong while generating a reply. Please try again shortly.")

    # Nothing is saved unless the AI reply succeeded: the conversation row and both turns
    # are written together in one transaction, so a failed attempt leaves no trace.
    with get_db() as conn:
        if existing_id is None:
            cursor = conn.execute(
                "INSERT INTO student_conversations (student_id, title, created_at, updated_at) "
                "VALUES (?, ?, ?, ?)",
                (student_id, question[:60], now, now),
            )
            conversation_id = cursor.lastrowid
        else:
            conversation_id = existing_id
            for message_id in replaced_ids:
                conn.execute("DELETE FROM student_messages WHERE message_id = ?", (message_id,))
        conn.execute(
            "INSERT INTO student_messages (conversation_id, role, content, sources, created_at) "
            "VALUES (?, 'user', ?, '[]', ?)",
            (conversation_id, question, now),
        )
        conn.execute(
            "INSERT INTO student_messages (conversation_id, role, content, sources, created_at) "
            "VALUES (?, 'assistant', ?, ?, ?)",
            (conversation_id, reply, json.dumps(list(sources)), utc_now()),
        )
        conn.execute("UPDATE student_conversations SET updated_at = ? WHERE conversation_id = ?",
                     (utc_now(), conversation_id))
    return {"conversation_id": conversation_id, "reply": reply, "sources": list(sources)}


@router.get("/conversations")
def list_conversations(current: Dict[str, Any] = Depends(get_current_student)):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT conversation_id, title, created_at, updated_at FROM student_conversations "
            "WHERE student_id = ? ORDER BY updated_at DESC LIMIT ?",
            (current["student_id"], CONVERSATION_LIST_LIMIT),
        ).fetchall()
    return {"conversations": [dict(r) for r in rows]}


@router.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: int, current: Dict[str, Any] = Depends(get_current_student)):
    with get_db() as conn:
        convo = _owned_conversation(conn, current["student_id"], conversation_id)
        messages = conn.execute(
            "SELECT role, content, sources, created_at FROM student_messages "
            "WHERE conversation_id = ? ORDER BY message_id",
            (conversation_id,),
        ).fetchall()
    return {
        "conversation_id": convo["conversation_id"],
        "title": convo["title"],
        "messages": [
            {"role": m["role"], "content": m["content"],
             "sources": json.loads(m["sources"] or "[]"), "created_at": m["created_at"]}
            for m in messages
        ],
    }


@router.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: int, current: Dict[str, Any] = Depends(get_current_student)):
    with get_db() as conn:
        _owned_conversation(conn, current["student_id"], conversation_id)
        conn.execute("DELETE FROM student_conversations WHERE conversation_id = ?", (conversation_id,))
    return {"message": "Conversation deleted."}
