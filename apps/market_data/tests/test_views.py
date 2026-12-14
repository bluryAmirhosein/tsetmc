import json

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.market_data import selectors

from .test_selectors import make_quote

BASE = "/api/v1/market"
FETCHED_AT = "2026-12-14T11:00:27.487235+00:00"

SAMPLE = [
    make_quote("1", "AAA", industry_code="34", volume=900, value=5000),
    make_quote("2", "BBB", industry_code="34", volume=500, value=9000),
    make_quote(
        "3", "CCC", industry_code="68", security_type_code=380, volume=100, value=7000
    ),
]


@pytest.fixture
def fake_cache(monkeypatch):
    state = {
        "meta": {
            "mode": "full",
            "fetched_at": FETCHED_AT,
            "trade_date": "2026-12-14",
            "count": str(len(SAMPLE)),
            "skipped": "0",
            "duration_ms": "700",
        },
        "quotes": {quote["ins_code"]: json.dumps(quote) for quote in SAMPLE},
    }

    def get_quote(ins_code):
        raw = state["quotes"].get(ins_code)
        return json.loads(raw) if raw else None

    monkeypatch.setattr(selectors.cache, "get_meta", lambda: dict(state["meta"]))
    monkeypatch.setattr(
        selectors.cache, "get_snapshot_values", lambda: list(state["quotes"].values())
    )
    monkeypatch.setattr(selectors.cache, "get_quote", get_quote)
    selectors.reset_local_cache()
    yield state
    selectors.reset_local_cache()


@pytest.fixture
def client(db):
    user = get_user_model().objects.create_user(username="blue", password="x-pass-123")
    api = APIClient()
    api.force_authenticate(user=user)
    return api


def test_endpoints_require_authentication(fake_cache):
    anonymous = APIClient()
    for path in ("/status/", "/summary/", "/quotes/", "/quotes/1/"):
        assert anonymous.get(f"{BASE}{path}").status_code == 401


def test_status(client, fake_cache):
    response = client.get(f"{BASE}/status/")
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 3
    assert body["trade_date"] == "2026-12-14"
    assert body["last_error"] is None


def test_status_without_snapshot_is_still_200(client, fake_cache):
    fake_cache["meta"] = {}
    response = client.get(f"{BASE}/status/")
    assert response.status_code == 200
    assert response.json()["fetched_at"] is None
    assert response.json()["is_stale"] is True


def test_list_defaults_to_value_descending(client, fake_cache):
    response = client.get(f"{BASE}/quotes/")
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 3
    assert [item["symbol"] for item in body["results"]] == ["BBB", "CCC", "AAA"]
    assert "fetched_at" in body["meta"]


def test_list_filters_and_ordering(client, fake_cache):
    response = client.get(
        f"{BASE}/quotes/", {"industry_code": "34", "ordering": "volume"}
    )
    assert [item["symbol"] for item in response.json()["results"]] == ["BBB", "AAA"]


def test_list_pagination(client, fake_cache):
    response = client.get(f"{BASE}/quotes/", {"page_size": 2})
    body = response.json()
    assert body["count"] == 3
    assert len(body["results"]) == 2
    assert body["next"] is not None
    assert body["previous"] is None


def test_list_rejects_invalid_ordering(client, fake_cache):
    response = client.get(f"{BASE}/quotes/", {"ordering": "not_a_field"})
    assert response.status_code == 400


def test_list_returns_503_without_snapshot(client, fake_cache):
    fake_cache["meta"] = {}
    assert client.get(f"{BASE}/quotes/").status_code == 503


def test_detail(client, fake_cache):
    response = client.get(f"{BASE}/quotes/2/")
    assert response.status_code == 200
    assert response.json()["data"]["symbol"] == "BBB"


def test_detail_not_found(client, fake_cache):
    assert client.get(f"{BASE}/quotes/999/").status_code == 404


def test_summary(client, fake_cache):
    response = client.get(f"{BASE}/summary/")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3
    assert body["by_industry"][0] == {"code": "34", "count": 2}