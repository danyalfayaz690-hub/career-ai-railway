from contextlib import asynccontextmanager
import logging
import os
import secrets
from pathlib import Path

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from auto_scraper import run_uot_sync
from routes import router as career_router
from student_db import get_db
from student_routes import (
    _safe_picture_path,
    _unlink_quietly,
    router as student_router,
)
from job_routes import router as job_router
from voice_routes import router as voice_router

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env", override=True)
load_dotenv(Path(__file__).resolve().parent / ".env")

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO").upper())
logger = logging.getLogger(__name__)

DEFAULT_ORIGINS = (
    "http://localhost:5173,http://127.0.0.1:5173,"
    "http://localhost:3000,http://127.0.0.1:3000"
)
ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("ALLOWED_ORIGINS", DEFAULT_ORIGINS).split(",")
    if origin.strip()
]
ENABLE_API_DOCS = os.getenv("ENABLE_API_DOCS", "true").strip().lower() in {"1", "true", "yes", "on"}
AUTO_SCRAPE_ENABLED = os.getenv("AUTO_SCRAPE_ENABLED", "true").strip().lower() in {"1", "true", "yes", "on"}
AUTO_SCRAPE_INTERVAL_HOURS = int(os.getenv("AUTO_SCRAPE_INTERVAL_HOURS", "24"))

scheduler = AsyncIOScheduler()


async def _scheduled_sync_job() -> None:
    try:
        summary = await run_uot_sync()
        logger.info("UoT auto-sync completed: %s", summary)
    except Exception:
        logger.exception("UoT auto-sync job failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    if AUTO_SCRAPE_ENABLED:
        scheduler.add_job(
            _scheduled_sync_job,
            "interval",
            hours=max(1, AUTO_SCRAPE_INTERVAL_HOURS),
            id="uot_auto_sync",
            replace_existing=True,
        )
        scheduler.start()
        logger.info("APScheduler started (interval=%sh)", AUTO_SCRAPE_INTERVAL_HOURS)
    try:
        yield
    finally:
        if scheduler.running:
            scheduler.shutdown(wait=False)
            logger.info("APScheduler stopped")


app = FastAPI(
    title="AI Career Counselling Assistant API",
    description=(
        "Public, open-access AI Career Counselling Assistant and in-memory PDF/CV Reviewer "
        "integrated with the University of Technology Nowshera Student Guidance Portal."
    ),
    version="2.1.0",
    docs_url="/docs" if ENABLE_API_DOCS else None,
    redoc_url="/redoc" if ENABLE_API_DOCS else None,
    openapi_url="/openapi.json" if ENABLE_API_DOCS else None,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Cache-Control", "no-store")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("X-Frame-Options", "DENY")  # clickjacking protection
    response.headers.setdefault(
        "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
    )
    return response


def _require_admin(request: Request) -> None:
    """Shared guard for every /api/admin endpoint: ADMIN_TOKEN env var, timing-safe."""
    expected = os.getenv("ADMIN_TOKEN", "").strip()
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="Admin access is not configured. Set ADMIN_TOKEN in the service variables.",
        )
    supplied = request.headers.get("X-Admin-Token", "")
    if not supplied or not secrets.compare_digest(
        supplied.encode("utf-8"), expected.encode("utf-8")
    ):
        raise HTTPException(status_code=401, detail="Invalid admin token.")


@app.get("/api/admin/stats")
def admin_stats(request: Request):
    """Aggregated usage stats for the operator, protected by the ADMIN_TOKEN env var."""
    _require_admin(request)

    with get_db() as conn:
        def count(sql: str) -> int:
            return int(conn.execute(sql).fetchone()[0])

        totals = {
            "total_students": count("SELECT count(*) FROM students"),
            "registered_today": count(
                "SELECT count(*) FROM students WHERE substr(created_at, 1, 10) = date('now')"
            ),
            "registered_last_7d": count(
                "SELECT count(*) FROM students "
                "WHERE created_at >= strftime('%Y-%m-%dT%H:%M:%S', 'now', '-7 days')"
            ),
            "active_last_7d": count(
                "SELECT count(DISTINCT student_id) FROM student_conversations "
                "WHERE updated_at >= strftime('%Y-%m-%dT%H:%M:%S', 'now', '-7 days')"
            ),
            "logins_last_24h": count(
                "SELECT count(*) FROM students "
                "WHERE last_login >= strftime('%Y-%m-%dT%H:%M:%S', 'now', '-1 day')"
            ),
            "students_ever_logged_in": count(
                "SELECT count(*) FROM students WHERE last_login IS NOT NULL"
            ),
            "total_conversations": count("SELECT count(*) FROM student_conversations"),
            "total_messages": count("SELECT count(*) FROM student_messages"),
        }
        daily = conn.execute(
            "SELECT substr(created_at, 1, 10) AS day, count(*) AS n FROM students "
            "GROUP BY day ORDER BY day DESC LIMIT 14"
        ).fetchall()
        recent = conn.execute(
            "SELECT full_name, registration_number, last_login FROM students "
            "WHERE last_login IS NOT NULL ORDER BY last_login DESC LIMIT 10"
        ).fetchall()

    return {
        **totals,
        "daily_registrations": [{"day": r["day"], "count": r["n"]} for r in daily],
        "recent_logins": [
            {
                "full_name": r["full_name"],
                "registration_number": r["registration_number"],
                "last_login": r["last_login"],
            }
            for r in recent
        ],
    }


_ADMIN_PROFILE_FIELDS = (
    "phone", "city", "country", "date_of_birth", "department", "degree_program",
    "current_semester", "admission_year", "expected_graduation_year", "bio",
    "skills", "career_interests", "github_url", "linkedin_url", "portfolio_url",
)


@app.get("/api/admin/students")
def admin_students(request: Request):
    """Everything students entered on the registration and profile forms, plus activity counts."""
    _require_admin(request)
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT s.student_id, s.full_name, s.registration_number, s.email,
                   s.account_status, s.verification_status, s.created_at, s.last_login,
                   p.student_id AS profile_id,
                   p.phone, p.city, p.country, p.date_of_birth, p.department,
                   p.degree_program, p.current_semester, p.admission_year,
                   p.expected_graduation_year, p.bio, p.skills, p.career_interests,
                   p.github_url, p.linkedin_url, p.portfolio_url,
                   (SELECT count(*) FROM student_conversations c
                     WHERE c.student_id = s.student_id) AS conversation_count,
                   (SELECT count(*) FROM student_messages m
                      JOIN student_conversations c ON c.conversation_id = m.conversation_id
                     WHERE c.student_id = s.student_id) AS message_count
            FROM students s
            LEFT JOIN student_profiles p ON p.student_id = s.student_id
            ORDER BY s.created_at DESC, s.student_id DESC
            """
        ).fetchall()

    students = []
    for r in rows:
        students.append(
            {
                "student_id": r["student_id"],
                "full_name": r["full_name"],
                "registration_number": r["registration_number"],
                "email": r["email"],
                "account_status": r["account_status"],
                "verification_status": r["verification_status"],
                "created_at": r["created_at"],
                "last_login": r["last_login"],
                "conversation_count": r["conversation_count"],
                "message_count": r["message_count"],
                "profile": (
                    {k: r[k] for k in _ADMIN_PROFILE_FIELDS}
                    if r["profile_id"] is not None
                    else None
                ),
            }
        )
    return {"students": students}


@app.get("/api/admin/students/{student_id}/messages")
def admin_student_messages(
    student_id: int, request: Request, limit: int = 50, offset: int = 0
):
    """The complete saved chat history for one student — messages are stored forever."""
    _require_admin(request)
    limit = max(1, min(limit, 200))
    offset = max(0, offset)
    with get_db() as conn:
        student = conn.execute(
            "SELECT student_id, full_name, registration_number FROM students WHERE student_id = ?",
            (student_id,),
        ).fetchone()
        if student is None:
            raise HTTPException(status_code=404, detail="Student not found.")
        total = conn.execute(
            "SELECT count(*) FROM student_conversations WHERE student_id = ?",
            (student_id,),
        ).fetchone()[0]
        convs = conn.execute(
            "SELECT conversation_id, title, created_at, updated_at FROM student_conversations "
            "WHERE student_id = ? ORDER BY updated_at DESC, conversation_id DESC LIMIT ? OFFSET ?",
            (student_id, limit, offset),
        ).fetchall()
        conversations = []
        for c in convs:
            msgs = conn.execute(
                "SELECT role, content, created_at FROM student_messages "
                "WHERE conversation_id = ? ORDER BY message_id",
                (c["conversation_id"],),
            ).fetchall()
            conversations.append(
                {
                    "conversation_id": c["conversation_id"],
                    "title": c["title"],
                    "created_at": c["created_at"],
                    "updated_at": c["updated_at"],
                    "messages": [dict(m) for m in msgs],
                }
            )
    return {
        "student": dict(student),
        "total_conversations": total,
        "conversations": conversations,
    }


class StudentAccountUpdate(BaseModel):
    account_status: str | None = None
    verification_status: str | None = None


@app.patch("/api/admin/students/{student_id}")
def admin_update_student(student_id: int, body: StudentAccountUpdate, request: Request):
    """Block/unblock or verify/reject a student account (both are enforced at login)."""
    _require_admin(request)
    updates: dict[str, str] = {}
    if body.account_status is not None:
        if body.account_status not in {"active", "disabled"}:
            raise HTTPException(422, "account_status must be 'active' or 'disabled'.")
        updates["account_status"] = body.account_status
    if body.verification_status is not None:
        if body.verification_status not in {"pending", "verified", "rejected"}:
            raise HTTPException(
                422, "verification_status must be 'pending', 'verified' or 'rejected'."
            )
        updates["verification_status"] = body.verification_status
    if not updates:
        raise HTTPException(422, "Provide account_status and/or verification_status.")

    assignments = ", ".join(f"{key} = ?" for key in updates)
    with get_db() as conn:
        cur = conn.execute(
            f"UPDATE students SET {assignments} WHERE student_id = ?",
            (*updates.values(), student_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(404, "Student not found.")
        row = conn.execute(
            "SELECT student_id, full_name, registration_number, account_status, "
            "verification_status FROM students WHERE student_id = ?",
            (student_id,),
        ).fetchone()
    return dict(row)


@app.delete("/api/admin/students/{student_id}")
def admin_delete_student(student_id: int, request: Request):
    """Permanently delete a student account and everything linked to it.

    profiles, conversations, messages, saved searches and password-reset tokens
    all carry ON DELETE CASCADE; the profile picture file is removed too.
    """
    _require_admin(request)
    with get_db() as conn:
        student = conn.execute(
            "SELECT student_id FROM students WHERE student_id = ?", (student_id,)
        ).fetchone()
        if student is None:
            raise HTTPException(404, "Student not found.")
        pic = conn.execute(
            "SELECT profile_picture_file FROM student_profiles WHERE student_id = ?",
            (student_id,),
        ).fetchone()
        conn.execute("DELETE FROM students WHERE student_id = ?", (student_id,))
    if pic is not None:
        _unlink_quietly(_safe_picture_path(pic["profile_picture_file"]))
    return {"deleted": student_id}


# Public Career Counselling & Resume Review routes (no login required)
app.include_router(career_router)

# Student accounts (login required for everything under /api/student except register and login)
app.include_router(student_router)

# Live Jobs (login required; official job APIs, scraped job boards and search links)
app.include_router(job_router)

# Voice transcription fallback (login required; audio is never stored)
app.include_router(voice_router)


@app.get("/")
async def root():
    return {
        "service": "AI Career Counselling Assistant",
        "access": "Verified University of Technology Nowshera students only",
        "features": ["career_chat", "pdf_resume_reviewer"],
        "auto_scrape_enabled": AUTO_SCRAPE_ENABLED,
        "docs": "/docs" if ENABLE_API_DOCS else "disabled",
    }


@app.get("/health")
async def health():
    return {"status": "ok"}