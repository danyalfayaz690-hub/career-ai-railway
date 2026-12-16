"""Live Jobs module: official job APIs, link-out search pages, normalisation and caching.

Rules this module follows:
- Only listings returned by an official, documented API are shown. Nothing is generated or
  invented. Missing fields are reported as "Not specified", never guessed.
- No web scraping of job boards. Platforms without an API are offered as links that open
  the platform's own search page.
- API keys come from environment variables only and are never sent to the browser.
- Every listing states where it came from and when it was fetched. A listing is never called
  "verified" just because it came from a known platform.
"""

from __future__ import annotations

import asyncio
import html
import logging
import os
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote_plus, urlparse

import httpx

logger = logging.getLogger(__name__)

NOT_SPECIFIED = "Not specified"
DESCRIPTION_MAX_CHARS = 600
MAX_RESULTS = 50
HTTP_TIMEOUT_SECONDS = 8.0
RECENT_DAYS = 14
OLDER_THAN_DAYS = 60

# Pakistan is the default location for the product. Adzuna's country codes are used only
# for countries it documents. Pakistan is not in that list, so Adzuna is skipped for it.
ADZUNA_COUNTRY_BY_LOCATION = {
    "united states": "us", "usa": "us", "us": "us",
    "united kingdom": "gb", "uk": "gb", "england": "gb",
    "canada": "ca", "australia": "au", "india": "in",
    "singapore": "sg", "germany": "de",
}


# ---------------------------------------------------------------------------
# Link-out platforms (no public job-search API used here)
# ---------------------------------------------------------------------------

LINK_PLATFORMS: List[Dict[str, str]] = [
    {"id": "rozee", "name": "Rozee.pk", "region": "Pakistan",
     "url": "https://www.rozee.pk/job/jsearch/q/{q}"},
    {"id": "mustakbil", "name": "Mustakbil", "region": "Pakistan",
     "url": "https://www.mustakbil.com/jobs/search?keyword={q}"},
    {"id": "brightspyre", "name": "BrightSpyre", "region": "Pakistan",
     "url": "https://www.brightspyre.com/jobs?keyword={q}"},
    {"id": "paperpk", "name": "PaperPk.com", "region": "Pakistan",
     "url": "https://paperpk.com/filter.php"},
    {"id": "linkedin", "name": "LinkedIn Jobs", "region": "International",
     "url": "https://www.linkedin.com/jobs/search/?keywords={q}&location={loc}"},
    {"id": "indeed", "name": "Indeed", "region": "International",
     "url": "https://www.indeed.com/jobs?q={q}&l={loc}"},
    {"id": "glassdoor", "name": "Glassdoor", "region": "International",
     "url": "https://www.glassdoor.com/Job/jobs.htm?sc.keyword={q}"},
    {"id": "bayt", "name": "Bayt", "region": "Middle East",
     "url": "https://www.bayt.com/en/jobs/?q={q}"},
]


def build_link_platforms(keywords: str, location: str) -> List[Dict[str, str]]:
    q = quote_plus(keywords or "jobs")
    loc = quote_plus(location or "")
    return [
        {"id": p["id"], "name": p["name"], "region": p["region"],
         "url": p["url"].format(q=q, loc=loc)}
        for p in LINK_PLATFORMS
    ]


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

def _env_flag(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _cache_ttl_seconds() -> int:
    try:
        return max(60, int(os.getenv("JOB_CACHE_TTL_SECONDS", "3600")))
    except ValueError:
        return 3600


def source_status() -> List[Dict[str, Any]]:
    """Which API sources are configured. Reports configuration only, never the key values."""
    return [
        {
            "id": "remotive", "name": "Remotive", "type": "api",
            "configured": _env_flag("JOB_SOURCE_REMOTIVE_ENABLED", True),
            "setup": "No key needed. Remote jobs only. Respect the API's usage limits.",
        },
        {
            "id": "adzuna", "name": "Adzuna", "type": "api",
            "configured": bool(os.getenv("ADZUNA_APP_ID") and os.getenv("ADZUNA_APP_KEY")),
            "setup": "Free developer key at developer.adzuna.com: set ADZUNA_APP_ID and ADZUNA_APP_KEY. "
                     "Does not cover Pakistan.",
        },
        {
            "id": "jooble", "name": "Jooble", "type": "api",
            "configured": bool(os.getenv("JOOBLE_API_KEY")),
            "setup": "Request an API key from Jooble and set JOOBLE_API_KEY.",
        },
    ]


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

_TAG_RE = re.compile(r"<[^>]+>")
_SPACE_RE = re.compile(r"\s+")


def clean_text(value: Any, max_chars: Optional[int] = None) -> str:
    if value is None:
        return ""
    text = html.unescape(_TAG_RE.sub(" ", str(value)))
    text = _SPACE_RE.sub(" ", text).strip()
    if max_chars and len(text) > max_chars:
        text = text[: max_chars - 1].rstrip() + "…"
    return text


def safe_https_url(value: Any) -> Optional[str]:
    """Only https links to a real host are accepted as application URLs."""
    if not value or not isinstance(value, str):
        return None
    candidate = value.strip()
    parsed = urlparse(candidate)
    if parsed.scheme != "https" or not parsed.netloc:
        return None
    return candidate


def _or_unspecified(value: Any) -> str:
    text = clean_text(value)
    return text if text else NOT_SPECIFIED


def _parse_date(value: Any) -> Optional[datetime]:
    if not value or not isinstance(value, str):
        return None
    raw = value.strip()
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _freshness(posted: Optional[datetime], now: datetime) -> str:
    if posted is None:
        return "unknown"
    age = now - posted
    if age <= timedelta(days=RECENT_DAYS):
        return "recent"
    if age <= timedelta(days=OLDER_THAN_DAYS):
        return "older"
    return "old"


def _employment_type(title: str, raw: str) -> str:
    text = f"{title} {raw}".lower()
    if "intern" in text:
        return "Internship"
    if "part-time" in text or "part time" in text or "part_time" in text:
        return "Part-time"
    if "freelance" in text or "contract" in text:
        return "Freelance / Contract"
    if "full-time" in text or "full time" in text or "full_time" in text or "permanent" in text:
        return "Full-time"
    return NOT_SPECIFIED


def _work_mode(title: str, location: str, raw: str) -> str:
    text = f"{title} {location} {raw}".lower()
    if "hybrid" in text:
        return "Hybrid"
    if "remote" in text:
        return "Remote"
    if "on-site" in text or "onsite" in text or "on site" in text:
        return "On-site"
    return NOT_SPECIFIED


def _salary_text(low: Any = None, high: Any = None, raw: Any = None) -> str:
    if raw and clean_text(raw):
        return clean_text(raw, 120)
    try:
        lo = float(low) if low not in (None, "") else None
        hi = float(high) if high not in (None, "") else None
    except (TypeError, ValueError):
        return NOT_SPECIFIED
    if lo is None and hi is None:
        return NOT_SPECIFIED
    if lo is not None and hi is not None:
        return f"{lo:,.0f} – {hi:,.0f} (currency as stated by source)"
    value = lo if lo is not None else hi
    return f"{value:,.0f} (currency as stated by source)"


def _job_id(source: str, native_id: Any, url: str) -> str:
    base = f"{source}:{native_id}" if native_id not in (None, "") else f"{source}:{url}"
    return re.sub(r"[^a-zA-Z0-9:._/-]", "", base)[:200]


def _dedupe_key(title: str, company: str, location: str) -> Tuple[str, str, str]:
    norm = lambda s: re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()  # noqa: E731
    return (norm(title), norm(company), norm(location))


def normalize_job(
    *,
    source: str,
    native_id: Any,
    title: Any,
    company: Any,
    location: Any,
    country: Any = None,
    description: Any = None,
    raw_employment: Any = "",
    apply_url: Any,
    posted_at: Any = None,
    salary: str = NOT_SPECIFIED,
    source_name: str,
    now: Optional[datetime] = None,
) -> Optional[Dict[str, Any]]:
    """Map one API record onto the shared shape. Returns None when the record is unusable."""
    url = safe_https_url(apply_url)
    title_text = clean_text(title, 200)
    if not url or not title_text:
        return None  # a listing without a working application link is not shown

    now = now or datetime.now(timezone.utc)
    loc_text = _or_unspecified(location)
    company_text = _or_unspecified(company)
    posted = _parse_date(posted_at) if isinstance(posted_at, str) else None
    freshness = _freshness(posted, now)

    return {
        "id": _job_id(source, native_id, url),
        "title": title_text,
        "company": company_text,
        "location": loc_text,
        "country": _or_unspecified(country),
        "description": clean_text(description, DESCRIPTION_MAX_CHARS) or NOT_SPECIFIED,
        "employment_type": _employment_type(title_text, clean_text(raw_employment)),
        "work_mode": _work_mode(title_text, loc_text, clean_text(raw_employment)),
        "salary": salary or NOT_SPECIFIED,
        "posted_at": posted.date().isoformat() if posted else NOT_SPECIFIED,
        "deadline": NOT_SPECIFIED,  # none of the connected APIs provides a deadline
        "freshness": freshness,
        "source": source,
        "source_name": source_name,
        "apply_url": url,
        "fetched_at": now.isoformat(timespec="seconds"),
        "verification": "Listed by the source API. We have not checked this application link.",
    }


# ---------------------------------------------------------------------------
# API adapters
# ---------------------------------------------------------------------------

async def fetch_remotive(client: httpx.AsyncClient, keywords: str, now: datetime) -> List[Dict[str, Any]]:
    params = {"limit": 30}
    if keywords:
        params["search"] = keywords
    resp = await client.get("https://remotive.com/api/remote-jobs", params=params)
    resp.raise_for_status()
    out = []
    for item in resp.json().get("jobs", []):
        job = normalize_job(
            source="remotive",
            native_id=item.get("id"),
            title=item.get("title"),
            company=item.get("company_name"),
            location=item.get("candidate_required_location") or "Remote",
            description=item.get("description"),
            raw_employment=item.get("job_type", ""),
            apply_url=item.get("url"),
            posted_at=item.get("publication_date"),
            salary=_salary_text(raw=item.get("salary")),
            source_name="Remotive",
            now=now,
        )
        if job:
            job["work_mode"] = "Remote"  # the Remotive feed lists remote roles only
            out.append(job)
    return out


async def fetch_adzuna(client: httpx.AsyncClient, keywords: str, location: str, now: datetime) -> Optional[List[Dict[str, Any]]]:
    """Returns None when Adzuna cannot serve this location (not an error)."""
    app_id = os.getenv("ADZUNA_APP_ID")
    app_key = os.getenv("ADZUNA_APP_KEY")
    if not app_id or not app_key:
        return None
    country = ADZUNA_COUNTRY_BY_LOCATION.get((location or "").strip().lower())
    if not country:
        return None
    params = {"app_id": app_id, "app_key": app_key, "results_per_page": 25,
              "content-type": "application/json"}
    if keywords:
        params["what"] = keywords
    resp = await client.get(f"https://api.adzuna.com/v1/api/jobs/{country}/search/1", params=params)
    resp.raise_for_status()
    out = []
    for item in resp.json().get("results", []):
        job = normalize_job(
            source="adzuna",
            native_id=item.get("id"),
            title=item.get("title"),
            company=(item.get("company") or {}).get("display_name"),
            location=(item.get("location") or {}).get("display_name"),
            country=country.upper(),
            description=item.get("description"),
            raw_employment=f"{item.get('contract_time') or ''} {item.get('contract_type') or ''}",
            apply_url=item.get("redirect_url"),
            posted_at=item.get("created"),
            salary=_salary_text(item.get("salary_min"), item.get("salary_max")),
            source_name="Adzuna",
            now=now,
        )
        if job:
            out.append(job)
    return out


async def fetch_jooble(client: httpx.AsyncClient, keywords: str, location: str, now: datetime) -> Optional[List[Dict[str, Any]]]:
    key = os.getenv("JOOBLE_API_KEY")
    if not key:
        return None
    body = {"keywords": keywords or "jobs", "location": location or "Pakistan", "page": "1"}
    resp = await client.post(f"https://jooble.org/api/{key}", json=body)
    resp.raise_for_status()
    out = []
    for item in resp.json().get("jobs", []):
        job = normalize_job(
            source="jooble",
            native_id=item.get("id"),
            title=item.get("title"),
            company=item.get("company"),
            location=item.get("location"),
            description=item.get("snippet"),
            raw_employment=item.get("type", ""),
            apply_url=item.get("link"),
            posted_at=item.get("updated"),
            salary=_salary_text(raw=item.get("salary")),
            source_name="Jooble",
            now=now,
        )
        if job:
            out.append(job)
    return out


# ---------------------------------------------------------------------------
# Search orchestration, duplicates, sorting and cache
# ---------------------------------------------------------------------------

_cache: Dict[Tuple[str, str, str], Tuple[float, Dict[str, Any]]] = {}


def clear_cache() -> None:
    _cache.clear()


def _dedupe(jobs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen = set()
    unique = []
    for job in jobs:
        key = _dedupe_key(job["title"], job["company"], job["location"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(job)
    return unique


_FRESHNESS_RANK = {"recent": 0, "older": 1, "unknown": 2, "old": 3}


def _sort(jobs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Newest postings first; undated listings last. Freshness groups keep recent ones on top."""
    newest_first = sorted(
        jobs,
        key=lambda j: j["posted_at"] if j["posted_at"] != NOT_SPECIFIED else "",
        reverse=True,
    )
    return sorted(newest_first, key=lambda j: _FRESHNESS_RANK.get(j["freshness"], 2))


async def search_jobs(keywords: str, location: str, limit: int = 25) -> Dict[str, Any]:
    keywords = clean_text(keywords, 100)
    location = clean_text(location, 100) or "Pakistan"
    limit = max(1, min(limit, MAX_RESULTS))

    cache_key = (keywords.lower(), location.lower(), str(limit))
    ttl = _cache_ttl_seconds()
    cached = _cache.get(cache_key)
    if cached and time.monotonic() - cached[0] < ttl:
        return cached[1]

    now = datetime.now(timezone.utc)
    warnings: List[str] = []
    sources_used: List[str] = []
    tasks = []
    names = []

    async with httpx.AsyncClient(timeout=HTTP_TIMEOUT_SECONDS, follow_redirects=False,
                                 headers={"User-Agent": "UOT-Career-AI/1.0 (job listing aggregator)"}) as client:
        if _env_flag("JOB_SOURCE_REMOTIVE_ENABLED", True) and location.lower() in {"remote", "worldwide", "international"}:
            tasks.append(fetch_remotive(client, keywords, now))
            names.append("Remotive")
        if os.getenv("ADZUNA_APP_ID") and os.getenv("ADZUNA_APP_KEY"):
            if location.lower() in ADZUNA_COUNTRY_BY_LOCATION:
                tasks.append(fetch_adzuna(client, keywords, location, now))
                names.append("Adzuna")
            else:
                warnings.append("Adzuna does not cover this location, so it was skipped.")
        if os.getenv("JOOBLE_API_KEY"):
            tasks.append(fetch_jooble(client, keywords, location, now))
            names.append("Jooble")

        results = await asyncio.gather(*tasks, return_exceptions=True) if tasks else []

    jobs: List[Dict[str, Any]] = []
    for name, result in zip(names, results):
        if isinstance(result, Exception):
            logger.warning("%s job search failed: %s", name, type(result).__name__)
            warnings.append(f"{name} is unavailable right now. Try again later.")
            continue
        if result is None:
            continue
        sources_used.append(name)
        jobs.extend(result)

    if not names:
        warnings.append("No job API is configured yet, so only search links are available. "
                        "See the setup notes for how to add free API keys.")

    jobs = _sort(_dedupe(jobs))[:limit]
    payload = {
        "query": {"keywords": keywords, "location": location},
        "jobs": jobs,
        "sources_used": sources_used,
        "warnings": warnings,
        "links": build_link_platforms(keywords, location),
        "fetched_at": now.isoformat(timespec="seconds"),
        "cache_ttl_seconds": ttl,
    }
    _cache[cache_key] = (time.monotonic(), payload)
    return payload
