"""Tests for POST /keys endpoint."""

from .conftest import ADMIN_SECRET


def test_create_key_free(client):
    resp = client.post("/keys", headers={"X-Admin-Secret": ADMIN_SECRET})
    assert resp.status_code == 201
    data = resp.json()
    assert data["api_key"].startswith("sk_")
    assert data["tier"] == "free"
    assert len(data["key_prefix"]) == 12


def test_create_key_premium(client):
    resp = client.post(
        "/keys",
        params={"tier": "premium"},
        headers={"X-Admin-Secret": ADMIN_SECRET},
    )
    assert resp.status_code == 201
    assert resp.json()["tier"] == "premium"


def test_create_key_platform(client):
    resp = client.post(
        "/keys",
        params={"tier": "platform"},
        headers={"X-Admin-Secret": ADMIN_SECRET},
    )
    assert resp.status_code == 201
    assert resp.json()["tier"] == "platform"


def test_create_key_missing_secret(client):
    resp = client.post("/keys")
    assert resp.status_code == 422


def test_create_key_wrong_secret(client):
    resp = client.post("/keys", headers={"X-Admin-Secret": "wrong-secret"})
    assert resp.status_code == 403
