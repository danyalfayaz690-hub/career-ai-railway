import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import student_auth
from import_roster import import_roster
from main import app
from pathlib import Path
from student_db import get_db

ROSTER = Path(__file__).resolve().parents[2] / "database" / "roster_example.csv"
PASSWORD = "GoodPass123"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDENT_DB_PATH", str(tmp_path / "test.sqlite3"))
    monkeypatch.setenv("STUDENT_UPLOAD_DIR", str(tmp_path / "pictures"))
    monkeypatch.setenv("STUDENT_JWT_SECRET", "x" * 48)
    monkeypatch.setenv("STUDENT_TOKEN_HOURS", "8")
    student_auth._login_failures.clear()
    # Build a self-contained roster so the tests do not depend on the sample CSV contents.
    roster = tmp_path / "roster.csv"
    roster.write_text(
        "registration_number,full_name,department\n"
        "EXAMPLE-0001,Example Student One,Computer Science\n"
        "EXAMPLE-0002,Example Student Two,Computer Science\n",
        encoding="utf-8",
    )
    import_roster(roster)
    yield


@pytest.fixture
def client():
    return TestClient(app)


def register(client, reg="EXAMPLE-0001", name="Example Student One", password=PASSWORD, **extra):
    body = {"full_name": name, "registration_number": reg, "password": password,
            "confirm_password": password, **extra}
    return client.post("/api/student/register", json=body)


def login(client, reg="EXAMPLE-0001", password=PASSWORD):
    return client.post("/api/student/login", json={"registration_number": reg, "password": password})


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def make_png(mode="RGB", size=(64, 64), color=(0, 120, 60)):
    buf = io.BytesIO()
    Image.new(mode, size, color).save(buf, "PNG")
    return buf.getvalue()


# ---------- registration ----------

def test_registration_creates_account_and_hides_password(client):
    r = register(client, email="Student@Example.com", department="Computer Science")
    assert r.status_code == 201
    body = r.json()
    assert body["access_token"]
    assert body["student"]["registration_number"] == "EXAMPLE-0001"
    assert body["student"]["email"] == "student@example.com"
    assert "password" not in str(body).lower()
    assert "password_hash" not in body["student"]


def test_password_is_stored_as_argon2id_hash(client):
    register(client)
    with get_db() as conn:
        stored = conn.execute("SELECT password_hash FROM students").fetchone()["password_hash"]
    assert stored.startswith("$argon2id$")
    assert PASSWORD not in stored


def test_duplicate_registration_number_rejected(client):
    assert register(client).status_code == 201
    r = register(client)
    assert r.status_code == 409


def test_registration_number_not_on_roster_rejected(client):
    r = register(client, reg="NOT-ON-LIST-99")
    assert r.status_code == 403


def test_registration_number_is_normalised(client):
    r = register(client, reg="  example-0001 ")
    assert r.status_code == 201
    assert r.json()["student"]["registration_number"] == "EXAMPLE-0001"


def test_passwords_must_match(client):
    r = client.post("/api/student/register", json={
        "full_name": "Example Student One", "registration_number": "EXAMPLE-0001",
        "password": PASSWORD, "confirm_password": "Different123"})
    assert r.status_code == 422
    assert "do not match" in r.text


@pytest.mark.parametrize("weak", ["short1", "abcdefghijk", "1234567890"])
def test_weak_passwords_rejected(client, weak):
    assert register(client, password=weak).status_code == 422


def test_duplicate_email_rejected(client):
    register(client, email="same@example.com")
    r = register(client, reg="EXAMPLE-0002", name="Example Student Two", email="same@example.com")
    assert r.status_code == 409


def test_unknown_fields_rejected(client):
    r = client.post("/api/student/register", json={
        "full_name": "Example Student One", "registration_number": "EXAMPLE-0001",
        "password": PASSWORD, "confirm_password": PASSWORD, "is_admin": True})
    assert r.status_code == 422


# ---------- login ----------

def test_correct_credentials_log_in(client):
    register(client)
    r = login(client)
    assert r.status_code == 200
    assert r.json()["access_token"]


def test_wrong_password_rejected_with_generic_message(client):
    register(client)
    r = login(client, password="WrongPass999")
    assert r.status_code == 401
    assert r.json()["detail"] == "Invalid registration number or password."


def test_unknown_registration_number_gets_same_message(client):
    r = login(client, reg="NOBODY-1")
    assert r.status_code == 401
    assert r.json()["detail"] == "Invalid registration number or password."


def test_repeated_failures_are_throttled(client):
    register(client)
    for _ in range(5):
        assert login(client, password="WrongPass999").status_code == 401
    assert login(client).status_code == 429


def test_disabled_account_cannot_log_in(client):
    register(client)
    with get_db() as conn:
        conn.execute("UPDATE students SET account_status = 'disabled'")
    assert login(client).status_code == 403


# ---------- session and protected endpoints ----------

def test_protected_endpoints_require_a_token(client):
    assert client.get("/api/student/me").status_code == 401
    assert client.get("/api/student/profile").status_code == 401
    assert client.put("/api/student/profile", json={"city": "X"}).status_code == 401
    assert client.get("/api/student/profile/picture").status_code == 401


def test_invalid_token_rejected(client):
    assert client.get("/api/student/me", headers=auth("not.a.token")).status_code == 401


def test_token_signed_with_another_secret_rejected(client, monkeypatch):
    token = register(client).json()["access_token"]
    monkeypatch.setenv("STUDENT_JWT_SECRET", "y" * 48)
    assert client.get("/api/student/me", headers=auth(token)).status_code == 401


def test_logout_revokes_the_token(client):
    token = register(client).json()["access_token"]
    assert client.post("/api/student/logout", headers=auth(token)).status_code == 200
    assert client.get("/api/student/me", headers=auth(token)).status_code == 401


def test_me_returns_the_signed_in_student(client):
    token = register(client).json()["access_token"]
    r = client.get("/api/student/me", headers=auth(token))
    assert r.status_code == 200
    assert r.json()["student"]["full_name"] == "Example Student One"
    assert "password_hash" not in r.text


# ---------- profile ----------

def test_profile_edits_persist_across_log_in(client):
    register(client)
    token = login(client).json()["access_token"]
    r = client.put("/api/student/profile", headers=auth(token), json={
        "city": "Nowshera", "country": "Pakistan", "current_semester": 5,
        "bio": "Interested in data.", "github_url": "https://github.com/example",
        "full_name": "Example S. One"})
    assert r.status_code == 200
    assert r.json()["city"] == "Nowshera"

    token2 = login(client).json()["access_token"]
    profile = client.get("/api/student/profile", headers=auth(token2)).json()
    assert profile["city"] == "Nowshera"
    assert profile["current_semester"] == 5
    assert profile["full_name"] == "Example S. One"
    assert profile["github_url"] == "https://github.com/example"


def test_partial_update_keeps_other_fields(client):
    token = register(client, department="Computer Science").json()["access_token"]
    client.put("/api/student/profile", headers=auth(token), json={"city": "Peshawar"})
    profile = client.get("/api/student/profile", headers=auth(token)).json()
    assert profile["department"] == "Computer Science"
    assert profile["city"] == "Peshawar"


@pytest.mark.parametrize("payload", [
    {"linkedin_url": "http://linkedin.com/in/x"},          # not https
    {"github_url": "https://evil.example.com/user"},       # wrong host
    {"github_url": "https://user:pass@github.com/x"},      # credentials in URL
    {"phone": "abc"},
    {"current_semester": 40},
    {"full_name": None},
    {"date_of_birth": "2030-01-01"},
    {"admission_year": 1500},
])
def test_profile_validation_rejects_bad_input(client, payload):
    token = register(client).json()["access_token"]
    assert client.put("/api/student/profile", headers=auth(token), json=payload).status_code == 422


# ---------- isolation between students ----------

def test_student_b_cannot_see_or_change_student_a(client):
    token_a = register(client, reg="EXAMPLE-0001", name="Example Student One",
                       email="a@example.com").json()["access_token"]
    token_b = register(client, reg="EXAMPLE-0002", name="Example Student Two",
                       email="b@example.com").json()["access_token"]

    client.put("/api/student/profile", headers=auth(token_a), json={"city": "AAA-CITY"})

    b_profile = client.get("/api/student/profile", headers=auth(token_b)).json()
    assert b_profile["registration_number"] == "EXAMPLE-0002"
    assert b_profile["city"] is None
    assert "AAA-CITY" not in client.get("/api/student/profile", headers=auth(token_b)).text

    # There is no id parameter, so B cannot address A's record at all.
    assert client.get("/api/student/profile?student_id=1", headers=auth(token_b)).json()["student_id"] == 2


def test_student_b_cannot_read_a_profile_picture(client):
    token_a = register(client, reg="EXAMPLE-0001", email="a@example.com").json()["access_token"]
    token_b = register(client, reg="EXAMPLE-0002", name="Example Student Two",
                       email="b@example.com").json()["access_token"]
    client.post("/api/student/profile/picture", headers=auth(token_a),
                files={"file": ("me.png", make_png(), "image/png")})
    assert client.get("/api/student/profile/picture", headers=auth(token_a)).status_code == 200
    assert client.get("/api/student/profile/picture", headers=auth(token_b)).status_code == 404


# ---------- password management ----------

def test_password_change_works_and_revokes_old_sessions(client):
    old_token = register(client).json()["access_token"]
    r = client.post("/api/student/password/change", headers=auth(old_token), json={
        "current_password": PASSWORD, "new_password": "NewPass4567", "confirm_password": "NewPass4567"})
    assert r.status_code == 200
    new_token = r.json()["access_token"]

    assert client.get("/api/student/me", headers=auth(old_token)).status_code == 401
    assert client.get("/api/student/me", headers=auth(new_token)).status_code == 200
    assert login(client).status_code == 401
    assert login(client, password="NewPass4567").status_code == 200


def test_password_change_requires_correct_current_password(client):
    token = register(client).json()["access_token"]
    r = client.post("/api/student/password/change", headers=auth(token), json={
        "current_password": "WrongPass999", "new_password": "NewPass4567", "confirm_password": "NewPass4567"})
    assert r.status_code == 400


def test_password_change_rejects_same_or_weak_password(client):
    token = register(client).json()["access_token"]
    same = client.post("/api/student/password/change", headers=auth(token), json={
        "current_password": PASSWORD, "new_password": PASSWORD, "confirm_password": PASSWORD})
    weak = client.post("/api/student/password/change", headers=auth(token), json={
        "current_password": PASSWORD, "new_password": "short", "confirm_password": "short"})
    assert same.status_code == 422 and weak.status_code == 422


# ---------- profile picture ----------

def test_valid_png_is_saved_as_safe_jpeg(client, tmp_path):
    token = register(client).json()["access_token"]
    r = client.post("/api/student/profile/picture", headers=auth(token),
                    files={"file": ("../../evil name.png", make_png(), "image/png")})
    assert r.status_code == 200
    stored = list((tmp_path / "pictures").iterdir())
    assert len(stored) == 1
    assert stored[0].name.startswith("1_") and stored[0].suffix == ".jpg"
    assert stored[0].read_bytes()[:2] == b"\xff\xd8"  # real JPEG, re-encoded
    got = client.get("/api/student/profile/picture", headers=auth(token))
    assert got.status_code == 200 and got.headers["content-type"] == "image/jpeg"


def test_transparent_png_is_flattened_to_jpeg(client):
    token = register(client).json()["access_token"]
    buf = io.BytesIO()
    Image.new("RGBA", (32, 32), (0, 0, 0, 0)).save(buf, "PNG")
    assert client.post("/api/student/profile/picture", headers=auth(token),
                       files={"file": ("t.png", buf.getvalue(), "image/png")}).status_code == 200


def test_replacing_picture_removes_old_file(client, tmp_path):
    token = register(client).json()["access_token"]
    client.post("/api/student/profile/picture", headers=auth(token),
                files={"file": ("a.png", make_png(), "image/png")})
    client.post("/api/student/profile/picture", headers=auth(token),
                files={"file": ("b.png", make_png(color=(200, 0, 0)), "image/png")})
    assert len(list((tmp_path / "pictures").iterdir())) == 1


def test_delete_picture_clears_it(client, tmp_path):
    token = register(client).json()["access_token"]
    client.post("/api/student/profile/picture", headers=auth(token),
                files={"file": ("a.png", make_png(), "image/png")})
    assert client.delete("/api/student/profile/picture", headers=auth(token)).status_code == 200
    assert client.get("/api/student/profile/picture", headers=auth(token)).status_code == 404
    assert list((tmp_path / "pictures").iterdir()) == []


@pytest.mark.parametrize("name,content,ctype,expected", [
    ("notes.png", b"this is plain text, not an image", "image/png", 400),
    ("fake.png", b"<html><script>alert(1)</script></html>", "image/png", 400),
    ("doc.pdf", b"%PDF-1.4 minimal", "application/pdf", 400),
    ("empty.png", b"", "image/png", 400),
    ("big.jpg", b"\xff\xd8" + b"0" * (2 * 1024 * 1024 + 10), "image/jpeg", 413),
])
def test_invalid_uploads_are_rejected(client, name, content, ctype, expected):
    token = register(client).json()["access_token"]
    r = client.post("/api/student/profile/picture", headers=auth(token),
                    files={"file": (name, content, ctype)})
    assert r.status_code == expected


def test_gif_is_rejected_even_when_valid(client):
    token = register(client).json()["access_token"]
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), (1, 2, 3)).save(buf, "GIF")
    r = client.post("/api/student/profile/picture", headers=auth(token),
                    files={"file": ("x.jpg", buf.getvalue(), "image/jpeg")})
    assert r.status_code == 415


# ---------- public access is unchanged ----------

def test_public_career_endpoints_need_no_login(client):
    assert client.get("/api/career/health").status_code == 200
    assert client.get("/api/career/privacy").status_code == 200
    assert client.get("/health").status_code == 200


# ---------- AI chat: login required, private conversations ----------

from issue_reset_token import issue as issue_reset_code  # noqa: E402
import student_routes  # noqa: E402


@pytest.fixture
def fake_ai(monkeypatch):
    calls = []

    async def fake_reply(user_message, history):
        calls.append({"message": user_message, "history": list(history)})
        return f"reply to: {user_message}", ["guide.md"]

    monkeypatch.setattr(student_routes, "generate_counselling_reply", fake_reply)
    return calls


def chat(client, token, message="Which degree suits data science?", conversation_id=None):
    body = {"message": message}
    if conversation_id is not None:
        body["conversation_id"] = conversation_id
    return client.post("/api/student/chat", headers=auth(token), json=body)


def test_public_ai_endpoints_now_require_login(client):
    assert client.post("/api/career/chat", json={"message": "hello there"}).status_code == 401
    assert client.post("/api/career/review-resume", files={"file": ("a.pdf", b"x", "application/pdf")}).status_code == 401
    assert client.get("/api/career/health").status_code == 200  # setup status stays public


def test_chat_requires_login(client, fake_ai):
    r = client.post("/api/student/chat", json={"message": "hello there"})
    assert r.status_code == 401
    assert fake_ai == []


def test_first_message_creates_conversation_and_stores_both_turns(client, fake_ai):
    token = register(client).json()["access_token"]
    r = chat(client, token)
    assert r.status_code == 200
    body = r.json()
    assert body["reply"].startswith("reply to:")
    assert body["sources"] == ["guide.md"]

    detail = client.get(f"/api/student/conversations/{body['conversation_id']}", headers=auth(token)).json()
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant"]
    assert detail["messages"][1]["sources"] == ["guide.md"]
    assert detail["title"].startswith("Which degree")


def test_follow_up_sends_stored_history_not_client_history(client, fake_ai):
    token = register(client).json()["access_token"]
    first = chat(client, token, message="First question here").json()
    chat(client, token, message="Follow-up question", conversation_id=first["conversation_id"])
    history = fake_ai[-1]["history"]
    assert history == [
        {"role": "user", "content": "First question here"},
        {"role": "assistant", "content": "reply to: First question here"},
    ]


def test_conversations_list_only_shows_own_conversations(client, fake_ai):
    token_a = register(client, reg="EXAMPLE-0001", email="a@example.com").json()["access_token"]
    token_b = register(client, reg="EXAMPLE-0002", name="Example Student Two",
                       email="b@example.com").json()["access_token"]
    chat(client, token_a, message="A private question")
    chat(client, token_b, message="B question")
    listed = client.get("/api/student/conversations", headers=auth(token_a)).json()["conversations"]
    assert [c["title"] for c in listed] == ["A private question"]


def test_student_b_cannot_read_or_delete_student_a_conversation(client, fake_ai):
    token_a = register(client, reg="EXAMPLE-0001", email="a@example.com").json()["access_token"]
    token_b = register(client, reg="EXAMPLE-0002", name="Example Student Two",
                       email="b@example.com").json()["access_token"]
    convo_id = chat(client, token_a, message="Private to A").json()["conversation_id"]

    assert client.get(f"/api/student/conversations/{convo_id}", headers=auth(token_b)).status_code == 404
    assert client.delete(f"/api/student/conversations/{convo_id}", headers=auth(token_b)).status_code == 404
    # Student B cannot add a message into A's conversation either.
    assert chat(client, token_b, message="Sneaky", conversation_id=convo_id).status_code == 404
    # A's conversation is untouched.
    assert client.get(f"/api/student/conversations/{convo_id}", headers=auth(token_a)).json()["messages"][0]["content"] == "Private to A"


def test_delete_own_conversation(client, fake_ai):
    token = register(client).json()["access_token"]
    convo_id = chat(client, token).json()["conversation_id"]
    assert client.delete(f"/api/student/conversations/{convo_id}", headers=auth(token)).status_code == 200
    assert client.get(f"/api/student/conversations/{convo_id}", headers=auth(token)).status_code == 404


def test_failed_ai_call_saves_nothing(client, monkeypatch):
    async def broken(user_message, history):
        raise RuntimeError("AI key missing")

    monkeypatch.setattr(student_routes, "generate_counselling_reply", broken)
    token = register(client).json()["access_token"]
    r = chat(client, token)
    assert r.status_code == 503
    assert client.get("/api/student/conversations", headers=auth(token)).json()["conversations"] == []


# ---------- verification ----------

def test_unverified_student_cannot_log_in_or_use_existing_token(client):
    token = register(client).json()["access_token"]
    with get_db() as conn:
        conn.execute("UPDATE students SET verification_status = 'pending'")
    assert login(client).status_code == 403
    assert client.get("/api/student/me", headers=auth(token)).status_code == 401


# ---------- password reset with administrator-issued codes ----------

def test_full_reset_flow_and_code_is_single_use(client):
    register(client)
    code = issue_reset_code("EXAMPLE-0001")
    r = client.post("/api/student/password/reset", json={
        "registration_number": "EXAMPLE-0001", "reset_code": code,
        "new_password": "ResetPass789", "confirm_password": "ResetPass789"})
    assert r.status_code == 200
    assert login(client, password=PASSWORD).status_code == 401
    assert login(client, password="ResetPass789").status_code == 200

    again = client.post("/api/student/password/reset", json={
        "registration_number": "EXAMPLE-0001", "reset_code": code,
        "new_password": "AnotherPass111", "confirm_password": "AnotherPass111"})
    assert again.status_code == 400


def test_reset_revokes_existing_sessions(client):
    old_token = register(client).json()["access_token"]
    code = issue_reset_code("EXAMPLE-0001")
    client.post("/api/student/password/reset", json={
        "registration_number": "EXAMPLE-0001", "reset_code": code,
        "new_password": "ResetPass789", "confirm_password": "ResetPass789"})
    assert client.get("/api/student/me", headers=auth(old_token)).status_code == 401


def test_wrong_or_expired_reset_code_rejected(client):
    register(client)
    wrong = client.post("/api/student/password/reset", json={
        "registration_number": "EXAMPLE-0001", "reset_code": "not-the-right-code-123",
        "new_password": "ResetPass789", "confirm_password": "ResetPass789"})
    assert wrong.status_code == 400

    code = issue_reset_code("EXAMPLE-0001")
    with get_db() as conn:
        conn.execute("UPDATE password_reset_tokens SET expires_at = '2000-01-01T00:00:00+00:00'")
    expired = client.post("/api/student/password/reset", json={
        "registration_number": "EXAMPLE-0001", "reset_code": code,
        "new_password": "ResetPass789", "confirm_password": "ResetPass789"})
    assert expired.status_code == 400


def test_new_reset_code_invalidates_older_one(client):
    register(client)
    first = issue_reset_code("EXAMPLE-0001")
    second = issue_reset_code("EXAMPLE-0001")
    old = client.post("/api/student/password/reset", json={
        "registration_number": "EXAMPLE-0001", "reset_code": first,
        "new_password": "ResetPass789", "confirm_password": "ResetPass789"})
    assert old.status_code == 400
    new = client.post("/api/student/password/reset", json={
        "registration_number": "EXAMPLE-0001", "reset_code": second,
        "new_password": "ResetPass789", "confirm_password": "ResetPass789"})
    assert new.status_code == 200


def test_reset_codes_are_stored_hashed(client):
    register(client)
    code = issue_reset_code("EXAMPLE-0001")
    with get_db() as conn:
        stored = conn.execute("SELECT token_hash FROM password_reset_tokens").fetchone()["token_hash"]
    assert stored != code and len(stored) == 64


def test_regenerate_replaces_last_reply_without_duplicating(client, fake_ai):
    token = register(client).json()["access_token"]
    convo_id = chat(client, token, message="Explain BS programmes").json()["conversation_id"]
    r = client.post("/api/student/chat", headers=auth(token),
                    json={"message": "ignored", "conversation_id": convo_id, "regenerate": True})
    assert r.status_code == 200
    assert fake_ai[-1]["message"] == "Explain BS programmes"
    assert fake_ai[-1]["history"] == []  # history excludes the pair being replaced
    msgs = client.get(f"/api/student/conversations/{convo_id}", headers=auth(token)).json()["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant"]


def test_regenerate_without_reply_is_rejected(client, fake_ai):
    token = register(client).json()["access_token"]
    r = client.post("/api/student/chat", headers=auth(token),
                    json={"message": "hello there", "regenerate": True})
    assert r.status_code == 409


def test_missing_jwt_secret_rejects_signup_before_writing_an_account(client, monkeypatch):
    monkeypatch.setenv("STUDENT_JWT_SECRET", "short")
    r = register(client)
    assert r.status_code == 503
    with get_db() as conn:
        assert conn.execute("SELECT COUNT(*) FROM students").fetchone()[0] == 0


def test_template_placeholder_secret_is_rejected(client, monkeypatch):
    monkeypatch.setenv("STUDENT_JWT_SECRET", "replace_with_a_long_random_secret")
    assert register(client).status_code == 503
    with get_db() as conn:
        assert conn.execute("SELECT COUNT(*) FROM students").fetchone()[0] == 0


# ---------- last login tracking ----------
def test_registration_and_login_record_last_login(client):
    register(client)
    with get_db() as conn:
        after_register = conn.execute(
            "SELECT last_login FROM students"
        ).fetchone()["last_login"]
    assert after_register is not None  # registering signs the student in

    assert login(client).status_code == 200
    with get_db() as conn:
        after_login = conn.execute(
            "SELECT last_login FROM students"
        ).fetchone()["last_login"]
    assert after_login is not None
    assert after_login >= after_register


def test_last_login_is_not_exposed_to_the_student(client):
    register(client)
    body = login(client).json()
    assert "last_login" not in body["student"]
    me = client.get("/api/student/me", headers=auth(body["access_token"]))
    assert me.status_code == 200
    assert "last_login" not in me.json()


# ---------- admin stats endpoint ----------
ADMIN = "test-admin-token-0123456789"


def test_admin_stats_reports_missing_configuration(client, monkeypatch):
    monkeypatch.delenv("ADMIN_TOKEN", raising=False)
    assert client.get("/api/admin/stats").status_code == 503


def test_admin_stats_rejects_missing_or_wrong_token(client, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", ADMIN)
    assert client.get("/api/admin/stats").status_code == 401
    r = client.get("/api/admin/stats", headers={"X-Admin-Token": "wrong-token"})
    assert r.status_code == 401


def test_admin_stats_never_opens_with_an_empty_token(client, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "")
    r = client.get("/api/admin/stats", headers={"X-Admin-Token": ""})
    assert r.status_code == 503


def test_admin_stats_returns_real_counts(client, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", ADMIN)
    register(client)
    register(client, reg="EXAMPLE-0002", name="Example Student Two")
    assert login(client).status_code == 200

    r = client.get("/api/admin/stats", headers={"X-Admin-Token": ADMIN})
    assert r.status_code == 200
    body = r.json()
    assert body["total_students"] == 2
    assert body["registered_today"] == 2
    assert body["registered_last_7d"] == 2
    # Both accounts have last_login: registering signs the student in immediately.
    assert body["students_ever_logged_in"] == 2
    assert body["logins_last_24h"] == 2
    assert body["total_conversations"] >= 0
    assert body["total_messages"] >= 0
    assert body["daily_registrations"][0]["count"] == 2
    recent_regs = {s["registration_number"] for s in body["recent_logins"]}
    assert recent_regs == {"EXAMPLE-0001", "EXAMPLE-0002"}
    assert ADMIN not in str(body)


def admin_get(client, path, token=ADMIN):
    return client.get(path, headers={"X-Admin-Token": token})


def test_admin_students_requires_the_token(client, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", ADMIN)
    assert client.get("/api/admin/students").status_code == 401
    assert admin_get(client, "/api/admin/students", token="nope").status_code == 401


def test_admin_students_shows_form_data_but_never_secrets(client, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", ADMIN)
    register(client, department="Computer Science", email="s1@example.com")
    r = admin_get(client, "/api/admin/students")
    assert r.status_code == 200
    body = r.json()
    assert len(body["students"]) == 1
    s = body["students"][0]
    assert s["registration_number"] == "EXAMPLE-0001"
    assert s["email"] == "s1@example.com"
    assert s["profile"]["department"] == "Computer Science"  # from the registration form
    assert s["profile"]["city"] is None  # untouched profile fields stay null
    assert s["last_login"] is not None
    assert s["conversation_count"] == 0
    assert "password" not in str(body).lower()
    assert "argon2" not in str(body).lower()


def _seed_history(student_id=1):
    """Write one conversation with a user question and an AI answer directly."""
    from student_db import utc_now

    now = utc_now()
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO student_conversations (student_id, title, created_at, updated_at) "
            "VALUES (?, 'Which major should I pick?', ?, ?)",
            (student_id, now, now),
        )
        cid = cur.lastrowid
        conn.execute(
            "INSERT INTO student_messages (conversation_id, role, content, sources, created_at) "
            "VALUES (?, 'user', 'Which major should I pick?', '[]', ?)",
            (cid, now),
        )
        conn.execute(
            "INSERT INTO student_messages (conversation_id, role, content, sources, created_at) "
            "VALUES (?, 'assistant', 'Consider CS based on your interests.', '[\"guide.md\"]', ?)",
            (cid, now),
        )
        return cid


def test_admin_student_messages_returns_full_history(client, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", ADMIN)
    register(client)
    _seed_history()
    r = admin_get(client, "/api/admin/students/1/messages")
    assert r.status_code == 200
    body = r.json()
    assert body["student"]["registration_number"] == "EXAMPLE-0001"
    assert body["total_conversations"] == 1
    conv = body["conversations"][0]
    assert conv["title"] == "Which major should I pick?"
    roles = [m["role"] for m in conv["messages"]]
    assert roles == ["user", "assistant"]
    assert conv["messages"][1]["content"].startswith("Consider CS")
    assert "password" not in str(body).lower()


def test_admin_student_messages_paginates_conversations(client, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", ADMIN)
    register(client)
    from student_db import utc_now

    now = utc_now()
    with get_db() as conn:
        for i in range(3):
            conn.execute(
                "INSERT INTO student_conversations (student_id, title, created_at, updated_at) "
                "VALUES (?, ?, ?, ?)",
                (1, f"Topic {i}", now, now),
            )
    r = admin_get(client, "/api/admin/students/1/messages?limit=2")
    body = r.json()
    assert body["total_conversations"] == 3
    assert len(body["conversations"]) == 2


def test_admin_student_messages_unknown_student_404(client, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", ADMIN)
    assert admin_get(client, "/api/admin/students/9999/messages").status_code == 404


def admin_patch(client, path, payload, token=ADMIN):
    return client.patch(path, json=payload, headers={"X-Admin-Token": token})


def admin_delete(client, path, token=ADMIN):
    return client.delete(path, headers={"X-Admin-Token": token})


def test_admin_block_and_unblock_are_enforced_at_login(client, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", ADMIN)
    register(client)
    r = admin_patch(client, "/api/admin/students/1", {"account_status": "disabled"})
    assert r.status_code == 200
    assert r.json()["account_status"] == "disabled"
    assert login(client).status_code == 403  # blocked students cannot sign in

    r = admin_patch(client, "/api/admin/students/1", {"account_status": "active"})
    assert r.json()["account_status"] == "active"
    assert login(client).status_code == 200


def test_admin_reject_and_verify_are_enforced_at_login(client, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", ADMIN)
    register(client)
    r = admin_patch(client, "/api/admin/students/1", {"verification_status": "rejected"})
    assert r.status_code == 200
    assert r.json()["verification_status"] == "rejected"
    assert login(client).status_code == 403

    r = admin_patch(client, "/api/admin/students/1", {"verification_status": "verified"})
    assert r.json()["verification_status"] == "verified"
    assert login(client).status_code == 200


def test_admin_update_validates_input(client, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", ADMIN)
    register(client)
    assert admin_patch(client, "/api/admin/students/1", {}).status_code == 422
    r = admin_patch(client, "/api/admin/students/1", {"account_status": "banned"})
    assert r.status_code == 422
    r = admin_patch(client, "/api/admin/students/1", {"verification_status": "maybe"})
    assert r.status_code == 422
    assert admin_patch(client, "/api/admin/students/9999", {"account_status": "disabled"}).status_code == 404


def test_admin_mutations_require_the_token(client, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", ADMIN)
    register(client)
    assert client.patch("/api/admin/students/1", json={"account_status": "disabled"}).status_code == 401
    assert client.delete("/api/admin/students/1").status_code == 401
    assert admin_patch(client, "/api/admin/students/1", {"account_status": "disabled"}, token="x").status_code == 401
    assert admin_delete(client, "/api/admin/students/1", token="x").status_code == 401


def test_admin_delete_removes_the_account_and_its_history(client, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", ADMIN)
    register(client)
    _seed_history()
    with get_db() as conn:
        assert conn.execute(
            "SELECT count(*) FROM student_conversations"
        ).fetchone()[0] == 1

    r = admin_delete(client, "/api/admin/students/1")
    assert r.status_code == 200
    assert r.json() == {"deleted": 1}

    # account gone from the admin list and cannot log in any more
    assert admin_get(client, "/api/admin/students").json()["students"] == []
    assert login(client).status_code == 401

    # cascade removed conversations + messages; roster entry survives (re-registration stays possible)
    with get_db() as conn:
        assert conn.execute("SELECT count(*) FROM student_conversations").fetchone()[0] == 0
        assert conn.execute("SELECT count(*) FROM student_messages").fetchone()[0] == 0
        assert conn.execute("SELECT count(*) FROM students").fetchone()[0] == 0
        assert conn.execute("SELECT count(*) FROM student_roster").fetchone()[0] == 2

    assert admin_delete(client, "/api/admin/students/1").status_code == 404
