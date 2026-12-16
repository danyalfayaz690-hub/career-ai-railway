"""Open registration switch: roster-only by default, open for everyone only when enabled."""
import pytest
from fastapi.testclient import TestClient

from student_auth import open_registration_enabled


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch, tmp_path):
    monkeypatch.delenv("OPEN_REGISTRATION", raising=False)
    monkeypatch.setenv("STUDENT_DB_PATH", str(tmp_path / "test.sqlite3"))
    monkeypatch.setenv("STUDENT_UPLOAD_DIR", str(tmp_path / "pictures"))
    monkeypatch.setenv("STUDENT_JWT_SECRET", "x" * 48)
    roster = tmp_path / "roster.csv"
    roster.write_text("registration_number,full_name\nNSR/23/IT/06,Known Student\n", encoding="utf-8")
    from import_roster import import_roster
    import_roster(roster)
    yield


@pytest.fixture
def client():
    from main import app
    return TestClient(app)


def _register(client, reg, name="New Student"):
    return client.post("/api/student/register", json={
        "full_name": name, "registration_number": reg,
        "password": "GoodPass123", "confirm_password": "GoodPass123"})


def test_switch_is_off_by_default():
    assert open_registration_enabled() is False


@pytest.mark.parametrize("value", ["1", "true", "YES", "on"])
def test_switch_accepts_truthy_values(monkeypatch, value):
    monkeypatch.setenv("OPEN_REGISTRATION", value)
    assert open_registration_enabled() is True


def test_roster_only_when_switch_is_off(client):
    assert _register(client, "NSR/99/XX/01").status_code == 403
    assert _register(client, "NSR/23/IT/06", "Known Student").status_code == 201


def test_anyone_can_register_when_switch_is_on(client, monkeypatch):
    monkeypatch.setenv("OPEN_REGISTRATION", "true")
    response = _register(client, "NSR/99/XX/01")
    assert response.status_code == 201
    assert response.json()["student"]["registration_number"] == "NSR/99/XX/01"


def test_open_registration_account_is_stored_and_can_sign_in(client, monkeypatch):
    monkeypatch.setenv("OPEN_REGISTRATION", "true")
    assert _register(client, "NSR/99/XX/02").status_code == 201
    login = client.post("/api/student/login", json={
        "registration_number": "NSR/99/XX/02", "password": "GoodPass123"})
    assert login.status_code == 200
    assert login.json()["access_token"]


def test_duplicate_registration_is_rejected_when_open(client, monkeypatch):
    monkeypatch.setenv("OPEN_REGISTRATION", "true")
    assert _register(client, "NSR/99/XX/03").status_code == 201
    assert _register(client, "NSR/99/XX/03").status_code == 409


def _register_minimal(client, reg, password="GoodPass123"):
    return client.post("/api/student/register", json={
        "registration_number": reg, "password": password, "confirm_password": password})


def test_roster_student_signs_up_with_only_registration_number_and_password(client):
    response = _register_minimal(client, "NSR/23/IT/06")
    assert response.status_code == 201
    assert response.json()["student"]["full_name"] == "Known Student"


def test_roster_name_wins_over_a_typed_name(client):
    response = client.post("/api/student/register", json={
        "full_name": "Someone Else", "registration_number": "NSR/23/IT/06",
        "password": "GoodPass123", "confirm_password": "GoodPass123"})
    assert response.status_code == 201
    assert response.json()["student"]["full_name"] == "Known Student"


def test_roster_student_can_sign_in_with_registration_number_and_password_only(client):
    assert _register_minimal(client, "NSR/23/IT/06").status_code == 201
    login = client.post("/api/student/login", json={
        "registration_number": "NSR/23/IT/06", "password": "GoodPass123"})
    assert login.status_code == 200
    assert login.json()["student"]["full_name"] == "Known Student"


def test_open_registration_requires_full_name_for_students_not_on_roster(client, monkeypatch):
    monkeypatch.setenv("OPEN_REGISTRATION", "true")
    response = _register_minimal(client, "NSR/99/XX/07")
    assert response.status_code == 422
    assert "full name" in response.json()["detail"].lower()


def test_open_registration_with_name_keeps_the_typed_name(client, monkeypatch):
    monkeypatch.setenv("OPEN_REGISTRATION", "true")
    response = client.post("/api/student/register", json={
        "full_name": "Ayesha Khan", "registration_number": "NSR/99/XX/08",
        "password": "GoodPass123", "confirm_password": "GoodPass123"})
    assert response.status_code == 201
    assert response.json()["student"]["full_name"] == "Ayesha Khan"
