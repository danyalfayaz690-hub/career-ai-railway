"""Password hashing (Argon2id), JWT sessions and login throttling for student accounts."""

import logging
import os
import re
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any, Deque, Dict, List

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from student_db import get_db

logger = logging.getLogger(__name__)

_hasher = PasswordHasher()  # Argon2id with library defaults
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(32))  # used to equalise timing for unknown users

JWT_ALGORITHM = "HS256"
MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 128

LOGIN_MAX_FAILURES = 5
LOGIN_WINDOW_SECONDS = 15 * 60
_login_failures: Dict[str, Deque[float]] = defaultdict(deque)
_login_lock = threading.Lock()

_INVALID_LOGIN = "Invalid registration number or password."
_UNAUTHORIZED = "Please sign in to continue."


def _jwt_secret() -> str:
    secret = os.getenv("STUDENT_JWT_SECRET", "").strip()
    # Reject the template placeholder from .env.example so it can never sign real sessions.
    if len(secret) < 32 or secret.lower().startswith("replace"):
        raise RuntimeError(
            "STUDENT_JWT_SECRET must be set in .env to at least 32 random characters "
            "(e.g. python -c \"import secrets; print(secrets.token_urlsafe(48))\")."
        )
    return secret


def open_registration_enabled() -> bool:
    """When true, any student can create an account without being on the roster.

    Default is false: only registration numbers in the university roster can sign up.
    Turn this on only after the university has approved open registration.
    """
    return os.getenv("OPEN_REGISTRATION", "false").strip().lower() in {"1", "true", "yes", "on"}


def ensure_sign_in_configured() -> None:
    """Fail with a clear 503 before any account is written if the server cannot issue sessions."""
    try:
        _jwt_secret()
    except RuntimeError:
        logger.error("STUDENT_JWT_SECRET is missing or too short; sign-in is disabled until it is set")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Student sign-in is not configured on this server yet. Please try again later.",
        )


def _token_ttl() -> timedelta:
    try:
        hours = float(os.getenv("STUDENT_TOKEN_HOURS", "8"))
    except ValueError:
        hours = 8.0
    return timedelta(hours=min(max(hours, 0.25), 72.0))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(stored_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(stored_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def burn_verify_time(password: str) -> None:
    """Spend the same hashing time as a real check, so unknown registration numbers look identical."""
    verify_password(_DUMMY_HASH, password)


def password_problems(password: str) -> List[str]:
    problems: List[str] = []
    if len(password) < MIN_PASSWORD_LENGTH:
        problems.append(f"Password must be at least {MIN_PASSWORD_LENGTH} characters long.")
    if len(password) > MAX_PASSWORD_LENGTH:
        problems.append(f"Password must be at most {MAX_PASSWORD_LENGTH} characters long.")
    if not re.search(r"[A-Za-z]", password):
        problems.append("Password must contain at least one letter.")
    if not re.search(r"[0-9]", password):
        problems.append("Password must contain at least one number.")
    return problems


def create_access_token(student_id: int, token_version: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(student_id),
        "tv": token_version,
        "typ": "student",
        "iat": now,
        "exp": now + _token_ttl(),
    }
    return jwt.encode(payload, _jwt_secret(), algorithm=JWT_ALGORITHM)


def public_student(row: Any) -> Dict[str, Any]:
    """Return only fields safe to send to the browser (never the password hash)."""
    return {
        "student_id": row["student_id"],
        "full_name": row["full_name"],
        "registration_number": row["registration_number"],
        "email": row["email"],
        "account_status": row["account_status"],
        "created_at": row["created_at"],
    }


_bearer = HTTPBearer(auto_error=False)


def get_current_student(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> Dict[str, Any]:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=_UNAUTHORIZED,
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise unauthorized
    try:
        payload = jwt.decode(
            credentials.credentials,
            _jwt_secret(),
            algorithms=[JWT_ALGORITHM],
            options={"require": ["exp", "iat", "sub", "tv"]},
        )
    except jwt.PyJWTError:
        raise unauthorized
    if payload.get("typ") != "student":
        raise unauthorized
    try:
        student_id = int(payload["sub"])
    except (TypeError, ValueError):
        raise unauthorized

    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM students WHERE student_id = ?", (student_id,)
        ).fetchone()
    # token_version changes on logout and password change, which revokes older tokens.
    if (
        row is None
        or row["account_status"] != "active"
        or row["verification_status"] != "verified"
        or row["token_version"] != payload.get("tv")
    ):
        raise unauthorized
    return {**public_student(row), "_token_version": row["token_version"]}


def _login_keys(client_ip: str, registration_number: str) -> List[str]:
    return [f"ip:{client_ip}", f"reg:{registration_number}"]


def _prune(timestamps: Deque[float], now: float) -> None:
    while timestamps and now - timestamps[0] > LOGIN_WINDOW_SECONDS:
        timestamps.popleft()


def login_is_blocked(client_ip: str, registration_number: str) -> bool:
    now = time.monotonic()
    with _login_lock:
        for key in _login_keys(client_ip, registration_number):
            timestamps = _login_failures[key]
            _prune(timestamps, now)
            if len(timestamps) >= LOGIN_MAX_FAILURES:
                return True
    return False


def record_login_failure(client_ip: str, registration_number: str) -> None:
    now = time.monotonic()
    with _login_lock:
        for key in _login_keys(client_ip, registration_number):
            _prune(_login_failures[key], now)
            _login_failures[key].append(now)


def clear_login_failures(client_ip: str, registration_number: str) -> None:
    with _login_lock:
        for key in _login_keys(client_ip, registration_number):
            _login_failures.pop(key, None)


INVALID_LOGIN_MESSAGE = _INVALID_LOGIN
