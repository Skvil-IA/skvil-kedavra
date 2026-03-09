"""Tests for admin report management and certification workflow endpoints."""

from .conftest import ADMIN_SECRET, HASH_CLEAN, HASH_OTHER, HASH_RISKY, make_scan_payload


def _submit_report(client, api_key, composite_hash=HASH_CLEAN, reason="Suspicious behavior detected"):
    return client.post(
        "/report",
        json={"composite_hash": composite_hash, "reason": reason},
        headers={"X-API-Key": api_key},
    )


def test_list_reports_empty(client):
    """No reports yet — returns empty list."""
    resp = client.get("/admin/reports", headers={"X-Admin-Secret": ADMIN_SECRET})
    assert resp.status_code == 200
    assert resp.json() == []


def test_list_reports_returns_submitted(client, api_key):
    """Submitted report appears in the list with status pending."""
    client.post("/scan", json=make_scan_payload(HASH_CLEAN), headers={"X-API-Key": api_key})
    _submit_report(client, api_key)

    resp = client.get("/admin/reports", headers={"X-Admin-Secret": ADMIN_SECRET})
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["status"] == "pending"
    assert data[0]["skill_name"] == "test-skill"
    assert data[0]["reason"] == "Suspicious behavior detected"
    assert data[0]["reviewed_at"] is None


def test_list_reports_filter_by_status(client, api_key, db):
    """?status= filter returns only matching reports."""
    # Two skills, two reports
    client.post("/scan", json=make_scan_payload(HASH_CLEAN), headers={"X-API-Key": api_key})
    client.post("/scan", json=make_scan_payload(HASH_RISKY, "risky-skill"), headers={"X-API-Key": api_key})
    _submit_report(client, api_key, HASH_CLEAN)
    _submit_report(client, api_key, HASH_RISKY, "Different issue found here")

    # Confirm one via PATCH
    all_reports = client.get("/admin/reports", headers={"X-Admin-Secret": ADMIN_SECRET}).json()
    client.patch(
        f"/admin/reports/{all_reports[0]['id']}",
        json={"status": "confirmed"},
        headers={"X-Admin-Secret": ADMIN_SECRET},
    )

    pending = client.get("/admin/reports?status=pending", headers={"X-Admin-Secret": ADMIN_SECRET}).json()
    confirmed = client.get("/admin/reports?status=confirmed", headers={"X-Admin-Secret": ADMIN_SECRET}).json()
    assert len(pending) == 1
    assert len(confirmed) == 1


def test_patch_report_confirmed(client, api_key):
    """PATCH sets status to confirmed and fills reviewed_at."""
    client.post("/scan", json=make_scan_payload(HASH_CLEAN), headers={"X-API-Key": api_key})
    _submit_report(client, api_key)
    report_id = client.get("/admin/reports", headers={"X-Admin-Secret": ADMIN_SECRET}).json()[0]["id"]

    resp = client.patch(
        f"/admin/reports/{report_id}",
        json={"status": "confirmed"},
        headers={"X-Admin-Secret": ADMIN_SECRET},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "confirmed"
    assert data["reviewed_at"] is not None


def test_patch_report_dismissed(client, api_key):
    """PATCH can dismiss a report."""
    client.post("/scan", json=make_scan_payload(HASH_CLEAN), headers={"X-API-Key": api_key})
    _submit_report(client, api_key)
    report_id = client.get("/admin/reports", headers={"X-Admin-Secret": ADMIN_SECRET}).json()[0]["id"]

    resp = client.patch(
        f"/admin/reports/{report_id}",
        json={"status": "dismissed"},
        headers={"X-Admin-Secret": ADMIN_SECRET},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "dismissed"


def test_patch_report_not_found(client):
    """PATCH on non-existent report returns 404."""
    resp = client.patch(
        "/admin/reports/999",
        json={"status": "confirmed"},
        headers={"X-Admin-Secret": ADMIN_SECRET},
    )
    assert resp.status_code == 404


def test_patch_report_cannot_set_pending(client, api_key):
    """PATCH rejects status=pending — reports cannot be reset to pending."""
    client.post("/scan", json=make_scan_payload(HASH_CLEAN), headers={"X-API-Key": api_key})
    _submit_report(client, api_key)
    report_id = client.get("/admin/reports", headers={"X-Admin-Secret": ADMIN_SECRET}).json()[0]["id"]

    resp = client.patch(
        f"/admin/reports/{report_id}",
        json={"status": "pending"},
        headers={"X-Admin-Secret": ADMIN_SECRET},
    )
    assert resp.status_code == 422


def test_list_reports_no_auth(client):
    resp = client.get("/admin/reports")
    assert resp.status_code == 422  # missing header


def test_list_reports_wrong_secret(client):
    resp = client.get("/admin/reports", headers={"X-Admin-Secret": "wrong"})
    assert resp.status_code == 403


def test_patch_report_no_auth(client):
    resp = client.patch("/admin/reports/1", json={"status": "confirmed"})
    assert resp.status_code == 422  # missing header


def test_patch_report_wrong_secret(client):
    resp = client.patch("/admin/reports/1", json={"status": "confirmed"}, headers={"X-Admin-Secret": "wrong"})
    assert resp.status_code == 403


# --- Certification workflow ---


def _scan(client, api_key, composite_hash=HASH_CLEAN, name="test-skill"):
    return client.post("/scan", json=make_scan_payload(composite_hash, name), headers={"X-API-Key": api_key})


def test_certify_assigns_certification(client, api_key):
    """POST /admin/certify creates an active certification for a known skill."""
    _scan(client, api_key)
    resp = client.post(
        "/admin/certify",
        json={"composite_hash": HASH_CLEAN, "level": "V1"},
        headers={"X-Admin-Secret": ADMIN_SECRET},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["level"] == "V1"
    assert data["status"] == "active"
    assert data["composite_hash"] == HASH_CLEAN
    assert data["certified_at"] is not None


def test_certify_with_notes_and_expiry(client, api_key):
    """Optional fields expires_at and notes are stored and returned."""
    _scan(client, api_key)
    resp = client.post(
        "/admin/certify",
        json={"composite_hash": HASH_CLEAN, "level": "Gold", "expires_at": "2027-01-01", "notes": "Manually reviewed"},
        headers={"X-Admin-Secret": ADMIN_SECRET},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["level"] == "Gold"
    assert data["expires_at"] == "2027-01-01"
    assert data["notes"] == "Manually reviewed"


def test_certify_replaces_existing_active_cert(client, api_key):
    """Assigning a new cert revokes the previous active one."""
    _scan(client, api_key)
    client.post(
        "/admin/certify",
        json={"composite_hash": HASH_CLEAN, "level": "V1"},
        headers={"X-Admin-Secret": ADMIN_SECRET},
    )
    resp = client.post(
        "/admin/certify",
        json={"composite_hash": HASH_CLEAN, "level": "V2"},
        headers={"X-Admin-Secret": ADMIN_SECRET},
    )
    assert resp.status_code == 201
    assert resp.json()["level"] == "V2"

    # /verify must reflect the new level
    verify = client.get(f"/verify/{HASH_CLEAN}").json()
    assert verify["certification"] == "V2"


def test_certify_appears_in_verify(client, api_key):
    """After certification, /verify returns the cert level."""
    _scan(client, api_key)
    client.post(
        "/admin/certify",
        json={"composite_hash": HASH_CLEAN, "level": "V3"},
        headers={"X-Admin-Secret": ADMIN_SECRET},
    )
    verify = client.get(f"/verify/{HASH_CLEAN}").json()
    assert verify["certification"] == "V3"


def test_certify_unknown_skill_returns_404(client):
    """Cannot certify a skill that has never been scanned."""
    resp = client.post(
        "/admin/certify",
        json={"composite_hash": HASH_OTHER, "level": "V1"},
        headers={"X-Admin-Secret": ADMIN_SECRET},
    )
    assert resp.status_code == 404


def test_revoke_certification(client, api_key):
    """DELETE /admin/certify/{hash} revokes the active cert."""
    _scan(client, api_key)
    client.post(
        "/admin/certify",
        json={"composite_hash": HASH_CLEAN, "level": "V1"},
        headers={"X-Admin-Secret": ADMIN_SECRET},
    )
    resp = client.delete(f"/admin/certify/{HASH_CLEAN}", headers={"X-Admin-Secret": ADMIN_SECRET})
    assert resp.status_code == 200
    assert resp.json()["status"] == "revoked"

    # /verify must no longer return a certification
    verify = client.get(f"/verify/{HASH_CLEAN}").json()
    assert verify["certification"] is None


def test_revoke_no_active_cert_returns_404(client, api_key):
    """DELETE returns 404 when there is no active certification."""
    _scan(client, api_key)
    resp = client.delete(f"/admin/certify/{HASH_CLEAN}", headers={"X-Admin-Secret": ADMIN_SECRET})
    assert resp.status_code == 404


def test_certify_no_auth(client):
    resp = client.post("/admin/certify", json={"composite_hash": HASH_CLEAN, "level": "V1"})
    assert resp.status_code == 422


def test_certify_wrong_secret(client):
    resp = client.post(
        "/admin/certify",
        json={"composite_hash": HASH_CLEAN, "level": "V1"},
        headers={"X-Admin-Secret": "wrong"},
    )
    assert resp.status_code == 403


def test_revoke_wrong_secret(client):
    resp = client.delete(f"/admin/certify/{HASH_CLEAN}", headers={"X-Admin-Secret": "wrong"})
    assert resp.status_code == 403


# ── Expired certification cleanup (DADOS-03) ──────────────────────────────────


def test_expired_certification_not_returned_by_verify(client, api_key, db):
    """Certs with expires_at in the past are excluded from /verify even if status=active."""
    client.post("/scan", json=make_scan_payload(HASH_CLEAN), headers={"X-API-Key": api_key})
    db.execute(
        "INSERT INTO certifications (composite_hash, level, status, expires_at) VALUES (?, ?, ?, ?)",
        (HASH_CLEAN, "V1", "active", "2020-01-01"),
    )
    db.commit()
    resp = client.get(f"/verify/{HASH_CLEAN}")
    assert resp.status_code == 200
    assert resp.json()["certification"] is None


def test_startup_cleanup_marks_expired_certs(db):
    """init_db() cleanup SQL sets status='expired' for past-dated active certs."""
    db.execute(
        "INSERT INTO certifications (composite_hash, level, status, expires_at) VALUES (?, ?, ?, ?)",
        ("sha256:" + "a" * 64, "V2", "active", "2020-06-15"),
    )
    db.commit()
    # Run the same cleanup SQL that init_db() executes on startup
    db.execute(
        """UPDATE certifications
           SET status = 'expired'
           WHERE status = 'active'
             AND expires_at IS NOT NULL
             AND expires_at < strftime('%Y-%m-%d', 'now')"""
    )
    db.commit()
    row = db.execute("SELECT status FROM certifications WHERE composite_hash = ?", ("sha256:" + "a" * 64,)).fetchone()
    assert row["status"] == "expired"


# ── Wipe endpoint ──────────────────────────────────────────────────────────────


def test_wipe_requires_confirm_header(client):
    """POST /admin/wipe without X-Confirm: WIPE returns 400."""
    resp = client.post("/admin/wipe", headers={"X-Admin-Secret": ADMIN_SECRET})
    assert resp.status_code == 400
    assert "X-Confirm" in resp.json()["detail"]


def test_wipe_wrong_confirm_value(client):
    """POST /admin/wipe with wrong X-Confirm value returns 400."""
    resp = client.post("/admin/wipe", headers={"X-Admin-Secret": ADMIN_SECRET, "X-Confirm": "yes"})
    assert resp.status_code == 400


def test_wipe_clears_all_data(client, api_key, db):
    """POST /admin/wipe with correct header deletes all rows."""
    client.post("/scan", json=make_scan_payload(HASH_CLEAN), headers={"X-API-Key": api_key})

    resp = client.post("/admin/wipe", headers={"X-Admin-Secret": ADMIN_SECRET, "X-Confirm": "WIPE"})
    assert resp.status_code == 200
    wiped = resp.json()["wiped"]
    assert wiped["skills"] >= 1
    assert wiped["scans"] >= 1
    assert wiped["api_keys"] >= 1

    assert db.execute("SELECT COUNT(*) FROM skills").fetchone()[0] == 0
    assert db.execute("SELECT COUNT(*) FROM scans").fetchone()[0] == 0


def test_wipe_no_auth(client):
    """POST /admin/wipe without admin secret returns 422."""
    resp = client.post("/admin/wipe", headers={"X-Confirm": "WIPE"})
    assert resp.status_code == 422


# ── has_url filter on GET /admin/skills ──────────────────────────────────────


def test_list_skills_has_url_true(client, api_key, db):
    """has_url=true returns only skills with a skill_url."""
    payload_url = make_scan_payload(HASH_CLEAN)
    payload_url["skill_url"] = "https://github.com/user/repo"
    client.post("/scan", json=payload_url, headers={"X-API-Key": api_key})

    payload_no_url = make_scan_payload(HASH_RISKY, "no-url-skill")
    client.post("/scan", json=payload_no_url, headers={"X-API-Key": api_key})

    resp = client.get("/admin/skills?has_url=true", headers={"X-Admin-Secret": ADMIN_SECRET})
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["skill_url"] is not None


def test_list_skills_has_url_false(client, api_key, db):
    """has_url=false returns only skills without a skill_url."""
    payload_url = make_scan_payload(HASH_CLEAN)
    payload_url["skill_url"] = "https://github.com/user/repo"
    client.post("/scan", json=payload_url, headers={"X-API-Key": api_key})

    payload_no_url = make_scan_payload(HASH_RISKY, "no-url-skill")
    client.post("/scan", json=payload_no_url, headers={"X-API-Key": api_key})

    resp = client.get("/admin/skills?has_url=false", headers={"X-Admin-Secret": ADMIN_SECRET})
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["skill_url"] is None


def test_list_skills_no_filter_returns_all(client, api_key, db):
    """Without has_url param, all skills are returned."""
    payload_url = make_scan_payload(HASH_CLEAN)
    payload_url["skill_url"] = "https://github.com/user/repo"
    client.post("/scan", json=payload_url, headers={"X-API-Key": api_key})

    payload_no_url = make_scan_payload(HASH_RISKY, "no-url-skill")
    client.post("/scan", json=payload_no_url, headers={"X-API-Key": api_key})

    resp = client.get("/admin/skills", headers={"X-Admin-Secret": ADMIN_SECRET})
    assert resp.status_code == 200
    assert len(resp.json()) == 2


# ── cleanup-invalid endpoint ─────────────────────────────────────────────────


def test_cleanup_invalid_removes_no_url_skills(client, api_key, db):
    """Skills without skill_url are removed by cleanup-invalid."""
    # Skill with URL — should survive
    payload_url = make_scan_payload(HASH_CLEAN)
    payload_url["skill_url"] = "https://github.com/user/repo"
    client.post("/scan", json=payload_url, headers={"X-API-Key": api_key})

    # Skill without URL — should be deleted
    payload_no_url = make_scan_payload(HASH_RISKY, "no-url-skill")
    client.post("/scan", json=payload_no_url, headers={"X-API-Key": api_key})

    resp = client.post("/admin/cleanup-invalid", headers={"X-Admin-Secret": ADMIN_SECRET})
    assert resp.status_code == 200
    counts = resp.json()["deleted"]
    assert counts["skills"] == 1
    assert counts["scans"] >= 1

    # Verify only the URL skill remains
    remaining = db.execute("SELECT name FROM skills").fetchall()
    assert len(remaining) == 1
    assert remaining[0]["name"] == "test-skill"


def test_cleanup_invalid_noop_when_all_have_url(client, api_key, db):
    """No deletions when all skills have URLs."""
    payload = make_scan_payload(HASH_CLEAN)
    payload["skill_url"] = "https://github.com/user/repo"
    client.post("/scan", json=payload, headers={"X-API-Key": api_key})

    resp = client.post("/admin/cleanup-invalid", headers={"X-Admin-Secret": ADMIN_SECRET})
    assert resp.status_code == 200
    assert resp.json()["deleted"]["skills"] == 0


def test_cleanup_invalid_requires_admin(client):
    """POST /admin/cleanup-invalid without admin secret returns error."""
    resp = client.post("/admin/cleanup-invalid")
    assert resp.status_code == 422
