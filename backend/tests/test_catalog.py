"""Tests for GET /catalog endpoint."""

from .conftest import ADMIN_SECRET, HASH_CLEAN, HASH_RISKY, _backdate_key, make_scan_payload


def _scan_and_certify(client, db, composite_hash, name="test-skill", level="V1", frontmatter=None):
    """Helper: create key, scan with optional frontmatter, certify."""
    resp = client.post("/keys", headers={"X-Admin-Secret": ADMIN_SECRET})
    key = resp.json()["api_key"]
    _backdate_key(db, key[:12])
    payload = make_scan_payload(composite_hash, name)
    if frontmatter is not None:
        payload["frontmatter"] = frontmatter
    client.post("/scan", json=payload, headers={"X-API-Key": key})
    client.post(
        "/admin/certify",
        json={"composite_hash": composite_hash, "level": level},
        headers={"X-Admin-Secret": ADMIN_SECRET},
    )


def test_catalog_empty(client):
    """No certifications returns empty list."""
    resp = client.get("/catalog")
    assert resp.status_code == 200
    assert resp.json() == []


def test_catalog_returns_certified_skills(client, db):
    """Certified skill appears with all expected fields."""
    _scan_and_certify(
        client,
        db,
        HASH_CLEAN,
        "catalog-skill",
        level="V2",
        frontmatter={"name": "catalog-skill", "version": "2.1", "author": "alice", "description": "A test skill"},
    )
    resp = client.get("/catalog")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    skill = data[0]
    assert skill["name"] == "catalog-skill"
    assert skill["composite_hash"] == HASH_CLEAN
    assert skill["level"] == "V2"
    assert skill["reputation_score"] > 0
    assert skill["total_scans"] == 1
    assert skill["file_count"] >= 0
    assert skill["author"] == "alice"
    assert skill["version"] == "2.1"
    assert skill["description"] == "A test skill"


def test_catalog_excludes_revoked(client, db):
    """Revoked certification does not appear in catalog."""
    _scan_and_certify(client, db, HASH_CLEAN)
    client.delete(f"/admin/certify/{HASH_CLEAN}", headers={"X-Admin-Secret": ADMIN_SECRET})
    resp = client.get("/catalog")
    assert resp.status_code == 200
    assert resp.json() == []


def test_catalog_multiple_skills(client, db):
    """Multiple certified skills all returned."""
    _scan_and_certify(client, db, HASH_CLEAN, "skill-a")
    _scan_and_certify(client, db, HASH_RISKY, "skill-b")
    resp = client.get("/catalog")
    data = resp.json()
    assert len(data) == 2
    names = {d["name"] for d in data}
    assert names == {"skill-a", "skill-b"}
