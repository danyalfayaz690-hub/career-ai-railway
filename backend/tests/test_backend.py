import asyncio
import os
import time
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from openai import APIConnectionError

import career_agent
import routes
from main import app


from student_auth import get_current_student


@pytest.fixture(autouse=True)
def _signed_in_student():
    """Public chat now requires a verified student login; these tests cover the chat logic itself."""
    app.dependency_overrides[get_current_student] = lambda: {"student_id": 1, "registration_number": "TEST-1"}
    yield
    app.dependency_overrides.pop(get_current_student, None)


@pytest.fixture(autouse=True)
def _reset_state(monkeypatch):
    routes._request_timestamps.clear()
    routes._daily_counter.update({"day": None, "count": 0})
    monkeypatch.delenv("TRUSTED_PROXY_COUNT", raising=False)
    monkeypatch.delenv("DAILY_REQUEST_CAP", raising=False)
    yield
    routes._request_timestamps.clear()


@pytest.fixture
def client(monkeypatch):
    async def fake_reply(user_message, history):
        return "ok reply", ["guide.md"]

    monkeypatch.setattr(routes, "generate_counselling_reply", fake_reply)
    return TestClient(app)


def post(client, message="hello there", history=None, headers=None):
    return client.post(
        "/api/career/chat",
        json={"message": message, "history": history or []},
        headers=headers or {},
    )


# ---------------------------- API behaviour -------------------------------------
def test_chat_ok(client):
    r = post(client)
    assert r.status_code == 200
    body = r.json()
    assert body["reply"] == "ok reply"
    assert body["sources"] == ["guide.md"]
    assert "third-party" in body["privacy_note"]


def test_validation(client):
    assert post(client, message="a").status_code == 422
    assert post(client, message="   ").status_code == 422
    assert post(client, message="x" * 1501).status_code == 422
    assert post(client, history=[{"role": "system", "content": "x"}]).status_code == 422
    assert post(client, history=[{"role": "user", "content": "x"}] * 21).status_code == 422


def test_long_assistant_reply_in_history_is_accepted(client):
    history = [
        {"role": "user", "content": "Plan my career"},
        {"role": "assistant", "content": "A" * 6000},
    ]
    assert post(client, history=history).status_code == 200


def test_rate_limit_blocks_after_20(client):
    codes = [post(client).status_code for _ in range(21)]
    assert codes[:20] == [200] * 20
    assert codes[20] == 429


def test_spoofed_forwarded_for_does_not_bypass_limit(client):
    codes = [
        post(client, headers={"X-Forwarded-For": f"10.0.0.{i}"}).status_code for i in range(25)
    ]
    assert 429 in codes


def test_trusted_proxy_uses_last_hop(client, monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXY_COUNT", "1")
    for i in range(20):
        # Left-most entry is attacker-controlled; the last hop is what the proxy saw.
        r = post(client, headers={"X-Forwarded-For": f"6.6.6.{i}, 1.1.1.1"})
        assert r.status_code == 200
    assert post(client, headers={"X-Forwarded-For": "7.7.7.7, 1.1.1.1"}).status_code == 429
    assert post(client, headers={"X-Forwarded-For": "7.7.7.7, 2.2.2.2"}).status_code == 200


def test_daily_cap(client, monkeypatch):
    monkeypatch.setenv("DAILY_REQUEST_CAP", "2")
    assert post(client).status_code == 200
    assert post(client).status_code == 200
    r = post(client)
    assert r.status_code == 503
    assert "daily capacity" in r.json()["detail"]


def test_missing_api_key_returns_503(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "your_groq_api_key_here")
    c = TestClient(app)
    r = post(c)
    assert r.status_code == 503
    assert "not configured" in r.json()["detail"]


def test_unexpected_error_returns_500(monkeypatch):
    async def boom(user_message, history):
        raise ValueError("secret internal detail")

    monkeypatch.setattr(routes, "generate_counselling_reply", boom)
    r = post(TestClient(app))
    assert r.status_code == 500
    assert "secret" not in r.text


def test_health_and_security_headers(client):
    r = client.get("/api/career/health")
    assert r.status_code == 200
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "no-referrer"
    assert r.headers["strict-transport-security"].startswith("max-age=")


# ---------------------------- keyword extraction --------------------------------
def test_keywords_ignore_everyday_short_words():
    assert career_agent.extract_keywords("give me a roadmap for me") == ["roadmap"]
    assert "it" not in career_agent.extract_keywords("is it good")


def test_keywords_keep_uppercase_abbreviations_and_domain_terms():
    kws = career_agent.extract_keywords("Is IT a good field? Compare AI, ML and BS CS")
    assert {"it", "ai", "ml", "bs", "cs"} <= set(kws)


def test_keywords_are_capped():
    query = " ".join(f"keyword{i}" for i in range(100))
    assert len(career_agent.extract_keywords(query)) == career_agent.MAX_KEYWORDS


# ---------------------------- document retrieval --------------------------------
def test_document_retrieval_and_cache_refresh(tmp_path, monkeypatch):
    monkeypatch.setenv("DOCUMENTS_DIR", str(tmp_path))
    (tmp_path / "README.md").write_text("ignored readme software engineering")
    doc = tmp_path / "guide.md"
    doc.write_text("Software engineering roadmap: learn Python and Git.\n\nUnrelated text.")

    ctx, sources = career_agent.load_verified_documents("software engineering roadmap")
    assert sources == ["guide.md"]
    assert "Python and Git" in ctx
    assert career_agent.list_available_documents() == ["guide.md"]

    doc.write_text("Software engineering roadmap: now learn Rust instead.")
    os.utime(doc, (time.time() + 5, time.time() + 5))
    ctx, _ = career_agent.load_verified_documents("software engineering roadmap")
    assert "Rust" in ctx and "Python" not in ctx


def test_document_retrieval_handles_missing_dir_and_no_match(tmp_path, monkeypatch):
    monkeypatch.setenv("DOCUMENTS_DIR", str(tmp_path / "does-not-exist"))
    assert career_agent.load_verified_documents("software engineering") == ("", [])
    monkeypatch.setenv("DOCUMENTS_DIR", str(tmp_path))
    (tmp_path / "a.txt").write_text("cooking recipes")
    assert career_agent.load_verified_documents("quantum cryptography") == ("", [])


# ---------------------------- LLM call handling ---------------------------------
def make_fake_client(create):
    class FakeClient:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=create))

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

    return FakeClient


def test_generate_reply_success_and_history_trimming(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "real-key")
    captured = {}

    async def create(**kwargs):
        captured.update(kwargs)
        msg = SimpleNamespace(content="  Hello!  ")
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)])

    monkeypatch.setattr(career_agent, "AsyncOpenAI", make_fake_client(create))
    history = [{"role": "user", "content": "q"}, {"role": "assistant", "content": "A" * 9000}]
    reply, _ = asyncio.run(career_agent.generate_counselling_reply("next question", history))
    assert reply == "Hello!"
    assert len(captured["messages"][2]["content"]) == career_agent.MAX_TURN_CONTEXT_CHARS
    assert captured["messages"][-1] == {"role": "user", "content": "next question"}


def test_generate_reply_handles_empty_choices(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "real-key")

    async def create(**kwargs):
        return SimpleNamespace(choices=[])

    monkeypatch.setattr(career_agent, "AsyncOpenAI", make_fake_client(create))
    reply, _ = asyncio.run(career_agent.generate_counselling_reply("hello there", []))
    assert "could not generate" in reply


def test_generate_reply_connection_error_is_public_safe(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "real-key")
    monkeypatch.setenv("LLM_BASE_URL", "http://internal-host:1234/v1")

    async def create(**kwargs):
        raise APIConnectionError(request=httpx.Request("POST", "http://internal-host:1234"))

    monkeypatch.setattr(career_agent, "AsyncOpenAI", make_fake_client(create))
    with pytest.raises(RuntimeError) as exc:
        asyncio.run(career_agent.generate_counselling_reply("hello there", []))
    assert "internal-host" not in str(exc.value)
    assert ".env" not in str(exc.value)
