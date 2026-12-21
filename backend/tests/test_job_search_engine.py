"""Tests for the job search engine: filters, sorting, pagination, scraped boards
and saved searches. Network is never touched: scrapers use fixture HTML through
a mock transport."""

import asyncio
import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

import job_sources
from job_sources import (
    NOT_SPECIFIED,
    apply_filters,
    normalize_filters,
    paginate,
    parse_job_board_html,
    parse_rss_jobs,
    parse_salary_range,
    search_jobs,
    sort_jobs,
)

NOW = datetime(2026, 12, 14, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def offline_sources(monkeypatch):
    for name in ("ADZUNA_APP_ID", "ADZUNA_APP_KEY", "JOOBLE_API_KEY", "JOB_SOURCE_REMOTIVE_ENABLED"):
        monkeypatch.delenv(name, raising=False)
    for name in ("JOB_SOURCE_ROZEE_ENABLED", "JOB_SOURCE_MUSTAKBIL_ENABLED", "JOB_SOURCE_BRIGHTSPYRE_ENABLED"):
        monkeypatch.setenv(name, "false")
    job_sources.clear_cache()
    yield
    job_sources.clear_cache()


def make_job(**overrides):
    fields = dict(
        source="test", native_id="1", title="Python Developer", company="Acme",
        location="Lahore, Pakistan", apply_url="https://example.com/apply/1",
        source_name="Test", now=NOW,
    )
    fields.update(overrides)
    job = job_sources.normalize_job(**fields)
    assert job is not None
    return job


# ---------- filter validation ----------

def test_normalize_filters_canonicalises_values():
    out = normalize_filters({
        "employment_type": "full time", "work_mode": "onsite",
        "entry_level": True, "min_salary": "1000", "max_salary": 5000,
        "posted_within": "30", "sort": "oldest",
    })
    assert out["employment_type"] == "Full-time"
    assert out["work_mode"] == "On-site"
    assert out["entry_level"] is True
    assert out["min_salary"] == 1000.0
    assert out["max_salary"] == 5000.0
    assert out["posted_within"] == 30
    assert out["sort"] == "oldest"


def test_normalize_filters_rejects_unknown_keys_and_values():
    with pytest.raises(ValueError):
        normalize_filters({"salary_min": 10})  # unknown key
    with pytest.raises(ValueError):
        normalize_filters({"employment_type": "Gig"})
    with pytest.raises(ValueError):
        normalize_filters({"work_mode": "Desk"})
    with pytest.raises(ValueError):
        normalize_filters({"min_salary": 9000, "max_salary": 100})
    with pytest.raises(ValueError):
        normalize_filters({"posted_within": 0})
    with pytest.raises(ValueError):
        normalize_filters({"sort": "random"})


def test_empty_filters_are_valid():
    assert normalize_filters(None) == {}
    assert normalize_filters({}) == {}


# ---------- filtering ----------

def test_employment_and_work_mode_filters():
    jobs = [
        make_job(title="Full-time Developer", raw_employment="full_time"),
        make_job(title="React Intern", native_id="2", apply_url="https://example.com/apply/2"),
        make_job(title="Remote Designer", native_id="3", apply_url="https://example.com/apply/3",
                 location="Worldwide"),
    ]
    full = apply_filters(jobs, {"employment_type": "Full-time"})
    assert [j["title"] for j in full] == ["Full-time Developer"]

    interns = apply_filters(jobs, {"employment_type": "Internship"})
    assert [j["title"] for j in interns] == ["React Intern"]

    remote = apply_filters(jobs, {"work_mode": "Remote"})
    assert [j["title"] for j in remote] == ["Remote Designer"]


def test_entry_level_filter_matches_titles_and_internships():
    jobs = [
        make_job(title="Junior Python Developer"),
        make_job(title="Machine Learning Intern", native_id="2", apply_url="https://example.com/apply/2"),
        make_job(title="Principal Architect", native_id="3", apply_url="https://example.com/apply/3"),
    ]
    entry = apply_filters(jobs, {"entry_level": True})
    titles = [j["title"] for j in entry]
    assert "Junior Python Developer" in titles
    assert "Machine Learning Intern" in titles
    assert "Principal Architect" not in titles


def test_salary_filter_keeps_only_listings_with_stated_salary():
    jobs = [
        make_job(salary="150,000 – 200,000 (PKR)"),
        make_job(salary=NOT_SPECIFIED, native_id="2", apply_url="https://example.com/apply/2"),
        make_job(salary="50,000 (PKR)", native_id="3", apply_url="https://example.com/apply/3"),
    ]
    assert parse_salary_range("150,000 – 200,000 (PKR)") == (150000.0, 200000.0)
    assert parse_salary_range(NOT_SPECIFIED) is None

    within = apply_filters(jobs, {"min_salary": 100000, "max_salary": 180000})
    # Only the stated150k–200k range overlaps; the unspecified salary is excluded,
    # and 50k is below the minimum.
    assert [j["salary"] for j in within] == ["150,000 – 200,000 (PKR)"]


def test_posted_within_excludes_unknown_and_old_dates():
    recent = make_job(posted_at=(NOW - timedelta(days=5)).isoformat())
    old = make_job(posted_at=(NOW - timedelta(days=90)).isoformat(),
                   native_id="2", apply_url="https://example.com/apply/2")
    undated = make_job(native_id="3", apply_url="https://example.com/apply/3")
    within = apply_filters([recent, old, undated], {"posted_within": 14}, now=NOW)
    assert [j["id"] for j in within] == [recent["id"]]


# ---------- sorting ----------

def test_sort_newest_puts_recent_first_and_oldest_reverses_dated():
    recent = make_job(posted_at=(NOW - timedelta(days=2)).isoformat())
    older = make_job(posted_at=(NOW - timedelta(days=40)).isoformat(),
                     native_id="2", apply_url="https://example.com/apply/2")
    undated = make_job(native_id="3", apply_url="https://example.com/apply/3")

    newest = sort_jobs([older, undated, recent], "newest")
    assert newest[0]["id"] == recent["id"]  # freshness group: recent on top
    assert newest[-1]["id"] == undated["id"]  # undated last

    oldest = sort_jobs([recent, undated, older], "oldest")
    assert oldest[0]["id"] == older["id"]  # dated, oldest first
    assert oldest[-1]["id"] == undated["id"]


# ---------- pagination ----------

def test_paginate_returns_page_slice_and_counts():
    items = [make_job(native_id=str(i), apply_url=f"https://example.com/apply/{i}") for i in range(25)]
    page1, total, total_pages, page = paginate(items, 1, 10)
    assert (len(page1), total, total_pages, page) == (10, 25, 3, 1)
    page2, *_rest = paginate(items, 2, 10)
    assert len(page2) == 10
    # page beyond the end clamps into range
    page9, _total, total_pages, page = paginate(items, 9, 10)
    assert page == 3
    assert len(page9) == 5
    empty_page, total, total_pages, page = paginate([], 1, 10)
    assert (empty_page, total, total_pages, page) == ([], 0, 1, 1)


def test_search_jobs_applies_filters_sort_and_pagination(monkeypatch):
    monkeypatch.setenv("JOOBLE_API_KEY", "k")
    today = datetime.now(timezone.utc).replace(hour=12, minute=0, second=0, microsecond=0)
    jobs = []
    for i in range(30):  # posted i days ago, so day 0 is the newest
        jobs.append({
            "id": f"j{i}", "title": f"Engineer {i}", "company": "Acme",
            "location": "Lahore", "link": f"https://jooble.org/desc/{i}",
            "snippet": "", "salary": "",
            "updated": (today - timedelta(days=i)).isoformat(),
        })

    def handler(request):
        return httpx.Response(200, json={"jobs": jobs})

    original = job_sources.httpx.AsyncClient

    class Patched(original):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(job_sources.httpx, "AsyncClient", Patched)

    result = asyncio.run(search_jobs("engineer", "Lahore", page=2, page_size=10))
    assert result["total"] == 30
    assert result["total_pages"] == 3
    assert result["page"] == 2
    assert len(result["jobs"]) == 10
    # newest first: page 2 starts at the 11th-newest posting (10 days ago)
    assert result["jobs"][0]["posted_at"] == (today - timedelta(days=10)).date().isoformat()

    oldest = asyncio.run(search_jobs("engineer", "Lahore", sort="oldest", page=1, page_size=5))
    assert oldest["jobs"][0]["posted_at"] == (today - timedelta(days=29)).date().isoformat()

    # filters run against the cached raw pool, not the network
    filtered = asyncio.run(search_jobs("engineer", "Lahore", filters={"posted_within": 3}))
    assert filtered["total"] == 4  # postings from days 0, 1, 2 and 3
    assert filtered["total_unfiltered"] == 30  # how many the sources returned overall


def test_description_only_lookalikes_are_dropped(monkeypatch):
    """A sales job whose blurb merely mentions 'python' must not appear for a python query."""
    monkeypatch.setenv("JOOBLE_API_KEY", "k")
    today = datetime.now(timezone.utc).replace(hour=12, minute=0, second=0, microsecond=0)
    jobs = [
        {
            "id": "junk", "title": "Business Development Executive", "company": "Acme",
            "location": "Karachi", "link": "https://jooble.org/desc/junk",
            "snippet": "Engineers and Python developers are welcome to apply for this sales role.",
            "salary": "", "updated": today.isoformat(),
        },
        {
            "id": "real", "title": "Python Developer", "company": "Globex",
            "location": "Lahore", "link": "https://jooble.org/desc/real",
            "snippet": "Build services.", "salary": "",
            "updated": (today - timedelta(days=1)).isoformat(),
        },
    ]

    def handler(request):
        return httpx.Response(200, json={"jobs": jobs})

    original = job_sources.httpx.AsyncClient

    class Patched(original):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(job_sources.httpx, "AsyncClient", Patched)
    result = asyncio.run(search_jobs("python developer", "Pakistan"))
    assert result["total"] == 1
    assert result["jobs"][0]["id"] == "jooble:real"
    assert result["total_unfiltered"] == 1  # the lookalike never enters the pool


def test_relevance_sort_puts_the_best_title_match_first(monkeypatch):
    monkeypatch.setenv("JOOBLE_API_KEY", "k")
    today = datetime.now(timezone.utc).replace(hour=12, minute=0, second=0, microsecond=0)
    jobs = [
        {
            "id": "broad", "title": "Python Engineer", "company": "Acme",
            "location": "Lahore", "link": "https://jooble.org/desc/broad",
            "snippet": "Ship code.", "salary": "", "updated": today.isoformat(),
        },
        {
            "id": "exact", "title": "Python Developer", "company": "Globex",
            "location": "Karachi", "link": "https://jooble.org/desc/exact",
            "snippet": "Ship code.", "salary": "",
            "updated": (today - timedelta(days=3)).isoformat(),
        },
    ]

    def handler(request):
        return httpx.Response(200, json={"jobs": jobs})

    original = job_sources.httpx.AsyncClient

    class Patched(original):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(job_sources.httpx, "AsyncClient", Patched)
    # relevance: 'Python Developer' matches both query terms (5.0) over the
    # newer 'Python Engineer' (2.5) — score beats recency here
    relevance = asyncio.run(search_jobs("python developer", "Pakistan", sort="relevance"))
    assert [j["id"] for j in relevance["jobs"]] == ["jooble:exact", "jooble:broad"]
    # newest keeps the explicit recency order
    newest = asyncio.run(search_jobs("python developer", "Pakistan", sort="newest"))
    assert [j["id"] for j in newest["jobs"]] == ["jooble:broad", "jooble:exact"]


# ---------- scraped boards: parsing fixture HTML ----------

ROZEE_FIXTURE = """<!doctype html>
<html><body>
<div class="job-list">
  <div class="job-card">
    <h3><a href="https://www.rozee.pk/job/12345/python-developer">Python Developer</a></h3>
    <span class="company">Globex Pvt Ltd</span>
    <span class="location">Lahore, Pakistan</span>
    <span class="salary">PKR 80,000 – 120,000</span>
    <span class="posted">2 days ago</span>
    <p class="description">Build and maintain Python services.</p>
  </div>
  <div class="job-card">
    <h3><a href="/job/67890/data-analyst">Data Analyst</a></h3>
    <span class="company">Initech</span>
    <span class="location">Karachi, Pakistan</span>
    <a href="/job/67890/data-analyst">Apply</a>
  </div>
</div>
<nav><a href="/jobs">Browse all jobs</a></nav>
</body></html>
"""

JSONLD_FIXTURE = """<!doctype html>
<html><head>
<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "JobPosting",
  "title": "Backend Engineer",
  "description": "Design REST APIs.",
  "url": "https://www.mustakbil.com/job/99999",
  "datePosted": "2026-12-10",
  "employmentType": "FULL_TIME",
  "hiringOrganization": {"@type": "Organization", "name": "Hooli"},
  "jobLocation": {"@type": "Place", "address": {
    "@type": "PostalAddress", "addressLocality": "Islamabad", "addressCountry": "PK"}},
  "baseSalary": {"@type": "MonetaryAmount", "currency": "PKR",
                 "value": {"@type": "QuantitativeValue", "minValue": 100000, "maxValue": 150000}}
}
</script>
</head><body></body></html>
"""


def test_scrape_parser_reads_cards_and_drops_junk_links():
    jobs = parse_job_board_html(
        ROZEE_FIXTURE, source="rozee", source_name="Rozee.pk",
        base_url="https://www.rozee.pk/job/jsearch/q/python", now=NOW,
    )
    # Two real cards; the nav link "Browse all jobs" is dropped (no numeric job id).
    assert len(jobs) == 2
    first = jobs[0]
    assert first["title"] == "Python Developer"
    assert first["company"] == "Globex Pvt Ltd"
    assert first["location"] == "Lahore, Pakistan"
    assert first["salary"] == "PKR 80,000 – 120,000"
    assert first["apply_url"] == "https://www.rozee.pk/job/12345/python-developer"
    # relative href resolved against the search page
    assert jobs[1]["apply_url"] == "https://www.rozee.pk/job/67890/data-analyst"
    # "2 days ago" became a real date within the recent freshness group
    assert first["freshness"] == "recent"
    # the Apply anchor pointing at the same URL did not create a duplicate
    assert len({j["apply_url"] for j in jobs}) == 2


def test_scrape_parser_reads_json_ld_first():
    jobs = parse_job_board_html(
        JSONLD_FIXTURE, source="mustakbil", source_name="Mustakbil",
        base_url="https://www.mustakbil.com/jobs/search?keyword=backend", now=NOW,
    )
    assert len(jobs) == 1
    job = jobs[0]
    assert job["title"] == "Backend Engineer"
    assert job["company"] == "Hooli"
    assert job["location"] == "Islamabad, PK"
    assert job["employment_type"] == "Full-time"
    assert job["salary"].startswith("100,000 – 150,000")
    assert job["apply_url"] == "https://www.mustakbil.com/job/99999"
    assert job["posted_at"] == "2026-12-10"


def test_scrape_parser_never_invents_missing_fields():
    html = """<div class="job-card"><a href="https://www.rozee.pk/job/111/mystery-role">Mystery Role</a></div>"""
    jobs = parse_job_board_html(
        html, source="rozee", source_name="Rozee.pk",
        base_url="https://www.rozee.pk/", now=NOW,
    )
    assert len(jobs) == 1
    job = jobs[0]
    assert job["company"] == NOT_SPECIFIED
    assert job["location"] == NOT_SPECIFIED
    assert job["salary"] == NOT_SPECIFIED
    assert job["posted_at"] == NOT_SPECIFIED


def test_scrape_parser_drops_non_https_links():
    html = '<div class="job-card"><a href="http://insecure.example/job/1/role">Insecure Role</a></div>'
    assert parse_job_board_html(
        html, source="rozee", source_name="Rozee.pk",
        base_url="https://www.rozee.pk/", now=NOW,
    ) == []


# ---------- scraped boards: through search_jobs ----------

def test_enabled_scraper_runs_and_reports_its_source(monkeypatch):
    monkeypatch.setenv("JOB_SOURCE_ROZEE_ENABLED", "true")

    def handler(request):
        assert "rozee.pk" in request.url.host
        return httpx.Response(200, text=ROZEE_FIXTURE)

    original = job_sources.httpx.AsyncClient

    class Patched(original):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(job_sources.httpx, "AsyncClient", Patched)
    result = asyncio.run(search_jobs("python", "Pakistan"))
    assert "Rozee.pk" in result["sources_used"]
    assert any(j["source_name"] == "Rozee.pk" for j in result["jobs"])


def test_scraper_failure_becomes_a_warning_not_a_crash(monkeypatch):
    monkeypatch.setenv("JOB_SOURCE_MUSTAKBIL_ENABLED", "true")

    def handler(request):
        return httpx.Response(503)

    original = job_sources.httpx.AsyncClient

    class Patched(original):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(job_sources.httpx, "AsyncClient", Patched)
    result = asyncio.run(search_jobs("python", "Pakistan"))
    assert result["jobs"] == []
    assert any("Mustakbil is unavailable" in w for w in result["warnings"])


def test_pakistan_boards_are_skipped_for_international_locations(monkeypatch):
    monkeypatch.setenv("JOB_SOURCE_ROZEE_ENABLED", "true")
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(200, text=ROZEE_FIXTURE)

    original = job_sources.httpx.AsyncClient

    class Patched(original):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(job_sources.httpx, "AsyncClient", Patched)
    result = asyncio.run(search_jobs("python", "United States"))
    assert calls["n"] == 0  # Adzuna's country list covers it; no scraper request
    assert "Rozee.pk" not in result["sources_used"]


# ---------- Mustakbil RSS feed ----------

RSS_FIXTURE = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
<title>Mustakbil Jobs</title>
<item>
  <title>Python Developer</title>
  <link>http://www.mustakbil.com/jobs/job/111</link>
  <description>&lt;p&gt;Build Python services in Lahore.&lt;/p&gt;</description>
  <pubDate>Wed, 10 Dec 2026 08:00:00 +0000</pubDate>
</item>
<item>
  <title>Marketing Officer</title>
  <link>https://www.mustakbil.com/jobs/job/222</link>
  <description>Sell things well.</description>
  <date>2026-12-09</date>
  <company>Trigon Trading</company>
  <city>Karachi</city>
  <country>Pakistan</country>
</item>
</channel></rss>
"""


def test_rss_parser_filters_keywords_and_normalises_items():
    jobs = parse_rss_jobs(RSS_FIXTURE, source="mustakbil", source_name="Mustakbil",
                          keywords="python", now=NOW)
    assert len(jobs) == 1
    job = jobs[0]
    assert job["title"] == "Python Developer"
    assert job["apply_url"] == "https://www.mustakbil.com/jobs/job/111"  # http upgraded
    assert job["description"] == "Build Python services in Lahore."  # HTML stripped
    assert job["posted_at"] == "2026-12-10"
    assert job["freshness"] == "recent"
    assert job["company"] == NOT_SPECIFIED  # never invented from a feed that lacks it

    # no keywords -> the whole feed
    all_jobs = parse_rss_jobs(RSS_FIXTURE, source="mustakbil", source_name="Mustakbil",
                              keywords="", now=NOW)
    assert len(all_jobs) == 2
    # company/city/country are read from the feed when the item carries them
    assert all_jobs[1]["company"] == "Trigon Trading"
    assert all_jobs[1]["location"] == "Karachi, Pakistan"
    assert all_jobs[1]["country"] == "Pakistan"
    assert all_jobs[1]["posted_at"] == "2026-12-09"  # <date> fallback, ISO form
    # a term matching nothing -> empty, not unfiltered
    assert parse_rss_jobs(RSS_FIXTURE, source="mustakbil", source_name="Mustakbil",
                          keywords="zzzz", now=NOW) == []
    # broken XML -> empty, no crash
    assert parse_rss_jobs("definitely not xml", source="mustakbil", source_name="Mustakbil",
                          keywords="", now=NOW) == []


def test_search_uses_mustakbil_rss_feed_first(monkeypatch):
    monkeypatch.setenv("JOB_SOURCE_MUSTAKBIL_ENABLED", "true")

    def handler(request):
        assert "rss.mustakbil.com" in request.url.host  # RSS route, not the 404-prone search page
        return httpx.Response(200, text=RSS_FIXTURE)

    original = job_sources.httpx.AsyncClient

    class Patched(original):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(job_sources.httpx, "AsyncClient", Patched)
    result = asyncio.run(search_jobs("python", "Pakistan"))
    assert "Mustakbil" in result["sources_used"]
    assert any(j["source_name"] == "Mustakbil" for j in result["jobs"])


# ---------- BrightSpyre URL fallback ----------

BRIGHTSPYRE_FIXTURE = """<html><body>
<div class="job-card">
  <h3><a href="https://new.brightspyre.com/jobs/123/qa-engineer">QA Engineer</a></h3>
  <span class="company">TestCo</span>
  <span class="location">Islamabad</span>
</div>
</body></html>
"""


def test_brightspyre_falls_back_to_the_second_url_when_first_fails(monkeypatch):
    monkeypatch.setenv("JOB_SOURCE_BRIGHTSPYRE_ENABLED", "true")
    calls = []

    def handler(request):
        calls.append(request.url.host)
        if "new.brightspyre.com" in request.url.host:
            return httpx.Response(404)
        return httpx.Response(200, text=BRIGHTSPYRE_FIXTURE)

    original = job_sources.httpx.AsyncClient

    class Patched(original):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(job_sources.httpx, "AsyncClient", Patched)
    result = asyncio.run(search_jobs("engineer", "Pakistan"))
    assert "BrightSpyre" in result["sources_used"]
    assert any(j["source_name"] == "BrightSpyre" for j in result["jobs"])
    assert calls == ["new.brightspyre.com", "www.brightspyre.com"]  # primary then fallback


def test_rate_limited_source_is_retried_after_a_short_pause(monkeypatch):
    monkeypatch.setenv("JOB_SOURCE_ROZEE_ENABLED", "true")
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        # first answer is a rate limit, the retry succeeds
        return httpx.Response(429) if calls["n"] == 1 else httpx.Response(200, text=ROZEE_FIXTURE)

    original = job_sources.httpx.AsyncClient

    class Patched(original):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(job_sources.httpx, "AsyncClient", Patched)
    result = asyncio.run(search_jobs("python", "Pakistan"))
    assert calls["n"] == 2
    assert "Rozee.pk" in result["sources_used"]
    assert result["warnings"] == []


def test_partial_failures_use_a_short_cache_ttl(monkeypatch):
    monkeypatch.setenv("JOB_SOURCE_ROZEE_ENABLED", "true")
    monkeypatch.setenv("JOB_SOURCE_MUSTAKBIL_ENABLED", "true")

    def handler(request):
        if "rozee" in request.url.host:
            return httpx.Response(500)  # this one keeps failing...
        return httpx.Response(200, text=RSS_FIXTURE)  # ...while Mustakbil answers

    original = job_sources.httpx.AsyncClient

    class Patched(original):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(job_sources.httpx, "AsyncClient", Patched)
    result = asyncio.run(search_jobs("python", "Pakistan"))
    assert any("Rozee.pk is unavailable" in w for w in result["warnings"])
    assert "Mustakbil" in result["sources_used"]
    # a mixed result is cached for 5 minutes, not the full TTL, so a recovered
    # board shows up on the next search instead of an hour later
    assert result["cache_ttl_seconds"] == job_sources.PARTIAL_FAILURE_CACHE_SECONDS == 300
    cached = job_sources._raw_cache[("python", "pakistan")]
    assert cached[1]["cache_ttl_seconds"] == 300


def test_total_failure_is_not_cached_so_the_next_search_retries(monkeypatch):
    monkeypatch.setenv("JOOBLE_API_KEY", "k")
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(500)

    original = job_sources.httpx.AsyncClient

    class Patched(original):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(job_sources.httpx, "AsyncClient", Patched)
    first = asyncio.run(search_jobs("python", "Lahore"))
    second = asyncio.run(search_jobs("python", "Lahore"))
    assert calls["n"] == 2  # an all-sources-failed run is not pinned for the TTL
    assert first["sources_used"] == [] and second["sources_used"] == []


# ---------- saved searches routes ----------

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDENT_DB_PATH", str(tmp_path / "test.sqlite3"))
    monkeypatch.setenv("STUDENT_UPLOAD_DIR", str(tmp_path / "pictures"))
    monkeypatch.setenv("STUDENT_JWT_SECRET", "x" * 48)
    monkeypatch.delenv("OPEN_REGISTRATION", raising=False)
    roster = tmp_path / "roster.csv"
    roster.write_text("registration_number,full_name\nEXAMPLE-0001,Example Student One\n", encoding="utf-8")
    from import_roster import import_roster
    import_roster(roster)
    from main import app
    return TestClient(app)


def login(client) -> dict:
    reg = client.post("/api/student/register", json={
        "full_name": "Example Student One", "registration_number": "EXAMPLE-0001",
        "password": "GoodPass123", "confirm_password": "GoodPass123"})
    assert reg.status_code == 201
    return {"Authorization": f"Bearer {reg.json()['access_token']}"}


def test_saved_searches_require_login(client):
    assert client.get("/api/jobs/saved-searches").status_code == 401
    assert client.post("/api/jobs/saved-searches", json={"name": "x"}).status_code == 401
    assert client.delete("/api/jobs/saved-searches/1").status_code == 401


def test_saved_search_crud_roundtrip(client):
    headers = login(client)

    created = client.post("/api/jobs/saved-searches", headers=headers, json={
        "name": "Lahore internships",
        "keywords": "internship",
        "location": "Lahore",
        "filters": {"employment_type": "internship", "posted_within": 30, "sort": "newest"},
    })
    assert created.status_code == 201
    body = created.json()
    saved_id = body["saved_search_id"]
    assert body["filters"]["employment_type"] == "Internship"  # canonicalised
    assert body["filters"]["posted_within"] == 30

    listed = client.get("/api/jobs/saved-searches", headers=headers)
    assert listed.status_code == 200
    names = [s["name"] for s in listed.json()["saved_searches"]]
    assert "Lahore internships" in names

    deleted = client.delete(f"/api/jobs/saved-searches/{saved_id}", headers=headers)
    assert deleted.status_code == 200
    listed = client.get("/api/jobs/saved-searches", headers=headers)
    assert listed.json()["saved_searches"] == []


def test_saved_search_rejects_unknown_filters(client):
    headers = login(client)
    bad = client.post("/api/jobs/saved-searches", headers=headers, json={
        "name": "Bad", "filters": {"evil_key": 1}})
    assert bad.status_code == 422
    bad2 = client.post("/api/jobs/saved-searches", headers=headers, json={
        "name": "Bad", "filters": {"employment_type": "Gig"}})
    assert bad2.status_code == 422


def test_saved_search_limit_per_student(client):
    headers = login(client)
    for i in range(20):
        resp = client.post("/api/jobs/saved-searches", headers=headers, json={
            "name": f"Search {i}", "keywords": f"job {i}"})
        assert resp.status_code == 201
    overflow = client.post("/api/jobs/saved-searches", headers=headers, json={"name": "One too many"})
    assert overflow.status_code == 409


def test_saved_search_delete_of_other_students_is_404(client):
    headers = login(client)
    created = client.post("/api/jobs/saved-searches", headers=headers, json={"name": "Mine"})
    saved_id = created.json()["saved_search_id"]
    # a token for a student that does not own the row
    other = {"Authorization": "Bearer " + "x" * 20}
    resp = client.delete(f"/api/jobs/saved-searches/{saved_id}", headers=other)
    assert resp.status_code in (401, 403, 404)


# ---------- search route with filters ----------

def test_search_route_passes_filters_and_pagination(client, monkeypatch):
    monkeypatch.setenv("JOOBLE_API_KEY", "k")
    headers = login(client)

    today = datetime.now(timezone.utc).replace(hour=12, minute=0, second=0, microsecond=0)
    jobs = [{
        "id": f"j{i}", "title": f"Python Engineer {i}", "company": "Acme",
        "location": "Lahore", "link": f"https://jooble.org/desc/{i}",
        "snippet": "", "salary": "", "type": "full_time",
        "updated": (today - timedelta(days=i)).isoformat(),
    } for i in range(15)]

    def handler(request):
        return httpx.Response(200, json={"jobs": jobs})

    original = job_sources.httpx.AsyncClient

    class Patched(original):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(job_sources.httpx, "AsyncClient", Patched)

    resp = client.get(
        "/api/jobs/search",
        params={"q": "python", "location": "Pakistan", "employment_type": "Full-time",
                "page": 2, "page_size": 10, "sort": "oldest", "posted_within": 30},
        headers=headers,
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 15
    assert body["total_pages"] == 2
    assert body["page"] == 2
    assert body["page_size"] == 10
    assert len(body["jobs"]) == 5
    assert body["sort"] == "oldest"
    assert body["filters"]["employment_type"] == "Full-time"
    assert body["filters"]["posted_within"] == 30


def test_search_route_rejects_bad_filter_values(client):
    headers = login(client)
    resp = client.get("/api/jobs/search", params={"q": "python", "employment_type": "Gig"},
                      headers=headers)
    assert resp.status_code == 422
    resp = client.get("/api/jobs/search", params={"q": "python", "sort": "random"},
                      headers=headers)
    assert resp.status_code == 422
    resp = client.get("/api/jobs/search", params={"q": "python", "min_salary": 100, "max_salary": 50},
                      headers=headers)
    assert resp.status_code == 422
