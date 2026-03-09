"""Public certified skills list — powers the landing page showcase."""

import sqlite3

from fastapi import APIRouter, Depends

from ..database import TTLCache, get_db
from ..models import CertifiedSkillPublic

router = APIRouter(tags=["certified"])

_certified_cache = TTLCache(ttl=30)


@router.get("/certified", response_model=list[CertifiedSkillPublic])
def list_certified(db: sqlite3.Connection = Depends(get_db)):
    """Return up to 10 actively certified skills, most recent first. No auth required."""
    cached = _certified_cache.get("list")
    if cached is not None:
        return cached

    rows = db.execute(
        """SELECT s.name, s.composite_hash, c.level, s.reputation_score,
                  c.certified_at, s.total_scans
           FROM certifications c
           JOIN skills s ON s.composite_hash = c.composite_hash
           WHERE c.status = 'active'
             AND (c.expires_at IS NULL OR c.expires_at >= strftime('%Y-%m-%d', 'now'))
             AND s.name NOT LIKE 'smoke-%'
           ORDER BY s.reputation_score DESC LIMIT 10"""
    ).fetchall()

    result = [
        CertifiedSkillPublic(
            name=r["name"],
            composite_hash=r["composite_hash"],
            level=r["level"],
            reputation_score=round(r["reputation_score"], 2),
            certified_at=r["certified_at"],
            total_scans=r["total_scans"],
        )
        for r in rows
    ]

    _certified_cache.set("list", result)
    return result
