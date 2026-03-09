"""Public skill catalog — full data for all certified skills."""

import json
import sqlite3

from fastapi import APIRouter, Depends

from ..database import TTLCache, get_db
from ..models import CatalogSkillPublic

router = APIRouter(tags=["catalog"])

_catalog_cache = TTLCache(ttl=30)


@router.get("/catalog", response_model=list[CatalogSkillPublic])
def list_catalog(db: sqlite3.Connection = Depends(get_db)):
    """Return up to 100 certified skills with full metadata. No auth required."""
    cached = _catalog_cache.get("list")
    if cached is not None:
        return cached

    rows = db.execute(
        """SELECT s.name, s.composite_hash, c.level, s.reputation_score,
                  c.certified_at, s.total_scans, s.skill_url, s.provider,
                  s.agent, s.file_count, s.frontmatter
           FROM certifications c
           JOIN skills s ON s.composite_hash = c.composite_hash
           WHERE c.status = 'active'
             AND (c.expires_at IS NULL OR c.expires_at >= strftime('%Y-%m-%d', 'now'))
             AND s.name NOT LIKE 'smoke-%'
           ORDER BY c.certified_at DESC LIMIT 100"""
    ).fetchall()

    result = []
    for r in rows:
        fm = {}
        try:
            fm = json.loads(r["frontmatter"] or "{}")
        except (json.JSONDecodeError, TypeError):
            pass

        result.append(
            CatalogSkillPublic(
                name=r["name"],
                composite_hash=r["composite_hash"],
                level=r["level"],
                reputation_score=round(r["reputation_score"], 2),
                certified_at=r["certified_at"],
                total_scans=r["total_scans"],
                skill_url=r["skill_url"],
                provider=r["provider"],
                agent=r["agent"],
                file_count=r["file_count"],
                author=fm.get("author"),
                version=fm.get("version"),
                description=fm.get("description"),
            )
        )

    _catalog_cache.set("list", result)
    return result
