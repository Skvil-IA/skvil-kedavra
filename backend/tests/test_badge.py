"""Tests for GET /badge/{hash}.svg endpoint."""

from .conftest import ADMIN_SECRET, HASH_CLEAN, _backdate_key, make_scan_payload


def _certify(client, db, composite_hash, level="V1"):
    """Helper: scan a skill then certify it."""
    # Create an aged key and submit a scan so the skill exists
    resp = client.post("/keys", headers={"X-Admin-Secret": ADMIN_SECRET})
    key = resp.json()["api_key"]
    _backdate_key(db, key[:12])
    client.post("/scan", json=make_scan_payload(composite_hash), headers={"X-API-Key": key})
    # Certify
    client.post(
        "/admin/certify",
        json={"composite_hash": composite_hash, "level": level},
        headers={"X-Admin-Secret": ADMIN_SECRET},
    )


def test_badge_unknown_hash(client):
    """Unknown hash returns grey 'not certified' badge."""
    unknown = "sha256:" + "0" * 64
    resp = client.get(f"/badge/{unknown}.svg")
    assert resp.status_code == 200
    assert "not certified" in resp.text


def test_badge_certified_skill(client, db):
    """Certified skill returns badge with level and score."""
    _certify(client, db, HASH_CLEAN, "V1")
    resp = client.get(f"/badge/{HASH_CLEAN}.svg")
    assert resp.status_code == 200
    assert "V1" in resp.text
    assert "skvil certified" in resp.text
    assert "score" in resp.text


def test_badge_no_cert(client, api_key):
    """Skill exists but has no certification — grey badge."""
    client.post("/scan", json=make_scan_payload(HASH_CLEAN), headers={"X-API-Key": api_key})
    resp = client.get(f"/badge/{HASH_CLEAN}.svg")
    assert resp.status_code == 200
    assert "not certified" in resp.text


def test_badge_revoked_cert(client, db):
    """Revoked certification treated as not certified."""
    _certify(client, db, HASH_CLEAN)
    # Revoke
    client.delete(f"/admin/certify/{HASH_CLEAN}", headers={"X-Admin-Secret": ADMIN_SECRET})
    resp = client.get(f"/badge/{HASH_CLEAN}.svg")
    assert resp.status_code == 200
    assert "not certified" in resp.text


def test_badge_content_type(client):
    """Response Content-Type is image/svg+xml."""
    unknown = "sha256:" + "a" * 64
    resp = client.get(f"/badge/{unknown}.svg")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/svg+xml"


def test_badge_cache_control(client):
    """Cache-Control header is present."""
    unknown = "sha256:" + "b" * 64
    resp = client.get(f"/badge/{unknown}.svg")
    assert resp.status_code == 200
    assert "max-age=300" in resp.headers["cache-control"]
    assert "s-maxage=60" in resp.headers["cache-control"]


def test_badge_invalid_hash(client):
    """Invalid hash format returns 422."""
    resp = client.get("/badge/not-a-hash.svg")
    assert resp.status_code == 422
