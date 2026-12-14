import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.authentication import session_store

User = get_user_model()

LOGIN_URL = "/api/v1/auth/login/"
REFRESH_URL = "/api/v1/auth/refresh/"
LOGOUT_URL = "/api/v1/auth/logout/"
PROTECTED_URL = "/api/v1/auth/logout/"  # any endpoint behind auth

PASSWORD = "S3cure-pass-123"


class FakeSessionStore:
    """In-memory replacement for Redis so tests do not need a server."""

    def __init__(self):
        self.data = {}

    def create_session(self, user_id):
        import uuid

        sid = uuid.uuid4().hex
        self.data[user_id] = sid
        return sid

    def get_active_sid(self, user_id):
        return self.data.get(user_id)

    def is_active(self, user_id, sid):
        return self.data.get(user_id) == sid

    def revoke_session(self, user_id):
        self.data.pop(user_id, None)


@pytest.fixture(autouse=True)
def fake_store(monkeypatch):
    fake = FakeSessionStore()
    for name in (
        "create_session",
        "get_active_sid",
        "is_active",
        "revoke_session",
    ):
        monkeypatch.setattr(session_store, name, getattr(fake, name))
    return fake


@pytest.fixture
def user(db):
    return User.objects.create_user(username="blue", password=PASSWORD)


@pytest.fixture
def client():
    return APIClient()


def do_login(client):
    response = client.post(
        LOGIN_URL, {"username": "blue", "password": PASSWORD}, format="json"
    )
    assert response.status_code == 200
    return response.json()


def test_login_success(client, user):
    tokens = do_login(client)
    assert "access" in tokens and "refresh" in tokens


def test_login_wrong_password(client, user):
    response = client.post(
        LOGIN_URL, {"username": "blue", "password": "wrong"}, format="json"
    )
    assert response.status_code == 401


def test_protected_endpoint_requires_token(client):
    response = client.post(PROTECTED_URL)
    assert response.status_code == 401


def test_valid_token_can_access(client, user):
    tokens = do_login(client)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
    response = client.post(PROTECTED_URL)
    assert response.status_code == 200


def test_second_login_kicks_first_session_immediately(user):
    device_a = APIClient()
    device_b = APIClient()

    tokens_a = do_login(device_a)
    device_a.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens_a['access']}")
    assert device_a.post(PROTECTED_URL).status_code == 200

    # Login from a second device.
    tokens_b = do_login(device_b)

    # Device A is rejected at once, its access token is still unexpired.
    device_a.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens_a['access']}")
    assert device_a.post(PROTECTED_URL).status_code == 401

    # Device B works.
    device_b.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens_b['access']}")
    assert device_b.post(PROTECTED_URL).status_code == 200


def test_old_refresh_token_rejected_after_new_login(user):
    device_a = APIClient()
    device_b = APIClient()

    tokens_a = do_login(device_a)
    do_login(device_b)

    response = device_a.post(REFRESH_URL, {"refresh": tokens_a["refresh"]}, format="json")
    assert response.status_code == 401


def test_refresh_returns_working_tokens(client, user):
    tokens = do_login(client)
    response = client.post(REFRESH_URL, {"refresh": tokens["refresh"]}, format="json")
    assert response.status_code == 200

    client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.json()['access']}")
    assert client.post(PROTECTED_URL).status_code == 200


def test_logout_revokes_session(client, user):
    tokens = do_login(client)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
    assert client.post(LOGOUT_URL).status_code == 200
    assert client.post(PROTECTED_URL).status_code == 401