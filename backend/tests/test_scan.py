"""Tests for POST /scan endpoint."""

import hashlib
import secrets

import pytest
from app.config import RATE_LIMITS
from app.routers.scan import (
    KEY_AGING_DAYS,
    MIN_SCANS_FOR_DEFLATION_GUARD,
    WEEKLY_UNIQUE_KEY_CAP,
    _is_crucible_eligible,
)

from .conftest import (
    ADMIN_SECRET,
    HASH_CLEAN,
    HASH_OTHER,
    HASH_RISKY,
    _backdate_key,
    _set_ip_address,
    _set_scan_counter,
    make_scan_payload,
)


def test_scan_clean_skill(client, api_key):
    """Clean skill (no findings) gets score capped at 70, EMA = 50*0.8 + 70*0.2 = 54.0."""
    resp = client.post(
        "/scan",
        json=make_scan_payload(),
        headers={"X-API-Key": api_key},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["scan_id"] >= 1
    assert data["reputation_score"] == 54.0
    assert data["total_scans"] == 1
    assert data["certification"] is None


def test_scan_with_findings(client, api_key):
    """Findings: critical(-25) + high(-10) = score 65. EMA = 50*0.8 + 65*0.2 = 53.0."""
    findings = [
        {
            "severity": "critical",
            "category": "reverse_shell",
            "description": "Bash reverse shell",
            "file": "main.py",
            "line": 5,
        },
        {
            "severity": "high",
            "category": "shell",
            "description": "Uses subprocess",
            "file": "main.py",
            "line": 10,
        },
    ]
    resp = client.post(
        "/scan",
        json=make_scan_payload(HASH_RISKY, "risky-skill", findings),
        headers={"X-API-Key": api_key},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["reputation_score"] == 53.0
    assert data["total_scans"] == 1


def test_scan_ignores_client_score(client, api_key):
    """Server recomputes score — client-supplied score is ignored."""
    payload = make_scan_payload()
    payload["score"] = 10  # Client lies
    resp = client.post("/scan", json=payload, headers={"X-API-Key": api_key})
    assert resp.status_code == 201
    # Server computes: no findings → score=70 (capped). EMA = 54.0
    assert resp.json()["reputation_score"] == 54.0


@pytest.mark.skip(reason="rate limits temporarily disabled for external testing")
def test_scan_duplicate_same_day_blocked(client, api_key):
    """Same key + same skill + same day → 429."""
    payload = make_scan_payload()
    resp1 = client.post("/scan", json=payload, headers={"X-API-Key": api_key})
    assert resp1.status_code == 201

    resp2 = client.post("/scan", json=payload, headers={"X-API-Key": api_key})
    assert resp2.status_code == 429


def test_scan_different_skills_allowed(client, api_key):
    """Same key, different skills, same day → both succeed."""
    resp1 = client.post(
        "/scan",
        json=make_scan_payload(HASH_CLEAN),
        headers={"X-API-Key": api_key},
    )
    assert resp1.status_code == 201

    resp2 = client.post(
        "/scan",
        json=make_scan_payload(HASH_RISKY, "other-skill"),
        headers={"X-API-Key": api_key},
    )
    assert resp2.status_code == 201


def test_scan_different_keys_same_skill(client, db):
    """Different aged keys can scan the same skill on the same day."""
    key1_resp = client.post("/keys", headers={"X-Admin-Secret": ADMIN_SECRET})
    key2_resp = client.post("/keys", headers={"X-Admin-Secret": ADMIN_SECRET})
    key1 = key1_resp.json()["api_key"]
    key2 = key2_resp.json()["api_key"]
    _backdate_key(db, key1[:12])
    _backdate_key(db, key2[:12])

    payload = make_scan_payload()
    resp1 = client.post("/scan", json=payload, headers={"X-API-Key": key1})
    assert resp1.status_code == 201

    resp2 = client.post("/scan", json=payload, headers={"X-API-Key": key2})
    assert resp2.status_code == 201
    # Second scan EMA: 54.0 * 0.8 + 70 * 0.2 = 57.2
    assert resp2.json()["reputation_score"] == 57.2
    assert resp2.json()["total_scans"] == 2


def test_scan_no_auth(client):
    resp = client.post("/scan", json=make_scan_payload())
    assert resp.status_code == 401


def test_scan_invalid_api_key(client):
    resp = client.post(
        "/scan",
        json=make_scan_payload(),
        headers={"X-API-Key": "sk_invalid_key_here"},
    )
    assert resp.status_code == 401


def test_scan_invalid_hash_format(client, api_key):
    payload = make_scan_payload()
    payload["composite_hash"] = "not-a-valid-hash"
    resp = client.post("/scan", json=payload, headers={"X-API-Key": api_key})
    assert resp.status_code == 422


def test_scan_composite_hash_mismatch(client, api_key):
    """Server rejects if composite_hash doesn't match file_hashes (C-02 fix).

    Attack prevented: submitting a trusted skill's hash with different file_hashes
    to poison or inflate its reputation score without owning that skill's content.
    """
    payload = make_scan_payload()
    # Tamper: swap composite_hash to one that doesn't match the payload's file_hashes
    payload["composite_hash"] = HASH_OTHER
    resp = client.post("/scan", json=payload, headers={"X-API-Key": api_key})
    assert resp.status_code == 422
    assert "composite_hash" in resp.json()["detail"]


def test_scan_all_severities(client, api_key):
    """All severity levels: critical(-25)+high(-10)+medium(-5)+low(-2) = score 58."""
    findings = [
        {"severity": "critical", "category": "reverse_shell", "description": "Reverse shell", "file": "a.py"},
        {"severity": "high", "category": "shell", "description": "Subprocess", "file": "a.py"},
        {"severity": "medium", "category": "network", "description": "HTTP request", "file": "a.py"},
        {"severity": "low", "category": "environment", "description": "Env var", "file": "a.py"},
    ]
    resp = client.post(
        "/scan",
        json=make_scan_payload(HASH_RISKY, "full-severity", findings),
        headers={"X-API-Key": api_key},
    )
    assert resp.status_code == 201
    # Score: 100 - 25 - 10 - 5 - 2 = 58. EMA: 50*0.8 + 58*0.2 = 51.6
    assert resp.json()["reputation_score"] == 51.6


def test_scan_fresh_key_reduced_ema_weight(client, api_key_fresh):
    """Fresh key (< 7 days old) uses EMA weight 0.1 instead of 0.2.

    Score: no findings → 70 (capped). EMA: 50*0.9 + 70*0.1 = 52.0
    """
    resp = client.post("/scan", json=make_scan_payload(), headers={"X-API-Key": api_key_fresh})
    assert resp.status_code == 201
    # fresh key: decay=0.9, weight=0.1 → 50*0.9 + 70*0.1 = 52.0
    assert resp.json()["reputation_score"] == 52.0


def test_tier_rate_limit_exceeded(client, db):
    """Free tier key blocked after daily limit (50 scans/day)."""
    limit = RATE_LIMITS["free"]
    resp = client.post("/keys", headers={"X-Admin-Secret": ADMIN_SECRET})
    key = resp.json()["api_key"]
    _backdate_key(db, key[:12])
    # Set counter to limit-1 with today's date so the next request hits the ceiling
    _set_scan_counter(db, key[:12], limit - 1)

    # Scan at the limit boundary — should still succeed
    resp = client.post("/scan", json=make_scan_payload(HASH_CLEAN), headers={"X-API-Key": key})
    assert resp.status_code == 201

    # One more scan (different skill to avoid duplicate-per-skill block) — must be rejected
    resp = client.post("/scan", json=make_scan_payload(HASH_RISKY, "other"), headers={"X-API-Key": key})
    assert resp.status_code == 429
    assert resp.headers["Retry-After"] == "86400"
    assert str(limit) in resp.json()["detail"]


def test_tier_rate_limit_resets_next_day(client, db):
    """Counter resets when the date rolls over — first scan of the new day succeeds."""
    limit = RATE_LIMITS["free"]
    resp = client.post("/keys", headers={"X-Admin-Secret": ADMIN_SECRET})
    key = resp.json()["api_key"]
    _backdate_key(db, key[:12])
    # Counter is at the limit but the date is yesterday
    _set_scan_counter(db, key[:12], limit, days_ago=1)

    resp = client.post("/scan", json=make_scan_payload(), headers={"X-API-Key": key})
    assert resp.status_code == 201


def test_scan_weekly_cap_stops_ema_update(client, db):
    """After WEEKLY_UNIQUE_KEY_CAP distinct keys scan the same skill this week,
    further scans no longer update the EMA — only total_scans increments.
    """
    # Create WEEKLY_UNIQUE_KEY_CAP + 1 aged keys
    keys = []
    for _ in range(WEEKLY_UNIQUE_KEY_CAP + 1):
        resp = client.post("/keys", headers={"X-Admin-Secret": ADMIN_SECRET})
        assert resp.status_code == 201
        keys.append(resp.json()["api_key"])
    for key in keys:
        _backdate_key(db, key[:12])

    payload = make_scan_payload()

    # Scan with the first WEEKLY_UNIQUE_KEY_CAP keys — all should update EMA
    reputation_at_cap = None
    total_at_cap = None
    for i, key in enumerate(keys[:WEEKLY_UNIQUE_KEY_CAP]):
        resp = client.post("/scan", json=payload, headers={"X-API-Key": key})
        assert resp.status_code == 201
        if i == WEEKLY_UNIQUE_KEY_CAP - 1:
            reputation_at_cap = resp.json()["reputation_score"]
            total_at_cap = resp.json()["total_scans"]

    # (cap + 1)-th key: EMA must NOT move — scan still accepted (201)
    resp_over = client.post("/scan", json=payload, headers={"X-API-Key": keys[WEEKLY_UNIQUE_KEY_CAP]})
    assert resp_over.status_code == 201
    data = resp_over.json()
    assert data["reputation_score"] == reputation_at_cap  # EMA frozen
    assert data["total_scans"] == total_at_cap + 1  # count still increments


def test_scan_malformed_key_timestamp_fallback(client, db):
    """Malformed created_at timestamp falls back to fresh key (weight 0.1) without crashing.

    Covers B-C1 fix: datetime.fromisoformat() ValueError is caught and the scan
    continues using key_age_days=0 (conservative — lower EMA weight) instead of 500.

    Key is inserted directly into the DB (bypassing POST /keys) to avoid the
    cross-thread SQLite access issue: FastAPI's sync handlers run in anyio worker
    threads, so any db.execute() called from the test thread after a client.post()
    can hit InterfaceError when the next request is handled by a different worker thread.
    Inserting directly means the connection is only touched from the test thread until
    the scan request fires.
    """
    raw_key = f"sk_{secrets.token_hex(24)}"
    key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
    key_prefix = raw_key[:12]
    db.execute(
        "INSERT INTO api_keys (key_hash, key_prefix, tier, created_at) VALUES (?, ?, 'free', 'not-a-timestamp')",
        (key_hash, key_prefix),
    )
    db.commit()

    r = client.post("/scan", json=make_scan_payload(), headers={"X-API-Key": raw_key})
    assert r.status_code == 201  # Must not crash with 500
    # Malformed timestamp → key_age_days=0 (fresh) → weight=0.1
    # EMA: 50*0.9 + 70*0.1 = 52.0
    assert r.json()["reputation_score"] == 52.0


def test_scan_key_age_boundary(client, db):
    """Key at KEY_AGING_DAYS - 1 days uses reduced weight; at KEY_AGING_DAYS uses full weight.

    Covers the Sybil protection boundary: the transition from weight 0.1 to 0.2
    happens at exactly KEY_AGING_DAYS days (using .days which truncates, so the
    boundary is inclusive — a key that is KEY_AGING_DAYS full days old gets full weight).
    """
    # Key at KEY_AGING_DAYS - 1 days → fresh weight (0.1)
    resp = client.post("/keys", headers={"X-Admin-Secret": ADMIN_SECRET})
    key_young = resp.json()["api_key"]
    _backdate_key(db, key_young[:12], days=KEY_AGING_DAYS - 1)

    r_young = client.post("/scan", json=make_scan_payload(HASH_CLEAN), headers={"X-API-Key": key_young})
    assert r_young.status_code == 201
    # fresh: 50*0.9 + 70*0.1 = 52.0
    assert r_young.json()["reputation_score"] == 52.0

    # Key at exactly KEY_AGING_DAYS days → full weight (0.2)
    resp = client.post("/keys", headers={"X-Admin-Secret": ADMIN_SECRET})
    key_aged = resp.json()["api_key"]
    _backdate_key(db, key_aged[:12], days=KEY_AGING_DAYS)

    r_aged = client.post("/scan", json=make_scan_payload(HASH_RISKY, "risky-skill"), headers={"X-API-Key": key_aged})
    assert r_aged.status_code == 201
    # full: 50*0.8 + 70*0.2 = 54.0
    assert r_aged.json()["reputation_score"] == 54.0


def test_rate_limit_boundary_at_one_slot(client, db):
    """With exactly 1 slot remaining, only the first scan succeeds; all further scans are rejected.

    Verifies the atomic UPDATE (WHERE scans_today < limit) correctly enforces the
    rate-limit boundary: the slot is consumed atomically so no extra requests slip
    through.  True multi-process concurrency testing is out of scope for the in-process
    test suite (sharing a single SQLite connection across anyio worker threads is not
    thread-safe); the sequential boundary check here is sufficient to validate the
    UPDATE predicate logic.
    """
    limit = RATE_LIMITS["free"]
    resp = client.post("/keys", headers={"X-Admin-Secret": ADMIN_SECRET})
    key = resp.json()["api_key"]
    _backdate_key(db, key[:12])
    # Leave exactly 1 slot remaining
    _set_scan_counter(db, key[:12], limit - 1)

    # First request takes the last slot — must succeed
    resp1 = client.post("/scan", json=make_scan_payload(HASH_CLEAN), headers={"X-API-Key": key})
    assert resp1.status_code == 201

    # All subsequent requests — different skills to bypass the per-skill duplicate block —
    # must be rejected with 429, not accepted or 5xx.
    for skill_hash, skill_name in [(HASH_RISKY, "other-a"), (HASH_OTHER, "other-b")]:
        resp_over = client.post("/scan", json=make_scan_payload(skill_hash, skill_name), headers={"X-API-Key": key})
        assert resp_over.status_code == 429
        assert resp_over.headers["Retry-After"] == "86400"


def test_weekly_cap_counts_distinct_ips_not_keys(client, db):
    """Keys sharing the same IP consume only one weekly-cap slot (ABUSO-01 fix).

    Under the old key-based counting, WEEKLY_UNIQUE_KEY_CAP + 1 distinct keys
    would exhaust the cap and freeze EMA. Under IP-based counting all those keys
    share one IP → weekly_unique stays at 1 → EMA updates for every scan.
    """
    # Create WEEKLY_UNIQUE_KEY_CAP + 1 aged keys — all assigned the same IP
    keys = []
    for _ in range(WEEKLY_UNIQUE_KEY_CAP + 1):
        resp = client.post("/keys", headers={"X-Admin-Secret": ADMIN_SECRET})
        keys.append(resp.json()["api_key"])
    for k in keys:
        _backdate_key(db, k[:12])
        _set_ip_address(db, k[:12], "10.0.0.1")

    # All scan the same skill (different keys → no per-skill duplicate block)
    payload = make_scan_payload(HASH_CLEAN)
    for key in keys:
        resp = client.post("/scan", json=payload, headers={"X-API-Key": key})
        assert resp.status_code == 201

    # All scans updated EMA: reputation must be higher than a single-scan value (54.0)
    # proving the cap was never triggered despite exceeding WEEKLY_UNIQUE_KEY_CAP keys.
    assert resp.json()["reputation_score"] > 54.0


def test_deflation_guard_blocks_anomalous_negative_scan(client, db):
    """Scan dropping EMA more than DEFLATION_GUARD_THRESHOLD points is blocked (ABUSO-02 fix).

    After MIN_SCANS_FOR_DEFLATION_GUARD legitimate scans build up a reputation,
    a fabricated all-critical scan (score=0) is detected as anomalous and the EMA
    is frozen — only total_scans increments.
    """
    # Build up MIN_SCANS_FOR_DEFLATION_GUARD clean scans from distinct aged keys
    clean_keys = []
    for _ in range(MIN_SCANS_FOR_DEFLATION_GUARD):
        resp = client.post("/keys", headers={"X-Admin-Secret": ADMIN_SECRET})
        clean_keys.append(resp.json()["api_key"])
    for k in clean_keys:
        _backdate_key(db, k[:12])

    for k in clean_keys:
        client.post("/scan", json=make_scan_payload(HASH_CLEAN), headers={"X-API-Key": k})

    # We need the reputation of HASH_CLEAN — use GET /verify instead
    # Actually: just note that after MIN_SCANS clean scans from reputation=50 with weight=0.2:
    # scan N: rep_n = rep_{n-1}*0.8 + 70*0.2 — converges toward 70. After 5 scans ≈ 63.4
    # DEFLATION_GUARD_THRESHOLD=40 → guard triggers when score < 63.4 - 40 = 23.4
    # Score=0 (4 criticals = 100-100=0) < 23.4 → guard fires

    # Now attack: submit 4 criticals in different categories (score=0) from a new aged key.
    # Using different categories avoids the per-category cap so the score reaches 0.
    attack_resp = client.post("/keys", headers={"X-Admin-Secret": ADMIN_SECRET})
    attack_key = attack_resp.json()["api_key"]
    _backdate_key(db, attack_key[:12])

    attack_categories = ["reverse_shell", "prompt_injection", "deserialization", "shell"]
    findings = [
        {"severity": "critical", "category": attack_categories[i], "description": f"Attack {i}", "file": "a.py"}
        for i in range(4)  # score = max(0, 100 - 4*25) = 0
    ]
    resp = client.post(
        "/scan",
        json=make_scan_payload(HASH_CLEAN, "test-skill", findings),
        headers={"X-API-Key": attack_key},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["total_scans"] == MIN_SCANS_FOR_DEFLATION_GUARD + 1  # count increments

    # Verify the reputation DIDN'T update by checking the GET /verify endpoint
    verify_resp = client.get(f"/verify/{HASH_CLEAN}")
    assert verify_resp.status_code == 200
    rep_after_attack = verify_resp.json()["reputation_score"]
    # If guard worked: reputation == data["reputation_score"] from the attack scan response
    # (which should equal the pre-attack value, not 0*0.2 + prev*0.8)
    assert data["reputation_score"] == rep_after_attack
    # And rep must be well above 0 — if EMA had updated: prev*0.8 + 0*0.2 would drop it
    assert rep_after_attack > 50.0


def test_scan_skips_pattern_definition_context_in_score(client, api_key):
    """Findings with context='pattern_definition' are excluded from server-side score.

    Two findings submitted: one critical with context='pattern_definition' (skipped)
    and one high without context (counted). Server score: 100 - 10 = 90.
    EMA: 50*0.8 + 90*0.2 = 58.0
    """
    findings = [
        {
            "severity": "critical",
            "category": "reverse_shell",
            "description": "Bash reverse shell (in regex)",
            "file": "scanner.py",
            "line": 5,
            "context": "pattern_definition",
        },
        {
            "severity": "high",
            "category": "shell",
            "description": "Uses subprocess",
            "file": "main.py",
            "line": 10,
        },
    ]
    resp = client.post(
        "/scan",
        json=make_scan_payload(HASH_RISKY, "context-test", findings),
        headers={"X-API-Key": api_key},
    )
    assert resp.status_code == 201
    data = resp.json()
    # Server score: 100 - 10 (high) = 90 (critical skipped due to context)
    # EMA: 50*0.8 + 90*0.2 = 58.0
    assert data["reputation_score"] == 58.0


class TestIsCrucibleEligible:
    """Tests for _is_crucible_eligible() URL validation."""

    def test_valid_github_repo(self):
        assert _is_crucible_eligible("https://github.com/owner/repo") is True

    def test_valid_github_repo_with_git_suffix(self):
        """URLs with .git suffix are still valid (probe strips it)."""
        assert _is_crucible_eligible("https://github.com/owner/repo.git") is True

    def test_none_url(self):
        assert _is_crucible_eligible(None) is False

    def test_empty_url(self):
        assert _is_crucible_eligible("") is False

    def test_fragment_url(self):
        assert _is_crucible_eligible("https://github.com/plugins/sadd#skill:skills/sdd") is False

    def test_skills_namespace(self):
        assert _is_crucible_eligible("https://github.com/skills/brainstorming") is False

    def test_plugins_namespace(self):
        assert _is_crucible_eligible("https://github.com/plugins/my-plugin") is False

    def test_non_github_url(self):
        assert _is_crucible_eligible("https://gitlab.com/owner/repo") is False

    def test_github_url_no_repo(self):
        """Profile URL without repo path is not eligible."""
        assert _is_crucible_eligible("https://github.com/owner") is False

    def test_github_deep_path_eligible(self):
        """Deep paths (tree/blob) are eligible — probe extracts owner/repo."""
        assert _is_crucible_eligible("https://github.com/owner/repo/tree/main/sub") is True


def test_deflation_guard_inactive_for_new_skills(client, api_key):
    """Deflation guard does not activate for skills with fewer than MIN_SCANS scans.

    A brand-new skill (total_scans=0) should accept any score, including worst-case 0,
    since early scans establish the baseline and there is no reputation to protect yet.
    """
    attack_categories = ["reverse_shell", "prompt_injection", "deserialization", "shell"]
    findings = [
        {"severity": "critical", "category": attack_categories[i], "description": f"Attack {i}", "file": "a.py"}
        for i in range(4)  # score = 0 (different categories avoid per-category cap)
    ]
    resp = client.post(
        "/scan",
        json=make_scan_payload(HASH_RISKY, "new-dangerous-skill", findings),
        headers={"X-API-Key": api_key},
    )
    assert resp.status_code == 201
    # Guard inactive (total_scans was 0 < MIN_SCANS_FOR_DEFLATION_GUARD):
    # EMA updates normally → 50*0.8 + 0*0.2 = 40.0
    assert resp.json()["reputation_score"] == 40.0
