"""Live Jobs API. Every route requires a verified student login."""

import time
from collections import defaultdict, deque
from typing import Any, Deque, Dict

from fastapi import APIRouter, Depends, HTTPException, Query, status

from job_sources import search_jobs, source_status
from student_auth import get_current_student

router = APIRouter(prefix="/api/jobs", tags=["Live Jobs"])

JOB_RATE_LIMIT_MAX = 30
JOB_RATE_LIMIT_WINDOW_SECONDS = 60
_student_hits: Dict[int, Deque[float]] = defaultdict(deque)


def _check_student_rate_limit(student_id: int) -> None:
    now = time.monotonic()
    hits = _student_hits[student_id]
    while hits and now - hits[0] > JOB_RATE_LIMIT_WINDOW_SECONDS:
        hits.popleft()
    if len(hits) >= JOB_RATE_LIMIT_MAX:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many job searches. Please wait a minute and try again.",
        )
    hits.append(now)


@router.get("/sources")
async def get_sources(current: Dict[str, Any] = Depends(get_current_student)):
    """Which job APIs are configured. Shows setup status only, never key values."""
    return {"sources": source_status()}


@router.get("/search")
async def get_search(
    q: str = Query("", max_length=100, description="Job title or keywords"),
    location: str = Query("Pakistan", max_length=100),
    limit: int = Query(25, ge=1, le=50),
    current: Dict[str, Any] = Depends(get_current_student),
):
    _check_student_rate_limit(int(current["student_id"]))
    keywords = q.strip()
    if keywords and len(keywords) < 2:
        raise HTTPException(status_code=422, detail="Enter at least 2 characters to search.")
    return await search_jobs(keywords, location.strip() or "Pakistan", limit)
