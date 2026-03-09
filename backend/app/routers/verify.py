"""Verify endpoint — look up a skill's reputation and certification by hash."""

import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, Path

from ..database import get_db, verify_cache
from ..models import CrucibleVerifyData, VerifyResponse

router = APIRouter(prefix="/verify", tags=["verify"])

HASH_PATTERN = r"^sha256:[a-f0-9]{64}$"


@router.get(
    "/{composite_hash}",
    response_model=VerifyResponse,
)
def verify_hash(
    composite_hash: Annotated[str, Path(pattern=HASH_PATTERN)],
    db: sqlite3.Connection = Depends(get_db),
):
    cached = verify_cache.get(composite_hash)
    if cached is not None:
        return cached

    # 1. Look up skill
    skill = db.execute(
        "SELECT id, total_scans, reputation_score FROM skills WHERE composite_hash = ?",
        (composite_hash,),
    ).fetchone()

    if not skill:
        return VerifyResponse(known=False)

    skill_id = skill["id"]

    # 2. Check certification (exclude expired; >= so cert is valid through the full expiry date)
    cert = db.execute(
        """SELECT level FROM certifications
           WHERE composite_hash = ? AND status = 'active'
           AND (expires_at IS NULL OR expires_at >= strftime('%Y-%m-%d', 'now'))
           ORDER BY certified_at DESC LIMIT 1""",
        (composite_hash,),
    ).fetchone()

    # 3. Build risk summary from latest scan
    risk_summary = None
    last_scan = db.execute(
        "SELECT id, score, risk_level FROM scans WHERE skill_id = ? ORDER BY created_at DESC LIMIT 1",
        (skill_id,),
    ).fetchone()

    if last_scan:
        # Count findings by severity in the latest scan
        severity_rows = db.execute(
            "SELECT severity, COUNT(*) as cnt FROM findings WHERE scan_id = ? GROUP BY severity",
            (last_scan["id"],),
        ).fetchall()

        risk_summary = {
            "last_score": last_scan["score"],
            "last_risk_level": last_scan["risk_level"],
            "findings_by_severity": {r["severity"]: r["cnt"] for r in severity_rows},
        }

    # 4. Check for admin-confirmed malicious reports
    confirmed = db.execute(
        """SELECT 1 FROM reports
           WHERE skill_id = ? AND status = 'confirmed'
           LIMIT 1""",
        (skill_id,),
    ).fetchone()

    # 5. Crucible analysis data — most recent completed scan
    crucible_data = None
    crucible_scan = db.execute(
        """SELECT id, crucible_score, crucible_verdict, created_at
           FROM scans
           WHERE skill_id = ? AND crucible_status = 'done'
           ORDER BY created_at DESC LIMIT 1""",
        (skill_id,),
    ).fetchone()
    if crucible_scan:
        behavioral = db.execute(
            """SELECT syscall, target, severity, description
               FROM crucible_findings WHERE scan_id = ?
               ORDER BY severity DESC""",
            (crucible_scan["id"],),
        ).fetchall()
        crucible_data = CrucibleVerifyData(
            status=crucible_scan["crucible_verdict"] or "clean",
            score=crucible_scan["crucible_score"],
            certified=cert is not None,
            behavioral_findings=[dict(f) for f in behavioral],
            analyzed_at=crucible_scan["created_at"],
        )

    response = VerifyResponse(
        known=True,
        reputation_score=round(skill["reputation_score"], 2),
        total_scans=skill["total_scans"],
        certification=cert["level"] if cert else None,
        risk_summary=risk_summary,
        confirmed_malicious=confirmed is not None,
        crucible=crucible_data,
    )
    verify_cache.set(composite_hash, response)
    return response
