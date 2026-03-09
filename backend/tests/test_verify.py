"""Tests for GET /verify/{composite_hash} endpoint."""

import hashlib
import hmac
import json

from .conftest import HASH_CLEAN, HASH_OTHER, HASH_RISKY, make_scan_payload

CRUCIBLE_SECRET = "test-crucible-secret-xyz"


def test_verify_unknown_skill(client):
    resp = client.get(f"/verify/{HASH_CLEAN}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["known"] is False
    assert data["reputation_score"] is None


def test_verify_after_scan(client, api_key):
    client.post("/scan", json=make_scan_payload(), headers={"X-API-Key": api_key})

    resp = client.get(f"/verify/{HASH_CLEAN}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["known"] is True
    assert data["reputation_score"] == 54.0
    assert data["total_scans"] == 1
    assert data["certification"] is None
    assert data["risk_summary"]["last_score"] == 70
    assert data["risk_summary"]["last_risk_level"] == "caution"  # score 70 → caution (server-recomputed)


def test_verify_with_findings(client, api_key):
    findings = [
        {
            "severity": "critical",
            "category": "reverse_shell",
            "description": "Bash reverse shell",
            "file": "main.py",
            "line": 5,
        },
    ]
    client.post(
        "/scan",
        json=make_scan_payload(HASH_RISKY, "risky", findings),
        headers={"X-API-Key": api_key},
    )

    resp = client.get(f"/verify/{HASH_RISKY}")
    data = resp.json()
    assert data["known"] is True
    assert data["risk_summary"]["findings_by_severity"]["critical"] == 1


def test_verify_with_certification(client, api_key, db):
    """Skill with active certification shows cert level."""
    client.post("/scan", json=make_scan_payload(), headers={"X-API-Key": api_key})

    # Manually insert a certification
    db.execute(
        "INSERT INTO certifications (composite_hash, level, status) VALUES (?, ?, ?)",
        (HASH_CLEAN, "V1", "active"),
    )
    db.commit()

    resp = client.get(f"/verify/{HASH_CLEAN}")
    assert resp.json()["certification"] == "V1"


def test_verify_invalid_hash_format(client):
    resp = client.get("/verify/bad-hash")
    assert resp.status_code == 422


def test_verify_does_not_require_auth(client):
    """Verify endpoint is public — no API key needed."""
    resp = client.get(f"/verify/{HASH_OTHER}")
    assert resp.status_code == 200


def test_verify_confirmed_malicious_false_by_default(client, api_key):
    """Skills with no confirmed reports return confirmed_malicious=False."""
    client.post("/scan", json=make_scan_payload(), headers={"X-API-Key": api_key})
    resp = client.get(f"/verify/{HASH_CLEAN}")
    assert resp.json()["confirmed_malicious"] is False


def test_verify_confirmed_malicious_true_when_report_confirmed(client, api_key, db):
    """Skills with at least one confirmed report return confirmed_malicious=True."""
    client.post("/scan", json=make_scan_payload(), headers={"X-API-Key": api_key})

    # Insert a confirmed report directly
    skill = db.execute("SELECT id FROM skills WHERE composite_hash = ?", (HASH_CLEAN,)).fetchone()
    key = db.execute("SELECT id FROM api_keys LIMIT 1").fetchone()
    db.execute(
        "INSERT INTO reports (skill_id, api_key_id, reason, status) VALUES (?, ?, ?, ?)",
        (skill["id"], key["id"], "Contains reverse shell payload", "confirmed"),
    )
    db.commit()

    resp = client.get(f"/verify/{HASH_CLEAN}")
    assert resp.json()["confirmed_malicious"] is True


def test_verify_pending_report_does_not_set_confirmed_malicious(client, api_key, db):
    """Pending reports do not trigger confirmed_malicious — only confirmed ones do."""
    client.post("/scan", json=make_scan_payload(), headers={"X-API-Key": api_key})

    skill = db.execute("SELECT id FROM skills WHERE composite_hash = ?", (HASH_CLEAN,)).fetchone()
    key = db.execute("SELECT id FROM api_keys LIMIT 1").fetchone()
    db.execute(
        "INSERT INTO reports (skill_id, api_key_id, reason, status) VALUES (?, ?, ?, ?)",
        (skill["id"], key["id"], "Suspicious network activity detected in logs", "pending"),
    )
    db.commit()

    resp = client.get(f"/verify/{HASH_CLEAN}")
    assert resp.json()["confirmed_malicious"] is False


# ── Crucible field in verify response ────────────────────────────────────────


def test_verify_crucible_null_when_no_analysis(client, api_key):
    """crucible field is null when skill has not been analyzed by crucible."""
    client.post("/scan", json=make_scan_payload(), headers={"X-API-Key": api_key})
    data = client.get(f"/verify/{HASH_CLEAN}").json()
    assert data["known"] is True
    assert data["crucible"] is None


def test_verify_crucible_populated_after_callback(client, api_key, monkeypatch):
    """crucible field contains score, verdict, and certified after callback is processed."""
    import importlib

    import app.config as cfg

    monkeypatch.setenv("CRUCIBLE_SECRET", CRUCIBLE_SECRET)
    importlib.reload(cfg)
    import app.routers.crucible as cr

    importlib.reload(cr)

    # Submit scan and capture scan_id
    scan_resp = client.post("/scan", json=make_scan_payload(), headers={"X-API-Key": api_key})
    assert scan_resp.status_code == 201
    scan_id = scan_resp.json()["scan_id"]

    # Before callback: crucible field must be null
    assert client.get(f"/verify/{HASH_CLEAN}").json()["crucible"] is None

    # Post crucible callback
    callback = {
        "scan_id": scan_id,
        "composite_hash": HASH_CLEAN,
        "status": "suspicious",
        "behavioral_findings": [
            {"syscall": "connect", "target": "1.2.3.4:443", "severity": "high", "description": "Outbound connection"}
        ],
        "certified": False,
        "crucible_score": 60.0,
        "sandbox_duration_ms": 2000,
    }
    body = json.dumps(callback).encode()
    sig = "sha256=" + hmac.new(CRUCIBLE_SECRET.encode(), body, hashlib.sha256).hexdigest()
    cb_resp = client.post(
        "/crucible/callback",
        content=body,
        headers={"Content-Type": "application/json", "X-Crucible-Signature": sig},
    )
    assert cb_resp.status_code == 200

    # After callback: crucible data must be populated
    data = client.get(f"/verify/{HASH_CLEAN}").json()
    assert data["crucible"] is not None
    assert data["crucible"]["status"] == "suspicious"
    assert data["crucible"]["score"] == 60.0
    assert data["crucible"]["certified"] is False
    assert len(data["crucible"]["behavioral_findings"]) == 1
    assert data["crucible"]["behavioral_findings"][0]["syscall"] == "connect"

    importlib.reload(cfg)
    importlib.reload(cr)
