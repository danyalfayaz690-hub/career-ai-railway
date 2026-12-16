import logging
import os
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Any, Deque, Dict, List, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from pydantic import BaseModel, Field, field_validator

from student_auth import get_current_student
from career_agent import (
    MAX_PDF_BYTES,
    generate_counselling_reply,
    is_llm_configured,
    list_available_documents,
    review_resume_pdf,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/career", tags=["Public Career Counselling"])

# Per-IP rate limiter: max 20 requests per 60 seconds
RATE_LIMIT_MAX_REQUESTS = 20
RATE_LIMIT_WINDOW_SECONDS = 60
_request_timestamps: Dict[str, Deque[float]] = defaultdict(deque)

# Global daily spending backstop (DAILY_REQUEST_CAP, 0 = unlimited), counted in UTC days
DEFAULT_DAILY_REQUEST_CAP = 5000
_daily_counter: Dict[str, Any] = {"day": None, "count": 0}


def _trusted_proxy_count() -> int:
    """Number of reverse proxies YOU control in front of the backend (TRUSTED_PROXY_COUNT)."""
    try:
        return max(0, int(os.getenv("TRUSTED_PROXY_COUNT", "0").strip() or 0))
    except ValueError:
        return 0


def _get_client_ip(request: Request) -> str:
    """
    Without a trusted proxy the socket address is used, so a client cannot spoof
    X-Forwarded-For to dodge the limit. With N trusted proxies, the client IP is the
    entry that the proxy nearest to us appended, which is the N-th entry from the right.
    """
    count = _trusted_proxy_count()
    if count > 0:
        forwarded = request.headers.get("x-forwarded-for", "")
        hops = [hop.strip() for hop in forwarded.split(",") if hop.strip()]
        if len(hops) >= count:
            return hops[-count]
    return request.client.host if request.client else "unknown"


def check_rate_limit(request: Request) -> None:
    client_ip = _get_client_ip(request)
    now = time.monotonic()

    if len(_request_timestamps) > 1000:
        stale_ips = [
            ip
            for ip, q in _request_timestamps.items()
            if not q or (now - q[-1]) > RATE_LIMIT_WINDOW_SECONDS
        ]
        for ip in stale_ips:
            del _request_timestamps[ip]

    timestamps = _request_timestamps[client_ip]
    while timestamps and (now - timestamps[0]) > RATE_LIMIT_WINDOW_SECONDS:
        timestamps.popleft()

    if len(timestamps) >= RATE_LIMIT_MAX_REQUESTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="You have sent several requests quickly. Please wait a minute and try again.",
        )
    timestamps.append(now)


def _daily_cap() -> int:
    try:
        return max(0, int(os.getenv("DAILY_REQUEST_CAP", str(DEFAULT_DAILY_REQUEST_CAP)).strip()))
    except ValueError:
        return DEFAULT_DAILY_REQUEST_CAP


def check_daily_cap() -> None:
    cap = _daily_cap()
    if cap == 0:
        return
    today = datetime.now(timezone.utc).date().isoformat()
    if _daily_counter["day"] != today:
        _daily_counter.update({"day": today, "count": 0})
    if _daily_counter["count"] >= cap:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The service has reached its daily capacity. Please try again tomorrow.",
        )
    _daily_counter["count"] += 1


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=8000)


class CareerChatRequest(BaseModel):
    message: str = Field(..., min_length=2, max_length=1500)
    history: List[ChatTurn] = Field(default_factory=list, max_length=20)

    @field_validator("message")
    @classmethod
    def strip_and_validate(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Please enter a valid question or message (at least 2 characters).")
        return cleaned


class CareerChatResponse(BaseModel):
    reply: str
    sources: List[str] = Field(default_factory=list)
    privacy_note: str = (
        "Your message is sent to a third-party AI provider to generate this reply. "
        "This server does not store your conversation after the response is returned."
    )


class ResumeReviewResponse(BaseModel):
    filename: str
    pages_detected: int
    target_role: str
    review: str
    privacy_note: str = (
        "Your PDF was analyzed strictly in memory and immediately discarded. "
        "It is never stored on our servers."
    )


@router.get("/health")
async def career_health():
    docs = list_available_documents()
    return {
        "status": "ok",
        "access": "public",
        "llm_configured": is_llm_configured(),
        "documents_count": len(docs),
    }


@router.get("/privacy")
async def privacy_policy():
    return {
        "authentication_required": True,
        "open_to_everyone": False,
        "personal_data_required": "Registration number and password for your student account. Do not share them.",
        "data_retention": (
            "Your conversations are stored against your student account and are visible only to you. "
            "Uploaded PDFs are processed strictly in memory and never saved."
        ),
    }


@router.get("/documents")
async def available_documents():
    return {"documents": list_available_documents()}


@router.post("/chat", response_model=CareerChatResponse)
async def career_counselling_chat(
    payload: CareerChatRequest,
    request: Request,
    _student: dict = Depends(get_current_student),
):
    """Verified students only. Use /api/student/chat, which stores conversations per student."""
    check_rate_limit(request)
    check_daily_cap()

    try:
        history_dicts = [turn.model_dump() for turn in payload.history]
        reply, sources = await generate_counselling_reply(
            user_message=payload.message,
            history=history_dicts,
        )
        return CareerChatResponse(reply=reply, sources=sources)
    except HTTPException:
        raise
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        )
    except Exception:
        logger.exception("Unexpected error while generating a career chat reply")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Something went wrong while generating a reply. Please try again shortly.",
        )


@router.post("/review-resume", response_model=ResumeReviewResponse)
async def review_uploaded_resume(
    request: Request,
    file: UploadFile = File(...),
    target_role: str = Form(default=""),
    _student: dict = Depends(get_current_student),
):
    """Verified students only. The file is processed in memory and never stored."""
    check_rate_limit(request)

    filename = (file.filename or "document.pdf").strip()
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files (.pdf) are supported.",
        )

    cleaned_role = target_role.strip()[:150]

    pdf_bytes = await file.read(MAX_PDF_BYTES + 1)
    await file.close()

    if not pdf_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The uploaded PDF file is empty.",
        )
    if len(pdf_bytes) > MAX_PDF_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="PDF file is too large. Maximum allowed size is 5 MB.",
        )

    check_daily_cap()

    try:
        review_text, pages = await review_resume_pdf(
            pdf_bytes=pdf_bytes,
            filename=filename,
            target_role=cleaned_role,
        )
        return ResumeReviewResponse(
            filename=filename,
            pages_detected=pages,
            target_role=cleaned_role,
            review=review_text,
        )
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except Exception:
        logger.exception("Unexpected error while reviewing an uploaded PDF")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to review the PDF right now. Please try again shortly.",
        )
