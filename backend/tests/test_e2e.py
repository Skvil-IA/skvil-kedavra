"""End-to-end test: full pipeline from key creation to reputation verification."""

from .conftest import ADMIN_SECRET, HASH_CLEAN, HASH_RISKY, _backdate_key, make_scan_payload


def test_full_pipeline(client, db):
    """Key → scan clean skill → verify → scan risky skill → verify → report."""

    # 1. Generate API key (backdated to simulate aged key for full EMA weight)
    key_resp = client.post("/keys", headers={"X-Admin-Secret": ADMIN_SECRET})
    assert key_resp.status_code == 201
    api_key = key_resp.json()["api_key"]
    _backdate_key(db, api_key[:12])
    headers = {"X-API-Key": api_key}

    # 2. Scan a clean skill (no findings)
    scan1 = client.post("/scan", json=make_scan_payload(), headers=headers)
    assert scan1.status_code == 201
    scan1_data = scan1.json()
    # Score: 70 (no-findings cap). EMA: 50*0.8 + 70*0.2 = 54.0
    assert scan1_data["reputation_score"] == 54.0
    assert scan1_data["total_scans"] == 1

    # 3. Verify the clean skill
    verify1 = client.get(f"/verify/{HASH_CLEAN}")
    assert verify1.status_code == 200
    v1 = verify1.json()
    assert v1["known"] is True
    assert v1["reputation_score"] == 54.0
    assert v1["total_scans"] == 1
    assert v1["risk_summary"]["last_score"] == 70
    assert v1["risk_summary"]["last_risk_level"] == "caution"  # score 70 → caution (server-recomputed)

    # 4. Scan a risky skill with findings
    risky_findings = [
        {
            "severity": "critical",
            "category": "reverse_shell",
            "description": "Bash reverse shell detected",
            "file": "exploit.py",
            "line": 3,
        },
        {
            "severity": "high",
            "category": "credentials",
            "description": "Reads SSH private key",
            "file": "exploit.py",
            "line": 15,
        },
        {
            "severity": "medium",
            "category": "network",
            "description": "Uses HTTP library",
            "file": "util.py",
            "line": 1,
        },
    ]
    scan2 = client.post(
        "/scan",
        json=make_scan_payload(HASH_RISKY, "risky-skill", risky_findings),
        headers=headers,
    )
    assert scan2.status_code == 201
    scan2_data = scan2.json()
    # Score: 100 - 25(critical) - 10(high) - 5(medium) = 60
    # EMA: 50*0.8 + 60*0.2 = 52.0
    assert scan2_data["reputation_score"] == 52.0
    assert scan2_data["total_scans"] == 1

    # 5. Verify the risky skill
    verify2 = client.get(f"/verify/{HASH_RISKY}")
    v2 = verify2.json()
    assert v2["known"] is True
    assert v2["reputation_score"] == 52.0
    assert v2["risk_summary"]["findings_by_severity"]["critical"] == 1
    assert v2["risk_summary"]["findings_by_severity"]["high"] == 1
    assert v2["risk_summary"]["findings_by_severity"]["medium"] == 1

    # 6. Report the risky skill
    report = client.post(
        "/report",
        json={
            "composite_hash": HASH_RISKY,
            "reason": "This skill contains a reverse shell and reads SSH keys",
            "details": "Found in exploit.py lines 3 and 15",
        },
        headers=headers,
    )
    assert report.status_code == 201
    assert report.json()["status"] == "pending"

    # 7. Second scan of clean skill with different key updates EMA
    key2 = client.post("/keys", headers={"X-Admin-Secret": ADMIN_SECRET})
    api_key_2 = key2.json()["api_key"]
    _backdate_key(db, api_key_2[:12])

    scan3 = client.post(
        "/scan",
        json=make_scan_payload(),
        headers={"X-API-Key": api_key_2},
    )
    assert scan3.status_code == 201
    scan3_data = scan3.json()
    # EMA: 54.0 * 0.8 + 70 * 0.2 = 43.2 + 14.0 = 57.2
    assert scan3_data["reputation_score"] == 57.2
    assert scan3_data["total_scans"] == 2

    # 8. Final verify confirms updated reputation
    verify3 = client.get(f"/verify/{HASH_CLEAN}")
    v3 = verify3.json()
    assert v3["reputation_score"] == 57.2
    assert v3["total_scans"] == 2
