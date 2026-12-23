from contextlib import asynccontextmanager
import logging
import os
import secrets
from pathlib import Path

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from auto_scraper import run_uot_sync
from routes import router as career_router
from student_db import get_db
from student_routes import router as student_router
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


@app.get("/api/admin/stats")
def admin_stats(request: Request):
    """Aggregated usage stats for the operator, protected by the ADMIN_TOKEN env var."""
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