import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

import job_sources
from job_sources import (
    NOT_SPECIFIED,
    build_link_platforms,
    clean_text,
    fetch_adzuna,
    fetch_jooble,
    fetch_remotive,
    normalize_job,
    safe_https_url,
    search_jobs,
)

NOW = datetime(2026, 12, 14, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def no_job_keys(monkeypatch):
    for name in ("ADZUNA_APP_ID", "ADZUNA_APP_KEY", "JOOBLE_API_KEY", "JOB_SOURCE_REMOTIVE_ENABLED"):
        monkeypatch.delenv(name, raising=False)
    # Scraped boards default to ON in production; keep this suite offline.
    for name in ("JOB_SOURCE_ROZEE_ENABLED", "JOB_SOURCE_MUSTAKBIL_ENABLED", "JOB_SOURCE_BRIGHTSPYRE_ENABLED"):
        monkeypatch.setenv(name, "false")
    job_sources.clear_cache()
    yield
    job_sources.clear_cache()


def base_job(**overrides):
    fields = dict(
        source="test", native_id="1", title="Python Developer", company="Acme",
        location="Peshawar, Pakistan", apply_url="https://example.com/apply/1",
        source_name="Test", now=NOW,
    )
    fields.update(overrides)
    return normalize_job(**fields)


# ---------- normalisation and "Not specified" rules ----------

def test_listing_without_https_apply_link_is_dropped():
    assert base_job(apply_url="http://example.com/a") is None
    assert base_job(apply_url="javascript:alert(1)") is None
    assert base_job(apply_url=None) is None
    assert safe_https_url("https://ok.example/x") == "https://ok.example/x"


def test_listing_without_title_is_dropped():
    assert base_job(title="   ") is None


def test_missing_fields_are_reported_not_invented():
    job = base_job(company=None, location=None, posted_at=None, salary=NOT_SPECIFIED)
    assert job["company"] == NOT_SPECIFIED
    assert job["location"] == NOT_SPECIFIED
    assert job["posted_at"] == NOT_SPECIFIED
    assert job["salary"] == NOT_SPECIFIED
    assert job["deadline"] == NOT_SPECIFIED  # never invented
    assert job["freshness"] == "unknown"


def test_html_is_stripped_and_description_capped():
    job = base_job(description="<p>Build <b>APIs</b> &amp; tools</p>" + "x" * 1000)
    assert "<" not in job["description"]
    assert "&amp;" not in job["description"]
    assert len(job["description"]) <= job_sources.DESCRIPTION_MAX_CHARS


def test_freshness_groups_by_posting_age():
    assert base_job(posted_at="2026-12-10")["freshness"] == "recent"
    assert base_job(posted_at="2026-10-20")["freshness"] == "older"
    assert base_job(posted_at="2025-01-01")["freshness"] == "old"


def test_employment_type_and_work_mode_are_only_set_when_stated():
    intern = base_job(title="Machine Learning Intern", raw_employment="")
    assert intern["employment_type"] == "Internship"
    remote = base_job(title="Backend Engineer (Remote)", location="Worldwide")
    assert remote["work_mode"] == "Remote"
    plain = base_job(title="Clerk", location="Peshawar", raw_employment="")
    assert plain["employment_type"] == NOT_SPECIFIED
    assert plain["work_mode"] == NOT_SPECIFIED


def test_listing_states_it_was_not_verified_by_us():
    job = base_job()
    assert "not checked" in job["verification"].lower()
    assert job["source_name"] == "Test"


def test_clean_text_handles_empty_and_none():
    assert clean_text(None) == ""
    assert clean_text("  a   b ") == "a b"


# ---------- link-out platforms ----------

def test_link_platforms_encode_the_query_and_keep_known_sites():
    links = build_link_platforms("AI Engineer", "Peshawar")
    names = {link["name"] for link in links}
    assert {"Rozee.pk", "LinkedIn Jobs", "Indeed", "Glassdoor", "PaperPk.com"} <= names
    rozee = next(link for link in links if link["id"] == "rozee")
    assert "AI+Engineer" in rozee["url"] or "AI%20Engineer" in rozee["url"]
    assert all(link["url"].startswith("https://") for link in links)


# ---------- adapters, using a mock HTTP transport (no network) ----------

def mock_client(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def test_adzuna_maps_api_records_and_skips_unsupported_locations(monkeypatch):
    monkeypatch.setenv("ADZUNA_APP_ID", "id")
    monkeypatch.setenv("ADZUNA_APP_KEY", "key")
    payload = {"results": [{
        "id": "99", "title": "Data Analyst", "description": "<i>SQL</i> work",
        "redirect_url": "https://www.adzuna.com/details/99",
        "created": "2026-12-01T10:00:00Z", "company": {"display_name": "Globex"},
        "location": {"display_name": "London"}, "salary_min": 40000, "salary_max": 50000,
        "contract_time": "full_time",
    }]}

    def handler(request):
        assert request.url.path.endswith("/jobs/gb/search/1")
        return httpx.Response(200, json=payload)

    async def run():
        async with mock_client(handler) as client:
            return await fetch_adzuna(client, "data analyst", "UK", NOW)

    jobs = asyncio.run(run())
    assert len(jobs) == 1
    assert jobs[0]["company"] == "Globex"
    assert jobs[0]["employment_type"] == "Full-time"
    assert jobs[0]["salary"].startswith("40,000 – 50,000")

    async def pakistan():
        async with mock_client(handler) as client:
            return await fetch_adzuna(client, "data analyst", "Pakistan", NOW)

    assert asyncio.run(pakistan()) is None  # Adzuna does not serve Pakistan


def test_remotive_and_jooble_adapters_map_fields(monkeypatch):
    monkeypatch.setenv("JOOBLE_API_KEY", "k")

    def handler(request):
        if "remotive" in request.url.host:
            return httpx.Response(200, json={"jobs": [{
                "id": 7, "url": "https://remotive.com/j/7", "title": "Frontend Developer",
                "company_name": "Initech", "candidate_required_location": "Worldwide",
                "job_type": "full_time", "publication_date": "2026-12-10T00:00:00",
                "description": "<p>React</p>", "salary": "",
            }]})
        return httpx.Response(200, json={"jobs": [{
            "id": "j1", "title": "Junior Developer", "company": "Hooli",
            "location": "Lahore", "link": "https://jooble.org/desc/1",
            "snippet": "Python", "updated": "2026-12-11", "salary": "",
        }]})

    async def run():
        async with mock_client(handler) as client:
            remote = await fetch_remotive(client, "frontend", NOW)
            jooble = await fetch_jooble(client, "developer", "Pakistan", NOW)
            return remote, jooble

    remote, jooble = asyncio.run(run())
    assert remote[0]["work_mode"] == "Remote"
    assert remote[0]["apply_url"] == "https://remotive.com/j/7"
    assert jooble[0]["location"] == "Lahore"
    assert jooble[0]["salary"] == NOT_SPECIFIED


# ---------- search orchestration ----------

def test_search_with_no_keys_returns_links_and_no_fake_jobs():
    result = asyncio.run(search_jobs("Python Developer", "Pakistan"))
    assert result["jobs"] == []
    assert result["sources_used"] == []
    assert any("No job API is configured" in w for w in result["warnings"])
    assert len(result["links"]) >= 5


def test_duplicates_across_sources_are_removed(monkeypatch):
    monkeypatch.setenv("JOOBLE_API_KEY", "k")
    same = {"id": "a", "title": "Python Developer", "company": "Acme", "location": "Lahore",
            "link": "https://jooble.org/x", "updated": "2026-12-12", "snippet": "", "salary": ""}

    def handler(request):
        return httpx.Response(200, json={"jobs": [same, dict(same, id="b", link="https://jooble.org/y")]})

    original = job_sources.httpx.AsyncClient

    class Patched(original):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(job_sources.httpx, "AsyncClient", Patched)
    result = asyncio.run(search_jobs("python", "Lahore"))
    assert len(result["jobs"]) == 1
    assert result["sources_used"] == ["Jooble"]


def test_api_failure_is_reported_as_a_warning_not_a_crash(monkeypatch):
    monkeypatch.setenv("JOOBLE_API_KEY", "k")

    def handler(request):
        return httpx.Response(500)

    original = job_sources.httpx.AsyncClient

    class Patched(original):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(job_sources.httpx, "AsyncClient", Patched)
    result = asyncio.run(search_jobs("python", "Lahore"))
    assert result["jobs"] == []
    assert any("Jooble is unavailable" in w for w in result["warnings"])


def test_results_are_cached(monkeypatch):
    calls = {"n": 0}

    monkeypatch.setenv("JOOBLE_API_KEY", "k")

    def handler(request):
        calls["n"] += 1
        return httpx.Response(200, json={"jobs": []})

    original = job_sources.httpx.AsyncClient

    class Patched(original):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(job_sources.httpx, "AsyncClient", Patched)
    asyncio.run(search_jobs("python", "Lahore"))
    asyncio.run(search_jobs("python", "Lahore"))
    assert calls["n"] == 1  # the second call came from cache


# ---------- routes: authentication is required ----------

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDENT_DB_PATH", str(tmp_path / "test.sqlite3"))
    monkeypatch.setenv("STUDENT_UPLOAD_DIR", str(tmp_path / "pictures"))
    monkeypatch.setenv("STUDENT_JWT_SECRET", "x" * 48)
    roster = tmp_path / "roster.csv"
    roster.write_text("registration_number,full_name\nEXAMPLE-0001,Example Student One\n", encoding="utf-8")
    from import_roster import import_roster
    import_roster(roster)
    from main import app
    return TestClient(app)


def test_jobs_routes_require_login(client):
    assert client.get("/api/jobs/search?q=python").status_code == 401
    assert client.get("/api/jobs/sources").status_code == 401


def test_logged_in_student_gets_search_payload_and_no_key_values(client, monkeypatch):
    monkeypatch.setenv("JOOBLE_API_KEY", "SECRET-KEY-VALUE")
    reg = client.post("/api/student/register", json={
        "full_name": "Example Student One", "registration_number": "EXAMPLE-0001",
        "password": "GoodPass123", "confirm_password": "GoodPass123"})
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    sources = client.get("/api/jobs/sources", headers=headers)
    assert sources.status_code == 200
    assert "SECRET-KEY-VALUE" not in sources.text
    jooble = next(s for s in sources.json()["sources"] if s["id"] == "jooble")
    assert jooble["configured"] is True

    search = client.get("/api/jobs/search?q=python&location=Pakistan", headers=headers)
    assert search.status_code == 200
    body = search.json()
    assert "jobs" in body and "links" in body
    assert "SECRET-KEY-VALUE" not in json.dumps(body)


def test_search_rejects_one_character_keyword(client):
    reg = client.post("/api/student/register", json={
        "full_name": "Example Student One", "registration_number": "EXAMPLE-0001",
        "password": "GoodPass123", "confirm_password": "GoodPass123"})
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    assert client.get("/api/jobs/search?q=a", headers=headers).status_code == 422
