"""Health check endpoint."""

import logging

from fastapi import APIRouter, Depends

from ..database import get_db
from ..models import HealthResponse

router = APIRouter()
logger = logging.getLogger("skvil-kedavra.health")


@router.api_route("/health", methods=["GET", "HEAD"], response_model=HealthResponse)
def health_check(db=Depends(get_db)):
    """Check API and database health."""
    db_status = "connected"
    try:
        db.execute("SELECT 1")
    except Exception:
        logger.exception("database health check failed")
        db_status = "error"

    return HealthResponse(
        status="ok",
        database=db_status,
    )
