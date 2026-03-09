"""Admin endpoints — report management, certification workflow, and panel data."""

import json
import logging
import sqlite3
from pathlib import Path as FilePath
from typing import Annotated, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Path, Query, Request, status
from pydantic import BaseModel

from .. import config
from ..clients import crucible as crucible_client
from ..database import get_db, stats_cache, verify_cache
from ..middleware.auth import require_admin
from ..models import (
    AdminKeyRow,
    AdminScanRow,
    AdminSkillRow,
    CertificationDetail,
    CertifyRequest,
    CertLevel,
    CertStatus,
    MaintenanceStatus,
    ReportDetail,
    ReportStatus,
    ReportStatusUpdate,
)

MAINTENANCE_FLAG = FilePath("/app/data/.maintenance")

_sec_logger = logging.getLogger("skvil-kedavra.security")


def _sec_event(event: str, **kwargs) -> None:
    _sec_logger.warning(json.dumps({"event": event, **kwargs}))


def _req_ip(request: Optional[Request]) -> str:
    """Extract IP, trusting X-Real-IP only when TCP connection comes from localhost."""
    if not request or not request.client:
        return "unknown"
    peer = request.client.host
    if peer in ("127.0.0.1", "::1"):
        return request.headers.get("X-Real-IP") or peer
    return peer


router = APIRouter(prefix="/admin", tags=["admin"])


def _row_to_report(row) -> ReportDetail:
    return ReportDetail(
        id=row["id"],
        skill_name=row["skill_name"],
        skill_composite_hash=row["skill_composite_hash"],
        reason=row["reason"],
        details=row["details"],
        status=ReportStatus(row["status"]),
        created_at=row["created_at"],
        reviewed_at=row["reviewed_at"],
    )


@router.get("/reports", response_model=list[ReportDetail])
def list_reports(
    status: Optional[ReportStatus] = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _admin: None = Depends(require_admin),
    db: sqlite3.Connection = Depends(get_db),
):
    """List all reports. Filter by ?status=pending|reviewed|confirmed|dismissed."""
    rows = db.execute(
        """SELECT r.id, s.name AS skill_name, s.composite_hash AS skill_composite_hash,
                  r.reason, r.details, r.status, r.created_at, r.reviewed_at
           FROM reports r
           JOIN skills s ON s.id = r.skill_id
           WHERE (? IS NULL OR r.status = ?)
             AND s.name NOT LIKE 'smoke-%'
             AND r.reason NOT LIKE '%smoke test%'
           ORDER BY r.created_at DESC
           LIMIT ? OFFSET ?""",
        (status.value if status else None, status.value if status else None, limit, offset),
    ).fetchall()
    return [_row_to_report(r) for r in rows]


@router.patch("/reports/{report_id}", response_model=ReportDetail)
def update_report(
    report_id: int,
    body: ReportStatusUpdate,
    _admin: None = Depends(require_admin),
    db: sqlite3.Connection = Depends(get_db),
):
    """Update a report's status. Sets reviewed_at automatically."""
    row = db.execute("SELECT id FROM reports WHERE id = ?", (report_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")

    db.execute(
        """UPDATE reports
           SET status = ?, reviewed_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
           WHERE id = ?""",
        (body.status.value, report_id),
    )
    db.commit()

    updated = db.execute(
        """SELECT r.id, s.name AS skill_name, s.composite_hash AS skill_composite_hash,
                  r.reason, r.details, r.status, r.created_at, r.reviewed_at
           FROM reports r
           JOIN skills s ON s.id = r.skill_id
           WHERE r.id = ?""",
        (report_id,),
    ).fetchone()
    if updated:
        verify_cache.delete(updated["skill_composite_hash"])
    return _row_to_report(updated)


HASH_PATTERN = r"^sha256:[a-f0-9]{64}$"


def _row_to_cert(row) -> CertificationDetail:
    return CertificationDetail(
        composite_hash=row["composite_hash"],
        level=CertLevel(row["level"]),
        status=CertStatus(row["status"]),
        certified_at=row["certified_at"],
        expires_at=row["expires_at"],
        notes=row["notes"],
    )


@router.post("/certify", response_model=CertificationDetail, status_code=status.HTTP_201_CREATED)
def assign_certification(
    body: CertifyRequest,
    _admin: None = Depends(require_admin),
    db: sqlite3.Connection = Depends(get_db),
):
    """Assign a certification level to a skill. Skill must have been scanned first.
    Revokes any existing active certification for the same hash before inserting the new one.
    """
    skill = db.execute("SELECT id FROM skills WHERE composite_hash = ?", (body.composite_hash,)).fetchone()
    if not skill:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Skill not found")

    # Revoke any existing active cert for this hash
    db.execute(
        "UPDATE certifications SET status = 'revoked' WHERE composite_hash = ? AND status = 'active'",
        (body.composite_hash,),
    )

    db.execute(
        """INSERT INTO certifications (composite_hash, level, status, expires_at, notes)
           VALUES (?, ?, 'active', ?, ?)""",
        (body.composite_hash, body.level.value, body.expires_at, body.notes),
    )
    db.commit()
    verify_cache.delete(body.composite_hash)

    row = db.execute(
        """SELECT composite_hash, level, status, certified_at, expires_at, notes
           FROM certifications
           WHERE composite_hash = ? AND status = 'active'
           ORDER BY certified_at DESC LIMIT 1""",
        (body.composite_hash,),
    ).fetchone()
    return _row_to_cert(row)


@router.delete(
    "/certify/{composite_hash}",
    response_model=CertificationDetail,
)
def revoke_certification(
    composite_hash: Annotated[str, Path(pattern=HASH_PATTERN)],
    _admin: None = Depends(require_admin),
    db: sqlite3.Connection = Depends(get_db),
):
    """Revoke the active certification for a skill. Returns 404 if none is active."""
    row = db.execute(
        """SELECT id, composite_hash, level, status, certified_at, expires_at, notes
           FROM certifications
           WHERE composite_hash = ? AND status = 'active'
           ORDER BY certified_at DESC LIMIT 1""",
        (composite_hash,),
    ).fetchone()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No active certification found for this skill",
        )

    db.execute("UPDATE certifications SET status = 'revoked' WHERE id = ?", (row["id"],))
    db.commit()
    verify_cache.delete(composite_hash)

    revoked = db.execute(
        "SELECT composite_hash, level, status, certified_at, expires_at, notes FROM certifications WHERE id = ?",
        (row["id"],),
    ).fetchone()
    return _row_to_cert(revoked)


# ── Panel data endpoints ──────────────────────────────────────────────────────


@router.get("/skills", response_model=list[AdminSkillRow])
def list_skills(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    has_url: Optional[bool] = Query(default=None),
    _admin: None = Depends(require_admin),
    db: sqlite3.Connection = Depends(get_db),
):
    """List all skills with reputation, scan count, active certification, and crucible status."""
    url_clause = ""
    if has_url is True:
        url_clause = "AND s.skill_url IS NOT NULL"
    elif has_url is False:
        url_clause = "AND s.skill_url IS NULL"

    rows = db.execute(
        f"""SELECT s.id, s.name, s.composite_hash, s.reputation_score, s.total_scans,
                  s.file_count, s.skill_url, s.provider, s.agent,
                  s.created_at, s.updated_at,
                  c.level AS certification,
                  latest.crucible_status, latest.crucible_verdict
           FROM skills s
           LEFT JOIN certifications c
               ON c.composite_hash = s.composite_hash AND c.status = 'active'
           LEFT JOIN (
               SELECT skill_id,
                      crucible_status,
                      crucible_verdict,
                      ROW_NUMBER() OVER (PARTITION BY skill_id ORDER BY created_at DESC) AS rn
               FROM scans
               WHERE crucible_status != 'skipped'
           ) latest ON latest.skill_id = s.id AND latest.rn = 1
           WHERE s.name NOT LIKE 'smoke-%'
           {url_clause}
           ORDER BY s.updated_at DESC
           LIMIT ? OFFSET ?""",  # noqa: S608
        (limit, offset),
    ).fetchall()
    return [
        AdminSkillRow(
            id=r["id"],
            name=r["name"],
            composite_hash=r["composite_hash"],
            reputation_score=round(r["reputation_score"], 2),
            total_scans=r["total_scans"],
            file_count=r["file_count"],
            skill_url=r["skill_url"],
            provider=r["provider"],
            agent=r["agent"],
            certification=r["certification"],
            crucible_status=r["crucible_status"],
            crucible_verdict=r["crucible_verdict"],
            created_at=r["created_at"],
            updated_at=r["updated_at"],
        )
        for r in rows
    ]


@router.get("/keys", response_model=list[AdminKeyRow])
def list_keys(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _admin: None = Depends(require_admin),
    db: sqlite3.Connection = Depends(get_db),
):
    """List all API keys with scan usage totals."""
    rows = db.execute(
        """SELECT k.id, k.key_prefix, k.tier, k.ip_address, k.scans_today,
                  k.last_scan_date, k.created_at, k.is_active,
                  COUNT(s.id) AS total_scans
           FROM api_keys k
           LEFT JOIN scans s ON s.api_key_id = k.id
           WHERE (k.note IS NULL OR k.note != 'smoke-test')
           GROUP BY k.id
           ORDER BY k.created_at DESC
           LIMIT ? OFFSET ?""",
        (limit, offset),
    ).fetchall()
    return [
        AdminKeyRow(
            id=r["id"],
            key_prefix=r["key_prefix"],
            tier=r["tier"],
            ip_address=r["ip_address"],
            scans_today=r["scans_today"],
            last_scan_date=r["last_scan_date"],
            created_at=r["created_at"],
            is_active=bool(r["is_active"]),
            total_scans=r["total_scans"],
        )
        for r in rows
    ]


@router.get("/scans", response_model=list[AdminScanRow])
def list_scans(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _admin: None = Depends(require_admin),
    db: sqlite3.Connection = Depends(get_db),
):
    """List recent scan submissions with skill name, key context, and crucible status."""
    rows = db.execute(
        """SELECT sc.id, s.name AS skill_name, s.composite_hash AS skill_hash,
                  sc.score, sc.risk_level, sc.finding_count,
                  k.key_prefix, k.tier AS key_tier,
                  sc.crucible_status, sc.crucible_score, sc.crucible_verdict,
                  sc.created_at
           FROM scans sc
           JOIN skills s ON s.id = sc.skill_id
           LEFT JOIN api_keys k ON k.id = sc.api_key_id
           WHERE s.name NOT LIKE 'smoke-%'
           ORDER BY sc.created_at DESC
           LIMIT ? OFFSET ?""",
        (limit, offset),
    ).fetchall()
    return [
        AdminScanRow(
            id=r["id"],
            skill_name=r["skill_name"],
            skill_hash=r["skill_hash"],
            score=r["score"],
            risk_level=r["risk_level"],
            finding_count=r["finding_count"],
            key_prefix=r["key_prefix"],
            key_tier=r["key_tier"],
            crucible_status=r["crucible_status"],
            crucible_score=r["crucible_score"],
            crucible_verdict=r["crucible_verdict"],
            created_at=r["created_at"],
        )
        for r in rows
    ]


# ── Crucible reanalysis ───────────────────────────────────────────────────────


class ReanalyzeRequest(BaseModel):
    composite_hash: str


@router.post("/crucible/reanalyze", status_code=status.HTTP_202_ACCEPTED)
def reanalyze_skill(
    body: ReanalyzeRequest,
    background_tasks: BackgroundTasks,
    _admin: None = Depends(require_admin),
    db: sqlite3.Connection = Depends(get_db),
):
    """Re-submit the most recent scan for a skill to crucible for fresh analysis.

    Resets crucible_status to 'pending' and fires a new forward request.
    Returns 409 if crucible is not configured or no eligible scan exists.
    """
    if not config.CRUCIBLE_URL or not config.CRUCIBLE_SECRET:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Crucible integration not configured",
        )

    skill = db.execute(
        "SELECT id, skill_url, file_hashes, agent FROM skills WHERE composite_hash = ?",
        (body.composite_hash,),
    ).fetchone()

    if not skill or not skill["skill_url"]:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Skill not found or no skill_url registered (required for crucible analysis)",
        )

    # Get the most recent scan for this skill
    scan = db.execute(
        "SELECT id FROM scans WHERE skill_id = ? ORDER BY created_at DESC LIMIT 1",
        (skill["id"],),
    ).fetchone()

    if not scan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No scans found for this skill",
        )

    import json as _json

    file_hashes = _json.loads(skill["file_hashes"])

    # Reset status so the dashboard shows the job is in-flight
    db.execute(
        "UPDATE scans SET crucible_status = 'pending', crucible_verdict = NULL WHERE id = ?",
        (scan["id"],),
    )
    db.commit()

    background_tasks.add_task(
        crucible_client.submit,
        scan["id"],
        skill["skill_url"],
        body.composite_hash,
        file_hashes,
        skill["agent"],
    )

    return {"queued": True, "scan_id": scan["id"]}


# ── Smoke-test cleanup ────────────────────────────────────────────────────────


@router.post("/cleanup-smoke")
def cleanup_smoke(
    request: Request,
    _admin: None = Depends(require_admin),
    db: sqlite3.Connection = Depends(get_db),
):
    """Delete all smoke-test data and orphaned skills.

    Removes (in FK-safe order):
    - findings for scans tied to smoke-named skills or smoke-tagged keys
    - scans for smoke-named skills or smoke-tagged keys
    - reports for smoke-named skills, smoke-tagged keys, or with smoke reason
    - smoke-named skills (name LIKE 'smoke-%')
    - skills with no remaining scans (orphaned by the above)
    - api_keys where note = 'smoke-test'
    """
    deleted_findings = db.execute(
        """DELETE FROM findings WHERE scan_id IN (
               SELECT sc.id FROM scans sc
               LEFT JOIN skills s ON s.id = sc.skill_id
               LEFT JOIN api_keys k ON k.id = sc.api_key_id
               WHERE s.name LIKE 'smoke-%' OR k.note = 'smoke-test'
           )"""
    ).rowcount

    deleted_scans = db.execute(
        """DELETE FROM scans WHERE id IN (
               SELECT sc.id FROM scans sc
               LEFT JOIN skills s ON s.id = sc.skill_id
               LEFT JOIN api_keys k ON k.id = sc.api_key_id
               WHERE s.name LIKE 'smoke-%' OR k.note = 'smoke-test'
           )"""
    ).rowcount

    deleted_reports = db.execute(
        """DELETE FROM reports
           WHERE skill_id IN (SELECT id FROM skills WHERE name LIKE 'smoke-%')
              OR api_key_id IN (SELECT id FROM api_keys WHERE note = 'smoke-test')
              OR reason LIKE '%smoke test%'"""
    ).rowcount

    deleted_skills = db.execute("DELETE FROM skills WHERE name LIKE 'smoke-%'").rowcount

    # Remove skills that have no scans left (e.g. pre-naming-convention test skills)
    deleted_skills += db.execute("DELETE FROM skills WHERE id NOT IN (SELECT DISTINCT skill_id FROM scans)").rowcount

    deleted_keys = db.execute("DELETE FROM api_keys WHERE note = 'smoke-test'").rowcount

    db.commit()

    counts = {
        "findings": deleted_findings,
        "scans": deleted_scans,
        "reports": deleted_reports,
        "skills": deleted_skills,
        "api_keys": deleted_keys,
    }
    _sec_event("cleanup_smoke", counts=counts, ip=_req_ip(request))
    return {"deleted": counts}


# ── Invalid skill cleanup ─────────────────────────────────────────────────────


@router.post("/cleanup-invalid")
def cleanup_invalid(
    request: Request,
    _admin: None = Depends(require_admin),
    db: sqlite3.Connection = Depends(get_db),
):
    """Delete unverifiable skills: those with no skill_url, or where ALL scans have crucible_status='error'.

    Removes (in FK-safe order):
    crucible_findings → findings → scans → reports → certifications → skills
    """
    # Identify target skill IDs
    target_ids = db.execute(
        """SELECT id FROM skills
           WHERE name NOT LIKE 'smoke-%'
             AND (
                 skill_url IS NULL
                 OR (
                     id NOT IN (
                         SELECT DISTINCT skill_id FROM scans
                         WHERE crucible_status != 'error'
                     )
                     AND id IN (SELECT DISTINCT skill_id FROM scans WHERE crucible_status = 'error')
                 )
             )"""
    ).fetchall()
    skill_ids = [r["id"] for r in target_ids]

    if not skill_ids:
        empty = {"crucible_findings": 0, "findings": 0, "scans": 0, "reports": 0, "certifications": 0, "skills": 0}
        return {"deleted": empty}

    placeholders = ",".join("?" * len(skill_ids))

    deleted_crucible_findings = db.execute(
        f"DELETE FROM crucible_findings WHERE scan_id IN (SELECT id FROM scans WHERE skill_id IN ({placeholders}))",  # noqa: S608
        skill_ids,
    ).rowcount

    deleted_findings = db.execute(
        f"DELETE FROM findings WHERE scan_id IN (SELECT id FROM scans WHERE skill_id IN ({placeholders}))",  # noqa: S608
        skill_ids,
    ).rowcount

    deleted_scans = db.execute(
        f"DELETE FROM scans WHERE skill_id IN ({placeholders})",  # noqa: S608
        skill_ids,
    ).rowcount

    deleted_reports = db.execute(
        f"DELETE FROM reports WHERE skill_id IN ({placeholders})",  # noqa: S608
        skill_ids,
    ).rowcount

    # Certifications are keyed by composite_hash, not skill_id
    cert_hashes = db.execute(
        f"SELECT composite_hash FROM skills WHERE id IN ({placeholders})",  # noqa: S608
        skill_ids,
    ).fetchall()
    cert_hash_list = [r["composite_hash"] for r in cert_hashes]
    deleted_certs = 0
    if cert_hash_list:
        cert_placeholders = ",".join("?" * len(cert_hash_list))
        deleted_certs = db.execute(
            f"DELETE FROM certifications WHERE composite_hash IN ({cert_placeholders})",  # noqa: S608
            cert_hash_list,
        ).rowcount

    deleted_skills = db.execute(
        f"DELETE FROM skills WHERE id IN ({placeholders})",  # noqa: S608
        skill_ids,
    ).rowcount

    db.commit()
    verify_cache.clear()
    stats_cache.clear()

    counts = {
        "crucible_findings": deleted_crucible_findings,
        "findings": deleted_findings,
        "scans": deleted_scans,
        "reports": deleted_reports,
        "certifications": deleted_certs,
        "skills": deleted_skills,
    }
    _sec_event("cleanup_invalid", counts=counts, ip=_req_ip(request))
    return {"deleted": counts}


# ── Maintenance mode ──────────────────────────────────────────────────────────


@router.get("/maintenance", response_model=MaintenanceStatus)
def get_maintenance(_admin: None = Depends(require_admin)):
    """Return current maintenance mode status."""
    return MaintenanceStatus(enabled=MAINTENANCE_FLAG.exists())


@router.post("/maintenance", response_model=MaintenanceStatus, status_code=status.HTTP_201_CREATED)
def enable_maintenance(_admin: None = Depends(require_admin)):
    """Enable maintenance mode by writing the flag file."""
    MAINTENANCE_FLAG.touch()
    return MaintenanceStatus(enabled=True)


@router.delete("/maintenance", response_model=MaintenanceStatus)
def disable_maintenance(_admin: None = Depends(require_admin)):
    """Disable maintenance mode by removing the flag file."""
    MAINTENANCE_FLAG.unlink(missing_ok=True)
    return MaintenanceStatus(enabled=False)


# ── Full DB wipe (pre-launch only) ────────────────────────────────────────────


@router.post("/wipe")
def wipe_database(
    request: Request,
    x_confirm: str = Header(default=""),
    _admin: None = Depends(require_admin),
    db: sqlite3.Connection = Depends(get_db),
):
    """Delete ALL rows from every table. Requires X-Confirm: WIPE header. Pre-launch use only."""
    if x_confirm != "WIPE":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Send header X-Confirm: WIPE to confirm this destructive operation",
        )
    counts = {}
    for table in ("crucible_findings", "findings", "scans", "reports", "certifications", "skills", "api_keys"):
        counts[table] = db.execute(f"DELETE FROM {table}").rowcount  # noqa: S608
    db.commit()
    verify_cache.clear()
    stats_cache.clear()
    _sec_event("db_wipe", counts=counts, ip=_req_ip(request))
    return {"wiped": counts}
