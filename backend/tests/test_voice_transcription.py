import httpx
import pytest
from fastapi.testclient import TestClient

import voice_routes

AUDIO = b"\x1a\x45\xdf\xa3" + b"0" * 2000  # 2 KB stand-in for a WebM clip


@pytest.fixture(autouse=True)
def clean_env(monkeypatch, tmp_path):
    for name in ("STT_API_KEY", "STT_BASE_URL", "STT_MODEL", "LLM_API_KEY", "LLM_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("STUDENT_DB_PATH", str(tmp_path / "test.sqlite3"))
    monkeypatch.setenv("STUDENT_UPLOAD_DIR", str(tmp_path / "pictures"))
    monkeypatch.setenv("STUDENT_JWT_SECRET", "x" * 48)
    voice_routes._hits.clear()
    roster = tmp_path / "roster.csv"
    roster.write_text("registration_number,full_name\nEXAMPLE-0001,Example Student One\n", encoding="utf-8")
    from import_roster import import_roster
    import_roster(roster)
    yield


@pytest.fixture
def client():
    from main import app
    return TestClient(app)


def login_headers(client):
    reg = client.post("/api/student/register", json={
        "full_name": "Example Student One", "registration_number": "EXAMPLE-0001",
        "password": "GoodPass123", "confirm_password": "GoodPass123"})
    assert reg.status_code == 201
    return {"Authorization": f"Bearer {reg.json()['access_token']}"}


def post_audio(client, headers, content=AUDIO, ctype="audio/webm", language="ur"):
    return client.post(
        "/api/voice/transcribe",
        headers=headers,
        data={"language": language},
        files={"audio": ("clip", content, ctype)},
    )


def use_provider(monkeypatch, handler, seen=None):
    original = httpx.AsyncClient

    class Patched(original):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(voice_routes.httpx, "AsyncClient", Patched)


def test_requires_login(client):
    assert post_audio(client, {}).status_code == 401


def test_not_configured_returns_503(client, monkeypatch):
    headers = login_headers(client)
    assert post_audio(client, headers).status_code == 503


def test_groq_chat_key_is_reused_when_llm_points_at_groq(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
    monkeypatch.setenv("LLM_API_KEY", "gsk_test")
    key, base, model = voice_routes.stt_config()
    assert key == "gsk_test"
    assert base == "https://api.groq.com/openai/v1"
    assert model == "whisper-large-v3-turbo"


def test_non_groq_llm_does_not_enable_transcription(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://localhost:11434/v1")
    monkeypatch.setenv("LLM_API_KEY", "ollama")
    assert voice_routes.stt_config() is None


def test_rejects_unsupported_format(client, monkeypatch):
    monkeypatch.setenv("STT_API_KEY", "k")
    monkeypatch.setenv("STT_BASE_URL", "https://stt.example/v1")
    headers = login_headers(client)
    assert post_audio(client, headers, ctype="application/pdf").status_code == 415


def test_rejects_oversized_recording(client, monkeypatch):
    monkeypatch.setenv("STT_API_KEY", "k")
    monkeypatch.setenv("STT_BASE_URL", "https://stt.example/v1")
    headers = login_headers(client)
    big = b"0" * (voice_routes.MAX_AUDIO_BYTES + 10)
    assert post_audio(client, headers, content=big).status_code == 413


def test_transcribes_and_passes_language_and_auth(client, monkeypatch):
    monkeypatch.setenv("STT_API_KEY", "gsk_secret")
    monkeypatch.setenv("STT_BASE_URL", "https://stt.example/v1")
    seen = {}

    def handler(request: httpx.Request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = request.read()
        return httpx.Response(200, json={"text": "  میں انجینئر بننا چاہتا ہوں  "})

    use_provider(monkeypatch, handler)
    headers = login_headers(client)
    r = post_audio(client, headers, language="ur")
    assert r.status_code == 200
    assert r.json() == {"text": "میں انجینئر بننا چاہتا ہوں"}
    assert seen["url"] == "https://stt.example/v1/audio/transcriptions"
    assert seen["auth"] == "Bearer gsk_secret"
    assert b'name="language"' in seen["body"] and b"ur" in seen["body"]
    assert b"whisper-large-v3-turbo" in seen["body"]


def test_unknown_language_is_not_forwarded(client, monkeypatch):
    monkeypatch.setenv("STT_API_KEY", "k")
    monkeypatch.setenv("STT_BASE_URL", "https://stt.example/v1")
    seen = {}

    def handler(request: httpx.Request):
        seen["body"] = request.read()
        return httpx.Response(200, json={"text": "hello"})

    use_provider(monkeypatch, handler)
    headers = login_headers(client)
    assert post_audio(client, headers, language="xx-evil").status_code == 200
    assert b'name="language"' not in seen["body"]


def test_provider_failure_returns_502_and_no_detail_leak(client, monkeypatch):
    monkeypatch.setenv("STT_API_KEY", "gsk_secret")
    monkeypatch.setenv("STT_BASE_URL", "https://stt.example/v1")
    use_provider(monkeypatch, lambda request: httpx.Response(500, text="gsk_secret leaked"))
    headers = login_headers(client)
    r = post_audio(client, headers)
    assert r.status_code == 502
    assert "gsk_secret" not in r.text


def test_audio_is_not_written_to_disk(client, monkeypatch, tmp_path):
    monkeypatch.setenv("STT_API_KEY", "k")
    monkeypatch.setenv("STT_BASE_URL", "https://stt.example/v1")
    use_provider(monkeypatch, lambda request: httpx.Response(200, json={"text": "hi"}))
    headers = login_headers(client)
    before = {p for p in tmp_path.rglob("*") if p.is_file()}
    assert post_audio(client, headers).status_code == 200
    after = {p for p in tmp_path.rglob("*") if p.is_file()}
    new_files = after - before
    assert not any(p.suffix in {".webm", ".m4a", ".ogg", ".wav", ".mp3"} for p in new_files)


def test_rate_limit(client, monkeypatch):
    monkeypatch.setenv("STT_API_KEY", "k")
    monkeypatch.setenv("STT_BASE_URL", "https://stt.example/v1")
    use_provider(monkeypatch, lambda request: httpx.Response(200, json={"text": "hi"}))
    headers = login_headers(client)
    codes = [post_audio(client, headers).status_code for _ in range(voice_routes.RATE_LIMIT_MAX + 1)]
    assert codes[-1] == 429
