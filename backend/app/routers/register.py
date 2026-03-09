"""Public self-registration — agents get a free API key without admin secret."""

import hashlib
import secrets
import sqlite3
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status

from ..clients import discord
from ..database import get_db
from ..models import ApiKeyResponse, KeyTier

router = APIRouter(prefix="/register", tags=["register"])

DAILY_LIMIT = 1000  # effectively unlimited during testing


# Only trust proxy-injected headers when the direct connection comes from localhost.
_TRUSTED_PROXY_HOSTS = frozenset({"127.0.0.1", "::1"})


def _client_ip(request: Request) -> str:
    """Extract real client IP, trusting CF-Connecting-IP / X-Real-IP only from localhost."""
    peer = request.client.host if request.client else "unknown"
    if peer in _TRUSTED_PROXY_HOSTS:
        return request.headers.get("CF-Connecting-IP") or request.headers.get("X-Real-IP") or peer
    return peer


@router.post("", status_code=status.HTTP_201_CREATED, response_model=ApiKeyResponse)
def register(
    request: Request,
    background_tasks: BackgroundTasks,
    note: Optional[str] = Query(default=None, max_length=100),
    db: sqlite3.Connection = Depends(get_db),
):
    """Issue a free API key — no auth required. Rate limited per IP per day."""
    ip = _client_ip(request)
    raw_key = f"sk_{secrets.token_hex(24)}"
    key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
    key_prefix = raw_key[:12]

    try:
        # BEGIN IMMEDIATE acquires write lock upfront, preventing a TOCTOU race where
        # two concurrent requests from the same IP both pass the limit check before
        # either has inserted, resulting in more than DAILY_LIMIT keys per day.
        db.execute("BEGIN IMMEDIATE")

        count = db.execute(
            "SELECT COUNT(*) FROM api_keys WHERE ip_address = ? AND DATE(created_at) = DATE('now')",
            (ip,),
        ).fetchone()[0]

        if count >= DAILY_LIMIT:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Registration limit reached ({DAILY_LIMIT}/day per IP). Try again tomorrow.",
            )

        db.execute(
            "INSERT INTO api_keys (key_hash, key_prefix, tier, ip_address, note) VALUES (?, ?, ?, ?, ?)",
            (key_hash, key_prefix, KeyTier.premium.value, ip, note),
        )
        db.commit()
    except HTTPException:
        raise
    except sqlite3.IntegrityError as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Key generation collision, try again",
        ) from e
    except sqlite3.Error as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        ) from e

    background_tasks.add_task(discord.notify_new_key, key_prefix, KeyTier.premium.value, ip)
    return ApiKeyResponse(api_key=raw_key, key_prefix=key_prefix, tier=KeyTier.premium)
