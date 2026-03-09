"""Crucible callback endpoint — receives deep behavioral analysis from skvil-crucible.

Auth: crucible sends X-Crucible-Signature header with HMAC-SHA256 of the request body,
keyed with the shared CRUCIBLE_SECRET. Uses hmac.compare_digest to avoid timing leaks.

Flow:
  1. Verify HMAC signature
  2. Look up scan by scan_id (Crucible recomputes its own hash)
  3. Persist behavioral findings → crucible_findings
  4. Update scans.crucible_status + crucible_score
  5. If certified → upsert active certification (level V1 = crucible certified)
  6. Update skill EMA with higher crucible weight (0.4)
"""

import hashlib
import hmac
import logging
import sqlite3

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status

from .. import config
from ..clients import discord
from ..database import get_db, verify_cache
from ..models import CrucibleCallback, CrucibleCallbackResponse

router = APIRouter(prefix="/crucible", tags=["crucible"])
logger = logging.getLogger("skvil.crucible.callback")

# Crucible results carry more weight than regular client scans — the sandbox
# observes real runtime behavior which is harder to fake than static analysis.
CRUCIBLE_EMA_WEIGHT = 0.4
CRUCIBLE_EMA_DECAY = 1.0 - CRUCIBLE_EMA_WEIGHT

# Certification level granted when crucible marks a skill as certified.
CRUCIBLE_CERT_LEVEL = "V1"


async def _require_signature(request: Request) -> None:
    """Dependency: verify HMAC-SHA256 signature sent by Crucible in X-Crucible-Signature header."""
    if not config.CRUCIBLE_SECRET:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Crucible integration not configured",
        )
    sig_header = request.headers.get("X-Crucible-Signature", "")
    if not sig_header.startswith("sha256="):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid crucible signature",
        )
    received_sig = sig_header[7:]
    body = await request.body()
    expected_sig = hmac.new(config.CRUCIBLE_SECRET.encode(), body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(received_sig, expected_sig):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid crucible signature",
        )


@router.post("/callback", response_model=CrucibleCallbackResponse)
def crucible_callback(
    body: CrucibleCallback,
    background_tasks: BackgroundTasks,
    db: sqlite3.Connection = Depends(get_db),
    _: None = Depends(_require_signature),
):
    """Receive and persist deep analysis results from skvil-crucible."""

    # 1a. Pipeline error — composite_hash is null when crucible couldn't complete analysis.
    #     Look up scan by ID only, mark as error, and ack without updating EMA/certs.
    if body.composite_hash is None:
        scan_row = db.execute("SELECT id FROM scans WHERE id = ?", (body.scan_id,)).fetchone()
        if not scan_row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="scan_id not found")
        try:
            db.execute("UPDATE scans SET crucible_status = 'error' WHERE id = ?", (body.scan_id,))
            db.commit()
        except sqlite3.Error as e:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Internal server error",
            ) from e
        logger.warning("crucible pipeline error for scan_id=%s — marked as error", body.scan_id)
        return CrucibleCallbackResponse(accepted=True, scan_id=body.scan_id)

    # 1b. Normal flow — look up scan by scan_id only.
    #     The Crucible recomputes composite_hash from its own repo clone, so it
    #     legitimately differs from our client-side hash. We store the Crucible's
    #     hash as the authoritative post-analysis fingerprint but don't gate on it.
    #     Replay attacks are mitigated by the HMAC signature (verified above).
    scan = db.execute(
        "SELECT id, skill_id, crucible_status FROM scans WHERE id = ?",
        (body.scan_id,),
    ).fetchone()

    if not scan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="scan_id not found",
        )

    if scan["crucible_status"] in ("done", "error"):
        # Idempotent: crucible may retry on network errors — just ack.
        # Also reject re-processing of errored scans to prevent late forgery.
        logger.info("crucible callback skipped for scan_id=%s — already %s", body.scan_id, scan["crucible_status"])
        return CrucibleCallbackResponse(accepted=True, scan_id=body.scan_id)

    skill_id = scan["skill_id"]

    # Look up canonical hash once — used for certification (step 5) and cache invalidation.
    canonical_hash = db.execute("SELECT composite_hash FROM skills WHERE id = ?", (skill_id,)).fetchone()[
        "composite_hash"
    ]

    try:
        db.execute("BEGIN IMMEDIATE")

        # 2. Update scan with crucible result
        db.execute(
            "UPDATE scans SET crucible_status = 'done', crucible_score = ?, crucible_verdict = ? WHERE id = ?",
            (body.crucible_score, body.status, body.scan_id),
        )

        # 3. Persist behavioral findings
        if body.behavioral_findings:
            db.executemany(
                """INSERT INTO crucible_findings
                       (scan_id, composite_hash, syscall, target, severity, description)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                [
                    (
                        body.scan_id,
                        body.composite_hash,
                        f.syscall,
                        f.target,
                        f.severity,
                        f.description,
                    )
                    for f in body.behavioral_findings
                ],
            )

        # 4. Update skill EMA with crucible_score (higher weight = more authoritative)
        db.execute(
            """UPDATE skills SET
                   reputation_score = reputation_score * ? + ? * ?,
                   total_scans = total_scans + 1
               WHERE id = ?""",
            (CRUCIBLE_EMA_DECAY, body.crucible_score, CRUCIBLE_EMA_WEIGHT, skill_id),
        )

        # 5. Grant certification if crucible says so.
        #    Use the skill's canonical composite_hash (from skills table) — NOT the
        #    Crucible's recomputed hash — so /verify/{hash} works with client-submitted hashes.
        if body.certified:
            # Revoke any existing active certs first so there's only one active entry
            db.execute(
                "UPDATE certifications SET status = 'revoked' WHERE composite_hash = ? AND status = 'active'",
                (canonical_hash,),
            )
            db.execute(
                """INSERT INTO certifications (composite_hash, level, status, notes)
                   VALUES (?, ?, 'active', 'Certified by skvil-crucible sandbox analysis')""",
                (canonical_hash, CRUCIBLE_CERT_LEVEL),
            )
            logger.info(
                "crucible granted %s certification for hash=%s score=%.1f",
                CRUCIBLE_CERT_LEVEL,
                canonical_hash,
                body.crucible_score,
            )

        db.commit()

    except sqlite3.Error as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        ) from e

    verify_cache.delete(canonical_hash)

    logger.info(
        "crucible callback processed scan_id=%s status=%s score=%.1f certified=%s findings=%d",
        body.scan_id,
        body.status,
        body.crucible_score,
        body.certified,
        len(body.behavioral_findings),
    )

    background_tasks.add_task(
        discord.notify_crucible_result, body.scan_id, body.status, body.crucible_score, body.certified
    )
    return CrucibleCallbackResponse(accepted=True, scan_id=body.scan_id)
