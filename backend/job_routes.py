"""Live Jobs API: search with filters/sort/pagination plus saved searches.

Every route requires a verified student login.
"""

import json
import time
from collections import defaultdict, deque
from typing import Any, Deque, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from job_sources import (
    SORT_OPTIONS,
    normalize_filters,
    search_jobs,
    source_status,
)
from student_auth import get_current_student
from student_db import get_db, utc_now

router = APIRouter(prefix="/api/jobs", tags=["Live Jobs"])

JOB_RATE_LIMIT_MAX = 30
JOB_RATE_LIMIT_WINDOW_SECONDS = 60
SAVED_RATE_LIMIT_MAX = 40
MAX_SAVED_SEARCHES = 20
SAVED_SEARCH_FILTER_KEYS = {
    "employment_type", "work_mode", "entry_level", "min_salary", "max_salary",
    "posted_within", "sort",
}

_student_hits: Dict[int, Deque[float]] = defaultdict(deque)
_saved_hits: Dict[int, Deque[float]] = defaultdict(deque)


def _rate_limit(store: Dict[int, Deque[float]], student_id: int, limit_max: int, message: str) -> None:
    now = time.monotonic()
    hits = store[student_id]
    while hits and now - hits[0] > JOB_RATE_LIMIT_WINDOW_SECONDS:
        hits.popleft()
    if len(hits) >= limit_max:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=message)
    hits.append(now)


class SavedSearchCreate(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    keywords: str = Field(default="", max_length=100)
    location: str = Field(default="Pakistan", max_length=100)
    filters: Dict[str, Any] = Field(default_factory=dict)


def _validate_saved_filters(raw: Dict[str, Any]) -> Dict[str, Any]:
    unknown = set(raw) - SAVED_SEARCH_FILTER_KEYS
    if unknown:
        raise HTTPException(
            status_code=422,
            detail=f"Unknown filter: {sorted(unknown)[0]}.",
        )
    try:
        return normalize_filters(raw)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


def _saved_search_row(row: Any) -> Dict[str, Any]:
    try:
        filters = json.loads(row["filters"] or "{}")
    except json.JSONDecodeError:
        filters = {}
    return {
        "saved_search_id": row["saved_search_id"],
        "name": row["name"],
        "keywords": row["keywords"],
        "location": row["location"],
        "filters": filters,
        "created_at": row["created_at"],
    }


@router.get("/sources")
async def get_sources(current: Dict[str, Any] = Depends(get_current_student)):
    """Which job sources are configured. Shows setup status only, never key values."""
    return {"sources": source_status()}


@router.get("/search")
async def get_search(
    q: str = Query("", max_length=100, description="Job title or keywords"),
    location: str = Query("Pakistan", max_length=100),
    employment_type: Optional[str] = Query(None, max_length=30),
    work_mode: Optional[str] = Query(None, max_length=30),
    entry_level: bool = Query(False),
    min_salary: Optional[float] = Query(None, ge=0),
    max_salary: Optional[float] = Query(None, ge=0),
    posted_within: Optional[int] = Query(None, ge=1, le=365),
    sort: str = Query("relevance", max_length=10),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=50),
    current: Dict[str, Any] = Depends(get_current_student),
):
    _rate_limit(
        _student_hits, int(current["student_id"]), JOB_RATE_LIMIT_MAX,
        "Too many job searches. Please wait a minute and try again.",
    )
    keywords = q.strip()
    if keywords and len(keywords) < 2:
        raise HTTPException(status_code=422, detail="Enter at least 2 characters to search.")
    if sort not in SORT_OPTIONS:
        raise HTTPException(status_code=422, detail="Sort must be 'relevance', 'newest' or 'oldest'.")

    raw_filters: Dict[str, Any] = {}
    if employment_type:
        raw_filters["employment_type"] = employment_type
    if work_mode:
        raw_filters["work_mode"] = work_mode
    if entry_level:
        raw_filters["entry_level"] = True
    if min_salary is not None:
        raw_filters["min_salary"] = min_salary
    if max_salary is not None:
        raw_filters["max_salary"] = max_salary
    if posted_within is not None:
        raw_filters["posted_within"] = posted_within
    try:
        filters = normalize_filters(raw_filters)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    return await search_jobs(
        keywords,
        location.strip() or "Pakistan",
        filters=filters,
        sort=sort,
        page=page,
        page_size=page_size,
    )


@router.get("/saved-searches")
async def list_saved_searches(current: Dict[str, Any] = Depends(get_current_student)):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT saved_search_id, name, keywords, location, filters, created_at "
            "FROM saved_searches WHERE student_id = ? ORDER BY saved_search_id DESC",
            (int(current["student_id"]),),
        ).fetchall()
    return {"saved_searches": [_saved_search_row(row) for row in rows]}


@router.post("/saved-searches", status_code=status.HTTP_201_CREATED)
async def create_saved_search(payload: SavedSearchCreate, current: Dict[str, Any] = Depends(get_current_student)):
    _rate_limit(
        _saved_hits, int(current["student_id"]), SAVED_RATE_LIMIT_MAX,
        "Too many saved searches right now. Please wait a minute and try again.",
    )
    student_id = int(current["student_id"])
    if not payload.name.strip():
        raise HTTPException(status_code=422, detail="Give the saved search a name.")
    filters = _validate_saved_filters(payload.filters)
    with get_db() as conn:
        count = conn.execute(
            "SELECT COUNT(*) AS n FROM saved_searches WHERE student_id = ?", (student_id,)
        ).fetchone()["n"]
        if count >= MAX_SAVED_SEARCHES:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"You can save up to {MAX_SAVED_SEARCHES} searches. Delete one to add another.",
            )
        cursor = conn.execute(
            "INSERT INTO saved_searches (student_id, name, keywords, location, filters, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                student_id,
                payload.name.strip(),
                payload.keywords.strip(),
                payload.location.strip() or "Pakistan",
                json.dumps(filters),
                utc_now(),
            ),
        )
        row = conn.execute(
            "SELECT saved_search_id, name, keywords, location, filters, created_at "
            "FROM saved_searches WHERE saved_search_id = ?",
            (cursor.lastrowid,),
        ).fetchone()
    return _saved_search_row(row)


@router.delete("/saved-searches/{saved_search_id}")
async def delete_saved_search(saved_search_id: int, current: Dict[str, Any] = Depends(get_current_student)):
    student_id = int(current["student_id"])
    with get_db() as conn:
        row = conn.execute(
            "SELECT saved_search_id FROM saved_searches "
            "WHERE saved_search_id = ? AND student_id = ?",
            (saved_search_id, student_id),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saved search not found.")
        conn.execute(
            "DELETE FROM saved_searches WHERE saved_search_id = ?", (saved_search_id,)
        )
    return {"deleted": saved_search_id}
