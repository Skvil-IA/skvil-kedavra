"""Tests for POST /register — public auto-registration endpoint."""

from .conftest import make_scan_payload


def test_register_returns_premium_key(client):
    resp = client.post("/register")
    assert resp.status_code == 201
    data = resp.json()
    assert data["api_key"].startswith("sk_")
    assert data["tier"] == "premium"
    assert "key_prefix" in data


def test_register_key_works_for_scan(client):
    key = client.post("/register").json()["api_key"]
    resp = client.post("/scan", json=make_scan_payload(), headers={"X-API-Key": key})
    assert resp.status_code == 201


def test_register_daily_limit(client, db):
    """Rate limit is enforced — pre-fill DB to one below limit, then hit it."""
    import backend.app.routers.register as reg_module

    limit = reg_module.DAILY_LIMIT
    # Insert (limit - 1) fake registrations from the testclient IP
    for i in range(limit - 1):
        db.execute(
            "INSERT INTO api_keys (key_hash, key_prefix, tier, ip_address) VALUES (?, ?, 'premium', 'testclient')",
            (f"fakehash{i:06d}", f"sk_fake{i:06d}"),
        )
    db.commit()

    # This one should succeed (reaches exactly limit)
    resp = client.post("/register")
    assert resp.status_code == 201

    # This one should be rejected
    resp = client.post("/register")
    assert resp.status_code == 429
    assert "limit" in resp.json()["detail"].lower()


def test_register_keys_are_unique(client):
    keys = [client.post("/register").json()["api_key"] for _ in range(3)]
    assert len(set(keys)) == 3
