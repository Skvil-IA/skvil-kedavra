"""Tests for POST /crucible/callback endpoint."""

import hashlib
import hmac
import json

import pytest

from .conftest import HASH_CLEAN, make_scan_payload

CRUCIBLE_SECRET = "test-crucible-secret-xyz"


@pytest.fixture(autouse=True)
def set_crucible_secret(monkeypatch):
    """Set CRUCIBLE_SECRET env var so the callback endpoint is active in tests."""
    monkeypatch.setenv("CRUCIBLE_SECRET", CRUCIBLE_SECRET)
    # Re-import config so the module picks up the patched env var
    import importlib

    import app.config as cfg

    importlib.reload(cfg)
    import app.routers.crucible as cr

    importlib.reload(cr)
    yield
    importlib.reload(cfg)
    importlib.reload(cr)


def _make_scan(client, api_key, skill_url=None):
    """Submit a scan and return (scan_id, composite_hash)."""
    payload = make_scan_payload()
    if skill_url:
        payload["skill_url"] = skill_url
    resp = client.post("/scan", json=payload, headers={"X-API-Key": api_key})
    assert resp.status_code == 201
    return resp.json()["scan_id"], HASH_CLEAN


def _callback_payload(scan_id, composite_hash, **overrides):
    base = {
        "scan_id": scan_id,
        "composite_hash": composite_hash,
        "status": "clean",
        "behavioral_findings": [],
        "certified": False,
        "crucible_score": 90.0,
        "sandbox_duration_ms": 1500,
    }
    base.update(overrides)
    return base


def _sign(payload: dict) -> str:
    """Compute HMAC-SHA256 signature for a callback payload."""
    body = json.dumps(payload).encode()
    return "sha256=" + hmac.new(CRUCIBLE_SECRET.encode(), body, hashlib.sha256).hexdigest()


def _post_callback(client, payload):
    """POST to /crucible/callback with proper HMAC signature."""
    body = json.dumps(payload).encode()
    sig = "sha256=" + hmac.new(CRUCIBLE_SECRET.encode(), body, hashlib.sha256).hexdigest()
    return client.post(
        "/crucible/callback",
        content=body,
        headers={"Content-Type": "application/json", "X-Crucible-Signature": sig},
    )


# ── Auth tests ────────────────────────────────────────────────────────────────


def test_callback_missing_signature(client, api_key):
    scan_id, composite_hash = _make_scan(client, api_key)
    resp = client.post("/crucible/callback", json=_callback_payload(scan_id, composite_hash))
    assert resp.status_code == 403


def test_callback_wrong_signature(client, api_key):
    scan_id, composite_hash = _make_scan(client, api_key)
    resp = client.post(
        "/crucible/callback",
        json=_callback_payload(scan_id, composite_hash),
        headers={"X-Crucible-Signature": "sha256=deadbeef"},
    )
    assert resp.status_code == 403


def test_callback_invalid_signature_format(client, api_key):
    """Signature header without 'sha256=' prefix is rejected."""
    scan_id, composite_hash = _make_scan(client, api_key)
    payload = _callback_payload(scan_id, composite_hash)
    body = json.dumps(payload).encode()
    raw_sig = hmac.new(CRUCIBLE_SECRET.encode(), body, hashlib.sha256).hexdigest()
    resp = client.post(
        "/crucible/callback",
        content=body,
        headers={"Content-Type": "application/json", "X-Crucible-Signature": raw_sig},
    )
    assert resp.status_code == 403


def test_callback_valid_signature(client, api_key):
    scan_id, composite_hash = _make_scan(client, api_key)
    resp = _post_callback(client, _callback_payload(scan_id, composite_hash))
    assert resp.status_code == 200
    assert resp.json()["accepted"] is True
    assert resp.json()["scan_id"] == scan_id


# ── Data persistence tests ────────────────────────────────────────────────────


def test_callback_updates_crucible_status(client, api_key, db):
    scan_id, composite_hash = _make_scan(client, api_key)

    _post_callback(client, _callback_payload(scan_id, composite_hash, crucible_score=85.0))

    row = db.execute("SELECT crucible_status, crucible_score FROM scans WHERE id = ?", (scan_id,)).fetchone()
    assert row["crucible_status"] == "done"
    assert row["crucible_score"] == 85.0


def test_callback_persists_behavioral_findings(client, api_key, db):
    scan_id, composite_hash = _make_scan(client, api_key)

    findings = [
        {
            "syscall": "connect",
            "target": "192.168.1.1:4444",
            "severity": "critical",
            "description": "Outbound connection",
        },
        {"syscall": "execve", "target": "/bin/sh", "severity": "high", "description": "Shell execution"},
    ]
    _post_callback(client, _callback_payload(scan_id, composite_hash, behavioral_findings=findings))

    rows = db.execute("SELECT * FROM crucible_findings WHERE scan_id = ?", (scan_id,)).fetchall()
    assert len(rows) == 2
    syscalls = {r["syscall"] for r in rows}
    assert syscalls == {"connect", "execve"}


def test_callback_updates_ema_with_higher_weight(client, api_key, db):
    """Crucible EMA weight is 0.4 vs regular 0.2 — reputation moves more."""
    scan_id, composite_hash = _make_scan(client, api_key)

    # Get reputation after initial scan (EMA = 50*0.8 + 70*0.2 = 54.0, no-findings cap)
    skill_before = db.execute(
        "SELECT reputation_score FROM skills WHERE composite_hash = ?", (composite_hash,)
    ).fetchone()
    rep_before = skill_before["reputation_score"]

    _post_callback(client, _callback_payload(scan_id, composite_hash, crucible_score=100.0))

    skill_after = db.execute(
        "SELECT reputation_score FROM skills WHERE composite_hash = ?", (composite_hash,)
    ).fetchone()
    rep_after = skill_after["reputation_score"]

    # EMA: rep_before * 0.6 + 100 * 0.4 — reputation should increase
    expected = round(rep_before * 0.6 + 100.0 * 0.4, 10)
    assert abs(rep_after - expected) < 0.01


def test_callback_grants_certification(client, api_key, db):
    scan_id, composite_hash = _make_scan(client, api_key)

    _post_callback(client, _callback_payload(scan_id, composite_hash, certified=True, crucible_score=95.0))

    cert = db.execute(
        "SELECT level, status, notes FROM certifications WHERE composite_hash = ? AND status = 'active'",
        (composite_hash,),
    ).fetchone()
    assert cert is not None
    assert cert["level"] == "V1"
    assert "crucible" in cert["notes"].lower()


# ── Edge case tests ───────────────────────────────────────────────────────────


def test_callback_unknown_scan_id(client, api_key):
    resp = _post_callback(client, _callback_payload(99999, HASH_CLEAN))
    assert resp.status_code == 404


def test_callback_hash_mismatch(client, api_key, db):
    """Crucible recomputes hash from its own clone — different hash is accepted and processed."""
    scan_id, _ = _make_scan(client, api_key)
    crucible_hash = "sha256:" + "a" * 64  # Crucible's own computed hash (differs from ours)

    resp = _post_callback(client, _callback_payload(scan_id, crucible_hash))
    assert resp.status_code == 200

    # Verify the scan was fully processed despite hash difference
    row = db.execute("SELECT crucible_status FROM scans WHERE id = ?", (scan_id,)).fetchone()
    assert row["crucible_status"] == "done"


def test_callback_certification_uses_canonical_hash(client, api_key, db):
    """Certification is granted for the skill's canonical hash, not Crucible's recomputed hash."""
    scan_id, original_hash = _make_scan(client, api_key)
    crucible_hash = "sha256:" + "b" * 64  # Different from client's hash

    _post_callback(client, _callback_payload(scan_id, crucible_hash, certified=True, crucible_score=95.0))

    # Certification must be for the original client hash, not the crucible hash
    cert = db.execute(
        "SELECT level FROM certifications WHERE composite_hash = ? AND status = 'active'",
        (original_hash,),
    ).fetchone()
    assert cert is not None
    assert cert["level"] == "V1"

    # No certification should exist for crucible's hash
    wrong_cert = db.execute(
        "SELECT id FROM certifications WHERE composite_hash = ?",
        (crucible_hash,),
    ).fetchone()
    assert wrong_cert is None


def test_callback_error_status_blocks_reprocessing(client, api_key):
    """Once a scan is marked as error, further callbacks are rejected (idempotent ack)."""
    scan_id, composite_hash = _make_scan(client, api_key)

    # First: pipeline error marks scan as error
    r1 = _post_callback(
        client,
        {
            "scan_id": scan_id,
            "composite_hash": None,
            "status": "error",
            "behavioral_findings": [],
            "certified": False,
            "crucible_score": 0.0,
            "sandbox_duration_ms": 500,
        },
    )
    assert r1.status_code == 200

    # Second: try to reprocess with a "clean" callback — should be silently acked, not processed
    resp = _post_callback(client, _callback_payload(scan_id, composite_hash, certified=True, crucible_score=100.0))
    assert resp.status_code == 200
    assert resp.json()["accepted"] is True


def test_callback_null_hash_pipeline_error(client, api_key, db):
    """composite_hash=null means crucible pipeline error — scan marked as error, no EMA update."""
    scan_id, _ = _make_scan(client, api_key)

    resp = _post_callback(
        client,
        {
            "scan_id": scan_id,
            "composite_hash": None,
            "status": "error",
            "behavioral_findings": [],
            "certified": False,
            "crucible_score": 0.0,
            "sandbox_duration_ms": 500,
        },
    )
    assert resp.status_code == 200
    assert resp.json()["accepted"] is True

    row = db.execute("SELECT crucible_status FROM scans WHERE id = ?", (scan_id,)).fetchone()
    assert row["crucible_status"] == "error"


def test_callback_null_hash_unknown_scan(client, api_key):
    """composite_hash=null with unknown scan_id returns 404."""
    resp = _post_callback(
        client,
        {
            "scan_id": 99999,
            "composite_hash": None,
            "status": "error",
            "behavioral_findings": [],
            "certified": False,
            "crucible_score": 0.0,
            "sandbox_duration_ms": 500,
        },
    )
    assert resp.status_code == 404


def test_callback_idempotent(client, api_key, db):
    """Second callback for same scan_id is silently accepted (no duplicate processing)."""
    scan_id, composite_hash = _make_scan(client, api_key)
    payload = _callback_payload(scan_id, composite_hash, certified=True)

    r1 = _post_callback(client, payload)
    r2 = _post_callback(client, payload)

    assert r1.status_code == 200
    assert r2.status_code == 200

    # Only one certification entry should exist
    certs = db.execute(
        "SELECT COUNT(*) as cnt FROM certifications WHERE composite_hash = ?", (composite_hash,)
    ).fetchone()
    assert certs["cnt"] == 1
