"""Tests for POST /report endpoint."""

import pytest

from .conftest import HASH_CLEAN, HASH_OTHER, make_scan_payload


def test_report_known_skill(client, api_key):
    client.post("/scan", json=make_scan_payload(), headers={"X-API-Key": api_key})

    resp = client.post(
        "/report",
        json={
            "composite_hash": HASH_CLEAN,
            "reason": "This skill appears suspicious and may be unsafe",
        },
        headers={"X-API-Key": api_key},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["report_id"] >= 1
    assert data["status"] == "pending"


def test_report_unknown_skill(client, api_key):
    resp = client.post(
        "/report",
        json={
            "composite_hash": HASH_OTHER,
            "reason": "This skill appears suspicious and may be unsafe",
        },
        headers={"X-API-Key": api_key},
    )
    assert resp.status_code == 404


def test_report_no_auth(client):
    resp = client.post(
        "/report",
        json={
            "composite_hash": HASH_CLEAN,
            "reason": "This skill appears suspicious and may be unsafe",
        },
    )
    assert resp.status_code == 401


def test_report_reason_too_short(client, api_key):
    client.post("/scan", json=make_scan_payload(), headers={"X-API-Key": api_key})

    resp = client.post(
        "/report",
        json={"composite_hash": HASH_CLEAN, "reason": "short"},
        headers={"X-API-Key": api_key},
    )
    assert resp.status_code == 422


def test_report_with_details(client, api_key):
    client.post("/scan", json=make_scan_payload(), headers={"X-API-Key": api_key})

    resp = client.post(
        "/report",
        json={
            "composite_hash": HASH_CLEAN,
            "reason": "Skill phones home to external server on every run",
            "details": "Found hardcoded IP 192.168.1.1 in main.py line 42",
        },
        headers={"X-API-Key": api_key},
    )
    assert resp.status_code == 201


@pytest.mark.skip(reason="rate limits temporarily disabled for external testing")
def test_report_duplicate_same_skill_same_day_blocked(client, api_key):
    """Same key reporting the same skill twice in one day is rejected."""
    client.post("/scan", json=make_scan_payload(), headers={"X-API-Key": api_key})

    resp1 = client.post(
        "/report",
        json={
            "composite_hash": HASH_CLEAN,
            "reason": "This skill phones home to an external server",
        },
        headers={"X-API-Key": api_key},
    )
    assert resp1.status_code == 201

    resp2 = client.post(
        "/report",
        json={
            "composite_hash": HASH_CLEAN,
            "reason": "Suspicious behavior observed in network traffic",
        },
        headers={"X-API-Key": api_key},
    )
    assert resp2.status_code == 429


@pytest.mark.skip(reason="rate limits temporarily disabled for external testing")
def test_report_daily_limit(client, api_key, db):
    """After 10 reports in a day, further reports are rejected."""
    client.post("/scan", json=make_scan_payload(), headers={"X-API-Key": api_key})

    # Get the api_key id from db
    key_row = db.execute("SELECT id FROM api_keys LIMIT 1").fetchone()

    # Insert 10 reports directly to hit the limit fast
    skill = db.execute("SELECT id FROM skills LIMIT 1").fetchone()
    for _ in range(10):
        db.execute(
            "INSERT INTO reports (skill_id, api_key_id, reason) VALUES (?, ?, ?)",
            (skill["id"], key_row["id"], "Test report reason filling limit"),
        )
    db.commit()

    resp = client.post(
        "/report",
        json={
            "composite_hash": HASH_CLEAN,
            "reason": "This should be rejected due to daily limit",
        },
        headers={"X-API-Key": api_key},
    )
    assert resp.status_code == 429
