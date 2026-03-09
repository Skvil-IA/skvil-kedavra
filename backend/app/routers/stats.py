"""Public stats endpoint — aggregate counts for the landing page."""

from fastapi import APIRouter, Depends

from ..database import get_db, stats_cache
from ..models import StatsResponse

router = APIRouter()


@router.get("/stats", response_model=StatsResponse)
def get_stats(db=Depends(get_db)):
    """Return aggregate community stats. No auth required."""
    cached = stats_cache.get("stats")
    if cached is not None:
        return cached

    total = db.execute("SELECT COUNT(*) FROM skills WHERE name NOT LIKE 'smoke-%'").fetchone()[0]
    trusted = db.execute(
        "SELECT COUNT(*) FROM skills WHERE reputation_score >= 70 AND name NOT LIKE 'smoke-%'"
    ).fetchone()[0]
    critical = db.execute(
        """
        SELECT COUNT(DISTINCT sc.skill_id)
        FROM scans sc
        JOIN skills s ON s.id = sc.skill_id
        JOIN findings f ON f.scan_id = sc.id
        WHERE f.severity = 'critical' AND s.name NOT LIKE 'smoke-%'
        """
    ).fetchone()[0]
    certified = db.execute(
        """
        SELECT COUNT(*) FROM certifications c
        JOIN skills s ON s.composite_hash = c.composite_hash
        WHERE c.status = 'active' AND s.name NOT LIKE 'smoke-%'
        """
    ).fetchone()[0]

    verifiable = db.execute(
        "SELECT COUNT(*) FROM skills WHERE skill_url IS NOT NULL AND name NOT LIKE 'smoke-%'"
    ).fetchone()[0]

    response = StatsResponse(
        total=total, trusted=trusted, critical=critical, certified=certified, verifiable=verifiable
    )
    stats_cache.set("stats", response)
    return response
