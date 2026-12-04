from fastapi.testclient import TestClient

from coach.db import get_db
from coach.main import create_app
from tests.conftest import auth_headers, make_settings


def test_dev_login_creates_user_and_token(client):
    r = client.post("/dev/login")
    assert r.status_code == 200
    token = r.json()["token"]
    assert token
    me = client.get("/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["recording_consent_at"] is None


def test_me_requires_token(client):
    assert client.get("/me").status_code == 401


def test_me_rejects_garbage_token(client):
    r = client.get("/me", headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401


def test_dev_login_absent_when_disabled(db):
    app = create_app(make_settings(dev_auth=False))
    app.dependency_overrides[get_db] = lambda: db
    assert TestClient(app).post("/dev/login").status_code == 404


def test_consent_recorded(client, db):
    token = client.post("/dev/login").json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.post("/me/consent", headers=headers).status_code == 200
    assert client.get("/me", headers=headers).json()["recording_consent_at"] is not None


def test_user_fixture_has_consent(client, user):
    me = client.get("/me", headers=auth_headers(user)).json()
    assert me["recording_consent_at"] is not None
