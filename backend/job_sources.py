"""Live Jobs module: official job APIs, scraped job-board search pages, filters, sorting,
pagination and caching.

Rules this module follows:
- Only listings returned by an official, documented API or parsed from a job board's own
  search results page are shown. Nothing is generated or invented. Missing fields are
  reported as "Not specified", never guessed.
- Boards without a documented API (Rozee.pk, Mustakbil, BrightSpyre) are read directly at
  their own search URLs. The HTML is parsed defensively (JSON-LD first, then card markup);
  records without a working https application link are dropped rather than guessed.
- Platforms that are not read at all are offered as links that open the platform's own
  search page.
- API keys come from environment variables only and are never sent to the browser.
- Every listing states where it came from and when it was fetched. A listing is never called
  "verified" just because it came from a known platform.
"""

from __future__ import annotations

import asyncio
import html
import json
import logging
import os
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from math import ceil
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote_plus, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

NOT_SPECIFIED = "Not specified"
DESCRIPTION_MAX_CHARS = 600
MAX_RESULTS = 100
MAX_PAGE_SIZE = 50
HTTP_TIMEOUT_SECONDS = 8.0
# Scraped boards are full HTML pages on third-party sites: give them more time,
# follow a few redirect hops, and retry once when the server is flaky.
SCRAPE_TIMEOUT_SECONDS = 15.0
SCRAPE_MAX_REDIRECTS = 3
# Pause before retrying a rate-limited (429) or server-error response.
RETRY_DELAY_SECONDS = 2.0
# When some sources fail but others answer, keep the mixed result only briefly so a
# recovered board is picked up on the next search instead of after the full TTL.
PARTIAL_FAILURE_CACHE_SECONDS = 300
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

# Locations already served by an international API; Pakistan boards are skipped for these.
INTERNATIONAL_LOCATIONS = {"remote", "worldwide", "international"}


# ---------------------------------------------------------------------------
# Link-out platforms (no public job-search API used here)
# ---------------------------------------------------------------------------

LINK_PLATFORMS: List[Dict[str, str]] = [
    {"id": "rozee", "name": "Rozee.pk", "region": "Pakistan",
     "url": "https://www.rozee.pk/job/jsearch/q/{q}"},
    {"id": "mustakbil", "name": "Mustakbil", "region": "Pakistan",
     "url": "https://www.mustakbil.com/"},
    {"id": "brightspyre", "name": "BrightSpyre", "region": "Pakistan",
     "url": "https://new.brightspyre.com/jobs/index22.php?jobsearch={q}"},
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
# Scraped boards (job boards without a documented search API)
# ---------------------------------------------------------------------------

# Public RSS feed for Pakistan jobs (used for Mustakbil — see SCRAPE_SOURCES below).
MUSTAKBIL_RSS_URL = "https://rss.mustakbil.com/jobs-rss?c=162"

SCRAPE_SOURCES: List[Dict[str, Any]] = [
    {"id": "rozee", "name": "Rozee.pk", "enabled_env": "JOB_SOURCE_ROZEE_ENABLED",
     "search_urls": ["https://www.rozee.pk/job/jsearch/q/{q}"]},
    # Mustakbil has no keyword-search page (its listing pages sit behind Cloudflare
    # challenges for datacenter IPs); its public RSS feed is the reliable entry point
    # and keyword matching happens after the fetch, on our side.
    {"id": "mustakbil", "name": "Mustakbil", "enabled_env": "JOB_SOURCE_MUSTAKBIL_ENABLED",
     "rss_url": MUSTAKBIL_RSS_URL,
     "search_urls": ["https://www.mustakbil.com/jobs/search?keyword={q}"],
     "setup": "No key needed. Read from the site's public RSS feed."},
    # The current search page lives on new.brightspyre.com; the old www URL is kept
    # as a fallback in case the site moves it again.
    {"id": "brightspyre", "name": "BrightSpyre", "enabled_env": "JOB_SOURCE_BRIGHTSPYRE_ENABLED",
     "search_urls": [
         "https://new.brightspyre.com/jobs/index22.php?jobsearch={q}",
         "https://www.brightspyre.com/jobs?keyword={q}",
     ]},
]

SCRAPE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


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
    """Which sources are configured. Reports configuration only, never the key values."""
    status: List[Dict[str, Any]] = [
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
    for spec in SCRAPE_SOURCES:
        status.append({
            "id": spec["id"], "name": spec["name"], "type": "scrape",
            "configured": _env_flag(spec["enabled_env"], True),
            "setup": spec.get("setup") or "No key needed. Read directly from the site's own search results page.",
        })
    return status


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
    """Map one API/HTML record onto the shared shape. Returns None when unusable."""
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
        "deadline": NOT_SPECIFIED,  # none of the connected sources provides a deadline
        "freshness": freshness,
        "source": source,
        "source_name": source_name,
        "apply_url": url,
        "fetched_at": now.isoformat(timespec="seconds"),
        "verification": "Listed by the source. We have not checked this application link.",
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
# Scraped board parsers (JSON-LD first, then defensive card markup)
# ---------------------------------------------------------------------------

_CONTAINER_CLASS_RE = re.compile(r"job|vacanc|listing|search[-_]?result|career[-_]?item", re.I)
_COMPANY_CLASS_RE = re.compile(r"company|employer|organisation|organization|hiring", re.I)
_LOCATION_CLASS_RE = re.compile(r"location|city|place|address|addr(?!ess)", re.I)
_SALARY_CLASS_RE = re.compile(r"salary|wage|ctc|stipend|compensation|pay(?!load)", re.I)
_DESC_CLASS_RE = re.compile(r"desc|summary|snippet|details|overview", re.I)
_TYPE_CLASS_RE = re.compile(r"job[-_]?type|employment[-_]?type|position[-_]?type", re.I)
_POSTED_CLASS_RE = re.compile(r"posted|publish|date|time|ago", re.I)
_RELATIVE_AGO_RE = re.compile(
    r"(\d+)\s*(minute|hour|day|week|month)s?\s+ago", re.I
)
_RELATIVE_DELTA = {
    "minute": lambda n: timedelta(minutes=n),
    "hour": lambda n: timedelta(hours=n),
    "day": lambda n: timedelta(days=n),
    "week": lambda n: timedelta(weeks=n),
    "month": lambda n: timedelta(days=30 * n),
}
# Job detail links almost always carry a numeric id; index/search pages do not.
_JOB_HREF_RE = re.compile(r"/jobs?/", re.I)


def _class_text(container: Any, pattern: str) -> str:
    rx = re.compile(pattern, re.I)
    for el in container.find_all(True):
        cls = " ".join(el.get("class") or [])
        if cls and rx.search(cls):
            text = clean_text(el.get_text(" ", strip=True))
            if text:
                return text
    return ""


def _container_posted(container: Any, now: datetime) -> Optional[str]:
    tag = container.find("time")
    if tag is not None:
        parsed = _parse_date(tag.get("datetime") or clean_text(tag.get_text(" ", strip=True)))
        if parsed:
            return parsed.isoformat(timespec="seconds")
    text = _class_text(container, _POSTED_CLASS_RE.pattern)
    if text:
        parsed = _parse_date(text)
        if parsed:
            return parsed.isoformat(timespec="seconds")
        match = _RELATIVE_AGO_RE.search(text)
        if match:
            amount = int(match.group(1))
            unit = match.group(2).lower()
            return (now - _RELATIVE_DELTA[unit](amount)).isoformat(timespec="seconds")
    return None


def _jsonld_salary(value: Any) -> str:
    if not value:
        return NOT_SPECIFIED
    if isinstance(value, str):
        return clean_text(value, 120) or NOT_SPECIFIED
    if isinstance(value, dict):
        inner = value.get("value") if isinstance(value.get("value"), dict) else value
        try:
            lo = float(inner.get("minValue")) if inner.get("minValue") not in (None, "") else None
            hi = float(inner.get("maxValue")) if inner.get("maxValue") not in (None, "") else None
        except (TypeError, ValueError):
            lo = hi = None
        currency = value.get("currency") or inner.get("currency") or ""
        if lo is None and hi is None:
            return NOT_SPECIFIED
        if lo is not None and hi is not None:
            text = f"{lo:,.0f} – {hi:,.0f}"
        else:
            text = f"{lo if lo is not None else hi:,.0f}"
        return clean_text(f"{text} {currency}".strip(), 120)
    return NOT_SPECIFIED


def _jsonld_location(value: Any) -> str:
    if isinstance(value, list):
        value = value[0] if value else None
    if isinstance(value, dict):
        address = value.get("address", value)
        if isinstance(address, dict):
            parts = [
                str(address[key])
                for key in ("addressLocality", "addressRegion", "addressCountry")
                if address.get(key)
            ]
            if parts:
                return ", ".join(parts)
            return clean_text(json.dumps(address, ensure_ascii=False), 200)
        return clean_text(address, 200)
    return clean_text(value, 200)


def _parse_json_ld(soup: Any, *, source: str, source_name: str, now: datetime) -> List[Dict[str, Any]]:
    jobs: List[Dict[str, Any]] = []
    for script in soup.find_all("script", type="application/ld+json"):
        raw = script.string or script.get_text() or ""
        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            continue
        items = data if isinstance(data, list) else [data]
        for item in list(items):
            if isinstance(item, dict) and isinstance(item.get("@graph"), list):
                items.extend(x for x in item["@graph"] if isinstance(x, dict))
        for item in items:
            if not isinstance(item, dict):
                continue
            item_type = item.get("@type")
            types = item_type if isinstance(item_type, list) else [item_type]
            if "JobPosting" not in types:
                continue
            hiring = item.get("hiringOrganization")
            company = None
            if isinstance(hiring, dict):
                company = hiring.get("name")
            elif isinstance(hiring, str):
                company = hiring
            employment = item.get("employmentType")
            if isinstance(employment, list):
                employment = " ".join(str(x) for x in employment)
            job = normalize_job(
                source=source,
                native_id=item.get("identifier") or item.get("url"),
                title=item.get("title"),
                company=company,
                location=_jsonld_location(item.get("jobLocation")),
                description=item.get("description"),
                raw_employment=clean_text(employment),
                apply_url=item.get("url"),
                posted_at=item.get("datePosted"),
                salary=_jsonld_salary(item.get("baseSalary")),
                source_name=source_name,
                now=now,
            )
            if job:
                jobs.append(job)
    return jobs


def _job_container_for(anchor: Any) -> Any:
    node = anchor
    for _ in range(7):
        node = node.parent
        if node is None or not getattr(node, "name", None):
            return None
        if node.name == "body":
            return None
        cls = " ".join(node.get("class") or []) + " " + (node.get("id") or "")
        if _CONTAINER_CLASS_RE.search(cls):
            return node
    return None


def _container_title(container: Any, anchor_text: str) -> str:
    for heading in container.find_all(["h1", "h2", "h3", "h4", "h5"]):
        text = clean_text(heading.get_text(" ", strip=True), 200)
        if len(text) >= 3:
            return text
    if len(anchor_text) >= 5:
        return anchor_text[:200]
    return ""


def _parse_dom_cards(
    soup: Any, *, source: str, source_name: str, base_url: str, now: datetime,
    seen_urls: set,
) -> List[Dict[str, Any]]:
    jobs: List[Dict[str, Any]] = []
    for anchor in soup.find_all("a", href=True):
        href = anchor["href"].strip()
        if href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        url = urljoin(base_url, href)
        parsed = urlparse(url)
        if parsed.scheme != "https" or not parsed.netloc:
            continue
        if url in seen_urls:
            continue
        anchor_text = clean_text(anchor.get_text(" ", strip=True))
        container = _job_container_for(anchor)
        if container is None:
            # Fallback: a link that clearly points at a job detail page (has a numeric id).
            if not (_JOB_HREF_RE.search(parsed.path) and re.search(r"\d", parsed.path)):
                continue
            container = anchor if anchor.name in ("li", "tr", "article") else anchor.find_parent(["li", "tr", "article"])
            if container is None:
                continue
        title = _container_title(container, anchor_text)
        if not title:
            continue
        seen_urls.add(url)
        job = normalize_job(
            source=source,
            native_id=None,
            title=title,
            company=_class_text(container, _COMPANY_CLASS_RE.pattern) or None,
            location=_class_text(container, _LOCATION_CLASS_RE.pattern) or None,
            description=_class_text(container, _DESC_CLASS_RE.pattern) or None,
            raw_employment=_class_text(container, _TYPE_CLASS_RE.pattern),
            apply_url=url,
            posted_at=_container_posted(container, now),
            salary=_class_text(container, _SALARY_CLASS_RE.pattern) or NOT_SPECIFIED,
            source_name=source_name,
            now=now,
        )
        if job:
            jobs.append(job)
    return jobs


def parse_job_board_html(
    html_text: str, *, source: str, source_name: str, base_url: str, now: datetime,
) -> List[Dict[str, Any]]:
    """Parse one job-board search page. JSON-LD JobPosting blocks first, then card markup.

    Records without a title or a working https application link are dropped, never guessed.
    """
    soup = BeautifulSoup(html_text, "html.parser")
    jobs = _parse_json_ld(soup, source=source, source_name=source_name, now=now)
    seen = {job["apply_url"] for job in jobs}
    jobs.extend(_parse_dom_cards(
        soup, source=source, source_name=source_name, base_url=base_url, now=now,
        seen_urls=seen,
    ))
    return jobs


async def _scrape_get(client: httpx.AsyncClient, url: str) -> httpx.Response:
    """GET with browser headers: a few redirect hops, longer timeout, one retry
    on timeouts/connection errors/5xx so a flaky board does not fail the search."""
    current = url
    last_error: Optional[Exception] = None
    for attempt in range(2):
        try:
            resp = await client.get(current, headers=SCRAPE_HEADERS, timeout=SCRAPE_TIMEOUT_SECONDS)
            hops = 0
            while resp.status_code in (301, 302, 303, 307, 308) and hops < SCRAPE_MAX_REDIRECTS:
                location_url = resp.headers.get("location")
                if not location_url:
                    break
                current = urljoin(current, location_url)
                resp = await client.get(current, headers=SCRAPE_HEADERS, timeout=SCRAPE_TIMEOUT_SECONDS)
                hops += 1
            if (resp.status_code == 429 or resp.status_code >= 500) and attempt == 0:
                last_error = httpx.HTTPStatusError(
                    f"status {resp.status_code}", request=resp.request, response=resp,
                )
                await asyncio.sleep(RETRY_DELAY_SECONDS)  # let a rate limit window pass
                continue  # one retry on rate limits and server errors
            resp.raise_for_status()
            return resp
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            last_error = exc
            if attempt == 1:
                raise
    if last_error is not None:
        raise last_error
    raise httpx.TransportError(f"scrape request failed for {url}")


def _rss_child_text(item: ET.Element, name: str) -> str:
    for child in item:
        if child.tag.split("}")[-1] == name:
            return (child.text or "").strip()
    return ""


def parse_rss_jobs(
    xml_text: str, *, source: str, source_name: str, keywords: str, now: datetime,
) -> List[Dict[str, Any]]:
    """Parse an RSS feed of job postings. Keyword matching happens here (the feed
    itself is not searched); records without a working https link are dropped."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []
    terms = [term for term in clean_text(keywords).lower().split() if len(term) >= 2]
    jobs: List[Dict[str, Any]] = []
    for item in root.iter():
        if item.tag.split("}")[-1] != "item":
            continue
        title = _rss_child_text(item, "title")
        link = _rss_child_text(item, "link")
        description = _rss_child_text(item, "description")
        published = _rss_child_text(item, "pubDate") or _rss_child_text(item, "date")
        company = _rss_child_text(item, "company")
        city = _rss_child_text(item, "city")
        country = _rss_child_text(item, "country")
        location = ", ".join(part for part in (city, country) if part) or None
        haystack = f"{title} {description}".lower()
        if terms and not any(term in haystack for term in terms):
            continue
        if link.startswith("http://"):
            link = "https://" + link[len("http://"):]  # same host, https upgrade only
        posted_at = None
        if published:
            try:
                posted_at = parsedate_to_datetime(published).isoformat()
            except (TypeError, ValueError):
                try:
                    posted_at = datetime.fromisoformat(published).isoformat()  # e.g. 2026-12-09
                except (TypeError, ValueError):
                    posted_at = None
        job = normalize_job(
            source=source,
            native_id=None,
            title=title,
            company=company or None,
            location=location,
            country=country or None,
            description=description,
            apply_url=link,
            posted_at=posted_at,
            source_name=source_name,
            now=now,
        )
        if job:
            jobs.append(job)
    return jobs


async def fetch_scraped_board(
    client: httpx.AsyncClient, spec: Dict[str, Any], keywords: str, now: datetime,
) -> List[Dict[str, Any]]:
    """Fetch one scraped board: RSS first when the spec has one, then each search URL
    in order until one returns parseable listings. Raises only if every route fails."""
    last_error: Optional[Exception] = None
    last_empty: Optional[List[Dict[str, Any]]] = None

    rss_url = spec.get("rss_url")
    if rss_url:
        try:
            resp = await _scrape_get(client, rss_url)
            jobs = parse_rss_jobs(
                resp.text, source=spec["id"], source_name=spec["name"],
                keywords=keywords, now=now,
            )
            if jobs:
                return jobs
            last_empty = jobs
        except httpx.HTTPError as exc:
            last_error = exc

    for template in spec.get("search_urls") or []:
        url = template.format(q=quote_plus(keywords or "jobs"))
        try:
            resp = await _scrape_get(client, url)
        except httpx.HTTPError as exc:
            last_error = exc
            continue
        jobs = parse_job_board_html(
            resp.text,
            source=spec["id"],
            source_name=spec["name"],
            base_url=str(resp.url),
            now=now,
        )
        if jobs:
            return jobs
        last_empty = jobs

    if last_empty is not None:
        return last_empty  # routes answered but held no listings: not an error
    if last_error is not None:
        raise last_error
    raise httpx.TransportError(f"no URL configured for {spec.get('id', 'source')}")


# ---------------------------------------------------------------------------
# Filters, sorting and pagination
# ---------------------------------------------------------------------------

EMPLOYMENT_TYPES = ("Full-time", "Part-time", "Internship", "Freelance / Contract")
WORK_MODES = ("Remote", "Hybrid", "On-site")
SORT_OPTIONS = ("relevance", "newest", "oldest")

_FILTER_KEYS = {"employment_type", "work_mode", "entry_level", "min_salary", "max_salary", "posted_within"}

_EMPLOYMENT_CANONICAL = {
    "full-time": "Full-time", "full time": "Full-time", "fulltime": "Full-time",
    "part-time": "Part-time", "part time": "Part-time", "parttime": "Part-time",
    "internship": "Internship", "intern": "Internship",
    "freelance / contract": "Freelance / Contract", "freelance": "Freelance / Contract",
    "contract": "Freelance / Contract",
}
_WORK_MODE_CANONICAL = {
    "remote": "Remote", "hybrid": "Hybrid",
    "on-site": "On-site", "onsite": "On-site", "on site": "On-site",
}
ENTRY_LEVEL_RE = re.compile(r"\b(junior|entry|graduate|trainee|fresher|fresh|associate)\b", re.I)
_SALARY_NUMBER_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")


def normalize_filters(raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Validate and canonicalise a filter dict. Raises ValueError on anything unknown."""
    data = dict(raw or {})
    unknown = set(data) - _FILTER_KEYS - {"sort"}
    if unknown:
        raise ValueError(f"Unknown filter: {sorted(unknown)[0]}.")
    out: Dict[str, Any] = {}

    employment = data.get("employment_type")
    if employment:
        key = str(employment).strip().lower()
        if key not in _EMPLOYMENT_CANONICAL:
            raise ValueError("Unknown employment type filter.")
        out["employment_type"] = _EMPLOYMENT_CANONICAL[key]

    work_mode = data.get("work_mode")
    if work_mode:
        key = str(work_mode).strip().lower()
        if key not in _WORK_MODE_CANONICAL:
            raise ValueError("Unknown work mode filter.")
        out["work_mode"] = _WORK_MODE_CANONICAL[key]

    if data.get("entry_level"):
        out["entry_level"] = True

    min_salary = data.get("min_salary")
    max_salary = data.get("max_salary")
    try:
        lo = float(min_salary) if min_salary not in (None, "") else None
        hi = float(max_salary) if max_salary not in (None, "") else None
    except (TypeError, ValueError):
        raise ValueError("Salary filters must be numbers.")
    if lo is not None and lo < 0 or hi is not None and hi < 0:
        raise ValueError("Salary filters cannot be negative.")
    if lo is not None and hi is not None and lo > hi:
        raise ValueError("Minimum salary cannot exceed maximum salary.")
    if lo is not None:
        out["min_salary"] = lo
    if hi is not None:
        out["max_salary"] = hi

    posted_within = data.get("posted_within")
    if posted_within not in (None, ""):
        try:
            days = int(posted_within)
        except (TypeError, ValueError):
            raise ValueError("Posted-within must be a number of days.")
        if days < 1 or days > 365:
            raise ValueError("Posted-within must be between 1 and 365 days.")
        out["posted_within"] = days

    sort = data.get("sort")
    if sort:
        if sort not in SORT_OPTIONS:
            raise ValueError("Unknown sort option.")
        out["sort"] = sort

    return out


def parse_salary_range(text: Any) -> Optional[Tuple[float, float]]:
    """Extract (low, high) numbers from a stated salary string; None when not stated."""
    if not text or text == NOT_SPECIFIED:
        return None
    found: List[float] = []
    for match in _SALARY_NUMBER_RE.findall(str(text))[:2]:
        try:
            found.append(float(match.replace(",", "")))
        except ValueError:
            continue
    if not found:
        return None
    return min(found), max(found)


def apply_filters(jobs: List[Dict[str, Any]], filters: Dict[str, Any], now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """Filter listings in place-safe fashion. Listings missing required data are excluded
    when a filter needs it (never guessed to fit)."""
    if not filters:
        return list(jobs)
    now = now or datetime.now(timezone.utc)
    employment = filters.get("employment_type")
    work_mode = filters.get("work_mode")
    entry_level = bool(filters.get("entry_level"))
    min_salary = filters.get("min_salary")
    max_salary = filters.get("max_salary")
    posted_within = filters.get("posted_within")

    out = []
    for job in jobs:
        if employment and job["employment_type"] != employment:
            continue
        if work_mode and job["work_mode"] != work_mode:
            continue
        if entry_level and not (
            ENTRY_LEVEL_RE.search(job["title"]) or job["employment_type"] == "Internship"
        ):
            continue
        if min_salary is not None or max_salary is not None:
            salary_range = parse_salary_range(job["salary"])
            if salary_range is None:
                continue  # salary not stated by the source: excluded, never guessed
            lo, hi = salary_range
            if min_salary is not None and hi < min_salary:
                continue
            if max_salary is not None and lo > max_salary:
                continue
        if posted_within is not None:
            posted = _parse_date(job["posted_at"]) if job["posted_at"] != NOT_SPECIFIED else None
            if posted is None:
                continue  # unknown date: excluded from date-filtered views
            if (now - posted).days > posted_within:
                continue
        out.append(job)
    return out


def _sort_newest(jobs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Newest postings first; undated listings last. Freshness groups keep recent on top."""
    newest_first = sorted(
        jobs,
        key=lambda j: j["posted_at"] if j["posted_at"] != NOT_SPECIFIED else "",
        reverse=True,
    )
    return sorted(newest_first, key=lambda j: _FRESHNESS_RANK.get(j["freshness"], 2))


def _sort_oldest(jobs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    dated = sorted(
        [j for j in jobs if j["posted_at"] != NOT_SPECIFIED],
        key=lambda j: j["posted_at"],
    )
    undated = [j for j in jobs if j["posted_at"] == NOT_SPECIFIED]
    return dated + undated


def score_job(job: Dict[str, Any], tokens: List[str]) -> Tuple[float, bool]:
    """Relevance for a keyword query: (score, strong_match).

    A strong match needs a query term in the TITLE — description-only lookalikes
    (a sales job whose blurb mentions "engineer") are dropped instead of
    flooding the results. The description still adds weight so, among strong
    matches, the better-titled ones rank higher.
    """
    score = 0.0
    strong = False
    title = str(job.get("title", "")).lower()
    desc = str(job.get("description", "")).lower()
    for token in tokens:
        if token in title:
            score += 2.5
            strong = True
        if token in desc:
            score += 0.1
    return score, strong


def sort_jobs(jobs: List[Dict[str, Any]], sort: str = "newest") -> List[Dict[str, Any]]:
    if sort == "relevance":
        # stable sort: highest score first, newest first within equal scores
        return sorted(_sort_newest(jobs), key=lambda j: -float(j.get("score", 0.0)))
    if sort == "oldest":
        return _sort_oldest(jobs)
    return _sort_newest(jobs)


def paginate(items: List[Dict[str, Any]], page: int, page_size: int) -> Tuple[List[Dict[str, Any]], int, int, int]:
    """Return (page_slice, total, total_pages, page). The page number is clamped into range."""
    page_size = max(1, min(page_size, MAX_PAGE_SIZE))
    total = len(items)
    total_pages = max(1, ceil(total / page_size))
    page = max(1, min(page, total_pages))
    start = (page - 1) * page_size
    return items[start:start + page_size], total, total_pages, page


# ---------------------------------------------------------------------------
# Search orchestration, duplicates, sorting and cache
# ---------------------------------------------------------------------------

_raw_cache: Dict[Tuple[str, str], Tuple[float, Dict[str, Any]]] = {}


def clear_cache() -> None:
    _raw_cache.clear()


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


def _scrapers_skipped_for(location: str) -> bool:
    """Pakistan boards are skipped for locations already served by an international API."""
    lowered = location.strip().lower()
    return lowered in INTERNATIONAL_LOCATIONS or lowered in ADZUNA_COUNTRY_BY_LOCATION


async def _fetch_raw(keywords: str, location: str) -> Dict[str, Any]:
    """Fetch and merge every enabled source. Result is cached; filters are applied later."""
    cache_key = (keywords.lower(), location.lower())
    ttl = _cache_ttl_seconds()
    cached = _raw_cache.get(cache_key)
    if cached and time.monotonic() - cached[0] < ttl:
        return cached[1]

    now = datetime.now(timezone.utc)
    warnings: List[str] = []
    sources_used: List[str] = []
    tasks = []
    names = []

    async with httpx.AsyncClient(timeout=HTTP_TIMEOUT_SECONDS, follow_redirects=False,
                                 headers={"User-Agent": "UoT-Career-AI/1.0 (job listing aggregator)"}) as client:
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
        if not _scrapers_skipped_for(location):
            for spec in SCRAPE_SOURCES:
                if _env_flag(spec["enabled_env"], True):
                    tasks.append(fetch_scraped_board(client, spec, keywords, now))
                    names.append(spec["name"])

        results = await asyncio.gather(*tasks, return_exceptions=True) if tasks else []

    jobs: List[Dict[str, Any]] = []
    failures: List[str] = []
    for name, result in zip(names, results):
        if isinstance(result, Exception):
            detail = str(result).strip().replace("\n", " ")[:180]
            logger.warning(
                "%s job search failed: %s%s",
                name, type(result).__name__, f": {detail}" if detail else "",
            )
            failures.append(name)
            warnings.append(f"{name} is unavailable right now. Try again later.")
            continue
        if result is None:
            continue
        sources_used.append(name)
        jobs.extend(result)

    if not names:
        warnings.append("No job API is configured yet, so only search links are available. "
                        "See the setup notes for how to add free API keys.")

    cache_ttl = min(ttl, PARTIAL_FAILURE_CACHE_SECONDS) if failures else ttl
    payload = {
        "jobs": sort_jobs(_dedupe(jobs))[:MAX_RESULTS],
        "sources_used": sources_used,
        "warnings": warnings,
        "links": build_link_platforms(keywords, location),
        "fetched_at": now.isoformat(timespec="seconds"),
        "cache_ttl_seconds": cache_ttl,
    }
    if sources_used:
        _raw_cache[cache_key] = (time.monotonic(), payload)
    else:
        # A run where every source failed is transient by nature: do not pin the
        # failure for the whole TTL, let the next search try again.
        logger.info(
            "Job search %r/%r used no sources; result not cached.", keywords, location,
        )
    return payload


async def search_jobs(
    keywords: str,
    location: str,
    limit: int = MAX_RESULTS,
    *,
    filters: Optional[Dict[str, Any]] = None,
    sort: str = "relevance",
    page: int = 1,
    page_size: int = 25,
) -> Dict[str, Any]:
    keywords = clean_text(keywords, 100)
    location = clean_text(location, 100) or "Pakistan"
    sort = sort if sort in SORT_OPTIONS else "relevance"
    page_size = max(1, min(int(page_size), MAX_PAGE_SIZE))
    page = max(1, int(page))
    norm_filters = normalize_filters(filters)

    raw = await _fetch_raw(keywords, location)
    pool = raw["jobs"][: max(1, int(limit))]

    # Relevance gate: with keywords, only titles containing a query term stay in
    # the pool (description-only lookalikes are dropped), each survivor carrying
    # a score for the relevance sort.
    if keywords:
        tokens = [t for t in keywords.lower().split() if len(t) >= 2]
        gated: List[Dict[str, Any]] = []
        for job in pool:
            score, strong = score_job(job, tokens)
            if strong:
                gated.append(job | {"score": score})
        pool = gated

    matched = sort_jobs(apply_filters(pool, norm_filters), sort)
    page_items, total, total_pages, page = paginate(matched, page, page_size)

    return {
        "query": {"keywords": keywords, "location": location},
        "jobs": page_items,
        "total": total,
        "total_unfiltered": len(pool),
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "sort": sort,
        "filters": norm_filters,
        "sources_used": raw["sources_used"],
        "warnings": raw["warnings"],
        "links": raw["links"],
        "fetched_at": raw["fetched_at"],
        "cache_ttl_seconds": raw["cache_ttl_seconds"],
    }
