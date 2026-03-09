"""Scan submission endpoint — receives client scan results, persists them, returns reputation."""

import hashlib
import json
import logging
import re
import sqlite3
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status

from ..clients import crucible, discord
from ..database import get_db, stats_cache, verify_cache
from ..middleware.auth import get_api_key
from ..models import ScanResponse, ScanSubmission

router = APIRouter(prefix="/scan", tags=["scan"])
logger = logging.getLogger("skvil-kedavra.scan")

EMA_WEIGHT = 0.2  # Full EMA contribution weight for aged keys
EMA_WEIGHT_FRESH = 0.1  # Reduced weight for keys younger than KEY_AGING_DAYS

# Sybil protection constants
KEY_AGING_DAYS = 7  # Keys must be this many days old for full EMA weight
WEEKLY_UNIQUE_KEY_CAP = 10  # Max distinct source IPs that update EMA per skill per 7-day window

# Deflation guard — protects established skills from fabricated negative scans.
# An attacker who obtains a skill's file_hashes can submit scans with invented critical
# findings to tank its EMA. Guard: if a scan's server-computed score is more than
# DEFLATION_GUARD_THRESHOLD points below the current reputation AND the skill already
# has MIN_SCANS_FOR_DEFLATION_GUARD scans, the EMA is frozen (scan is still recorded).
MIN_SCANS_FOR_DEFLATION_GUARD = 5
DEFLATION_GUARD_THRESHOLD = 40

# Severity deductions mirroring the client formatter — used for server-side score verification
_SEVERITY_DEDUCTIONS = {"critical": 25, "high": 10, "medium": 5, "low": 2}

# Per-category deduction caps — mirrors client formatter.CATEGORY_MAX_DEDUCTION
_CATEGORY_MAX_DEDUCTION = {
    "network": 10,
    "credentials": 15,
    "shell": 25,
    "file_access": 20,
    "obfuscation": 15,
    "deserialization": 25,
    "native_code": 15,
    "reverse_shell": 50,
    "prompt_injection": 50,
    "environment": 10,
    "metadata": 25,
}
_DEFAULT_CATEGORY_CAP = 25

# Crucible eligibility — only forward scans whose skill_url points to a real
# public GitHub repo.  Fabricated namespaces (github.com/skills/*, github.com/
# plugins/*) and fragment URLs (#skill:...) are never valid Crucible targets.
_GITHUB_REPO_RE = re.compile(r"^https://github\.com/([^/]+)/[^/#]+")
_FAKE_NAMESPACES = frozenset({"skills", "plugins"})


def _is_crucible_eligible(skill_url: Optional[str]) -> bool:
    """Return True only if *skill_url* looks like a real public GitHub repo."""
    if not skill_url:
        return False
    if "#" in skill_url:
        return False
    m = _GITHUB_REPO_RE.match(skill_url)
    if not m:
        return False
    return m.group(1) not in _FAKE_NAMESPACES


def _recompute_composite_hash(file_hashes: dict) -> str:
    """Recompute composite hash server-side to verify client submission integrity.

    Mirrors the client hasher.composite_hash() algorithm exactly:
    sorted paths, 'path:hash\\n' format, SHA-256.
    Prevents reputation attacks where an attacker submits an arbitrary composite_hash
    decoupled from the actual file contents (e.g. to poison a trusted skill's reputation).
    """
    sha256 = hashlib.sha256()
    for path in sorted(file_hashes.keys()):
        sha256.update(f"{path}:{file_hashes[path]}\n".encode())
    return f"sha256:{sha256.hexdigest()}"


def _compute_score(findings: list) -> int:
    """Recompute score server-side from findings to prevent gaming.

    Mirrors client formatter.compute_score() with per-category caps.
    """
    score = 100
    category_totals = {}

    for f in findings:
        if getattr(f, "context", None) == "pattern_definition":
            continue
        deduction = _SEVERITY_DEDUCTIONS.get(f.severity.value, 0)
        category = f.category.value
        cap = _CATEGORY_MAX_DEDUCTION.get(category, _DEFAULT_CATEGORY_CAP)
        current = category_totals.get(category, 0)
        if current >= cap:
            continue
        deduction = min(deduction, cap - current)
        category_totals[category] = current + deduction
        score -= deduction

    score = max(0, score)
    if not findings:
        score = min(score, 70)  # no-findings cap matches client
    return score


def _compute_risk_level(score: int) -> str:
    """Derive risk_level from score — mirrors client formatter.risk_level()."""
    if score >= 80:
        return "safe"
    if score >= 50:
        return "caution"
    return "danger"


@router.post("", status_code=status.HTTP_201_CREATED, response_model=ScanResponse)
def submit_scan(
    body: ScanSubmission,
    background_tasks: BackgroundTasks,
    api_key: dict = Depends(get_api_key),
    db: sqlite3.Connection = Depends(get_db),
):
    # Verify composite_hash matches file_hashes before any DB work.
    # Prevents reputation poisoning: an attacker submitting a trusted skill's hash
    # with arbitrary findings to tank or inflate its reputation score.
    computed_hash = _recompute_composite_hash(body.file_hashes)
    if computed_hash != body.composite_hash:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="composite_hash does not match file_hashes",
        )

    try:
        # Use BEGIN IMMEDIATE to acquire write lock upfront
        db.execute("BEGIN IMMEDIATE")

        # 1. Upsert skill (store skill_url, provider, agent for crucible/admin)
        db.execute(
            """INSERT INTO skills
                   (composite_hash, name, file_count, file_hashes, frontmatter, skill_url, provider, agent)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(composite_hash) DO UPDATE SET
                   file_count = excluded.file_count,
                   file_hashes = excluded.file_hashes,
                   frontmatter = excluded.frontmatter,
                   skill_url = COALESCE(excluded.skill_url, skills.skill_url),
                   provider = COALESCE(excluded.provider, skills.provider),
                   agent = COALESCE(excluded.agent, skills.agent),
                   updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')""",
            (
                body.composite_hash,
                body.name,
                body.file_count,
                json.dumps(body.file_hashes),
                json.dumps(body.frontmatter),
                body.skill_url,
                body.provider,
                body.agent,
            ),
        )

        # 2. Get skill id
        row = db.execute(
            "SELECT id FROM skills WHERE composite_hash = ?",
            (body.composite_hash,),
        ).fetchone()
        if row is None:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Internal server error",
            )
        skill_id = row["id"]

        # 3. Anti-gaming: TEMPORARILY DISABLED for external testing.
        # dup = db.execute(
        #     """SELECT 1 FROM scans
        #        WHERE skill_id = ? AND api_key_id = ? AND date(created_at) = date('now')
        #        LIMIT 1""",
        #     (skill_id, api_key["id"]),
        # ).fetchone()
        # if dup:
        #     db.rollback()
        #     raise HTTPException(
        #         status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        #         detail="Already scanned this skill today with this key",
        #     )

        # 4. Sybil protection: key aging + weekly unique-key cap

        # 4a. Key aging — fresh keys get reduced EMA weight to slow Sybil inflation.
        # An attacker registering many new keys must wait KEY_AGING_DAYS before each
        # key has full influence, doubling the time-cost of a Sybil campaign.
        key_row = db.execute(
            "SELECT created_at FROM api_keys WHERE id = ?",
            (api_key["id"],),
        ).fetchone()
        key_created_str = key_row["created_at"]
        # SQLite stores timestamps in two formats depending on the function used:
        #   strftime('%Y-%m-%dT%H:%M:%SZ', 'now') → '2026-02-19T10:30:00Z'  (API key DEFAULT)
        #   datetime('now', ...)                   → '2026-02-11 10:30:00'   (backdated/migrated)
        # Normalize to offset-aware UTC for both.
        try:
            key_created_str = key_created_str.replace(" ", "T")
            if key_created_str.endswith("Z"):
                key_created_str = key_created_str[:-1] + "+00:00"
            key_created = datetime.fromisoformat(key_created_str)
            if key_created.tzinfo is None:
                key_created = key_created.replace(tzinfo=timezone.utc)
            key_age_days = (datetime.now(timezone.utc) - key_created).days
        except ValueError:
            # Malformed timestamp: treat conservatively as a fresh key (reduced EMA weight).
            # Prevents a corrupted DB entry from causing a 500 or bypassing Sybil protection.
            logger.warning("malformed created_at for key_id=%s, falling back to fresh weight", api_key["id"])
            key_age_days = 0
        ema_weight = EMA_WEIGHT if key_age_days >= KEY_AGING_DAYS else EMA_WEIGHT_FRESH
        ema_decay = 1.0 - ema_weight

        # 4b. Weekly unique-IP cap — tracks distinct source IPs (not keys) to prevent
        # Sybil inflation via VPN: an attacker registering many keys across different IPs
        # still consumes one cap slot per IP, raising the cost significantly.
        # Keys with no IP (admin-created) fall back to their api_key_id as the identifier.
        weekly_unique = db.execute(
            """SELECT COUNT(DISTINCT COALESCE(k.ip_address, cast(s.api_key_id as text)))
               FROM scans s
               LEFT JOIN api_keys k ON s.api_key_id = k.id
               WHERE s.skill_id = ? AND s.created_at >= date('now', '-7 days')""",
            (skill_id,),
        ).fetchone()[0]
        update_ema = weekly_unique < WEEKLY_UNIQUE_KEY_CAP

        # 4c. Read current skill stats for deflation guard (step 5b)
        skill_row = db.execute(
            "SELECT reputation_score, total_scans FROM skills WHERE id = ?",
            (skill_id,),
        ).fetchone()
        current_reputation = skill_row["reputation_score"]
        current_total = skill_row["total_scans"]

        # 5. Recompute score server-side from findings
        verified_score = _compute_score(body.findings)

        # 5a. Check certification early — needed to decide crucible_status at insert time
        #     and to suppress re-submission of already-certified skills.
        cert_row = db.execute(
            """SELECT level FROM certifications
               WHERE composite_hash = ? AND status = 'active'
               AND (expires_at IS NULL OR expires_at >= strftime('%Y-%m-%d', 'now'))
               ORDER BY certified_at DESC LIMIT 1""",
            (body.composite_hash,),
        ).fetchone()
        certification = cert_row["level"] if cert_row else None

        # Determine crucible forwarding before INSERT so crucible_status is accurate.
        # Forward when: URL provided and not yet certified. No score threshold — security
        # tools and other legitimate skills can score low due to false positives, and the
        # Crucible's behavioral sandbox is precisely what distinguishes them from real threats.
        will_forward_to_crucible = bool(_is_crucible_eligible(body.skill_url) and certification is None)

        # 5b. Deflation guard — for established skills, block anomalous negative scans
        # that drop the score more than DEFLATION_GUARD_THRESHOLD below current reputation.
        # This raises the cost of fabricated-findings attacks: an attacker needs many
        # moderate-score scans (each within threshold) rather than a single critical-only dump.
        if (
            update_ema
            and current_total >= MIN_SCANS_FOR_DEFLATION_GUARD
            and verified_score < current_reputation - DEFLATION_GUARD_THRESHOLD
        ):
            logger.warning(
                "deflation guard: score=%d reputation=%.1f key_id=%s skill_id=%s",
                verified_score,
                current_reputation,
                api_key["id"],
                skill_id,
            )
            update_ema = False

        # 6. Insert scan (use server-computed score and risk_level)
        verified_risk_level = _compute_risk_level(verified_score)
        initial_crucible_status = "pending" if will_forward_to_crucible else "skipped"
        cursor = db.execute(
            """INSERT INTO scans (skill_id, api_key_id, score, risk_level, finding_count, crucible_status)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (skill_id, api_key["id"], verified_score, verified_risk_level, len(body.findings), initial_crucible_status),
        )
        scan_id = cursor.lastrowid

        # 7. Insert findings — only for EMA-contributing scans to prevent storage attacks.
        # When the weekly unique-key cap is reached, the scan is recorded but findings
        # are not stored since they have no effect on reputation.
        if body.findings and update_ema:
            db.executemany(
                """INSERT INTO findings (scan_id, severity, category, description, file, line, context)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                [
                    (
                        scan_id,
                        f.severity.value,
                        f.category.value,
                        f.description,
                        f.file,
                        f.line,
                        f.context,
                    )
                    for f in body.findings
                ],
            )

        # 8. Update reputation (EMA) — skipped if weekly unique-key cap reached
        if update_ema:
            db.execute(
                """UPDATE skills SET
                       total_scans = total_scans + 1,
                       reputation_score = reputation_score * ? + ? * ?
                   WHERE id = ?""",
                (ema_decay, verified_score, ema_weight, skill_id),
            )
        else:
            # Cap reached: count the scan but don't move EMA
            db.execute(
                "UPDATE skills SET total_scans = total_scans + 1 WHERE id = ?",
                (skill_id,),
            )

        # 9. Read back updated reputation values
        updated = db.execute(
            "SELECT total_scans, reputation_score FROM skills WHERE id = ?",
            (skill_id,),
        ).fetchone()
        new_total = updated["total_scans"]
        new_reputation = updated["reputation_score"]

        # 10. Commit
        db.commit()

    except HTTPException:
        raise
    except sqlite3.Error as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        ) from e

    # 11. Invalidate read caches so next /verify and /stats see fresh data
    verify_cache.delete(body.composite_hash)
    stats_cache.clear()

    # 12. Notify Discord (fire-and-forget)
    background_tasks.add_task(
        discord.notify_new_scan,
        scan_id,
        body.name,
        body.composite_hash,
        verified_score,
        verified_risk_level,
        body.skill_url,
    )

    # 12. Forward to crucible for deep behavioral analysis (fire-and-forget).
    # crucible_status was set to 'pending' in the INSERT when this condition was evaluated.
    if will_forward_to_crucible:
        background_tasks.add_task(
            crucible.submit,
            scan_id,
            body.skill_url,
            body.composite_hash,
            body.file_hashes,
            body.agent,
        )

    return ScanResponse(
        scan_id=scan_id,
        reputation_score=round(new_reputation, 2),
        total_scans=new_total,
        certification=certification,
    )
