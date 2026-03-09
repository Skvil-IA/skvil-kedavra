"""Tests for GET /stats endpoint."""

from .conftest import make_scan_payload


def test_stats_returns_zeros_on_empty_db(client):
    resp = client.get("/stats")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 0
    assert data["trusted"] == 0
    assert data["critical"] == 0
    assert data["certified"] == 0
    assert data["verifiable"] == 0


def test_stats_counts_skills(client, api_key):
    client.post("/scan", json=make_scan_payload(), headers={"X-API-Key": api_key})
    resp = client.get("/stats")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 1


def test_stats_verifiable_counts_skills_with_url(client, api_key, db):
    """verifiable counts only skills that have a skill_url."""
    # Scan with URL
    payload = make_scan_payload()
    payload["skill_url"] = "https://github.com/user/repo"
    client.post("/scan", json=payload, headers={"X-API-Key": api_key})

    # Scan without URL
    from .conftest import HASH_RISKY

    client.post("/scan", json=make_scan_payload(HASH_RISKY, "no-url-skill"), headers={"X-API-Key": api_key})

    resp = client.get("/stats")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 2
    assert data["verifiable"] == 1


def test_stats_no_auth_required(client):
    resp = client.get("/stats")
    assert resp.status_code == 200
