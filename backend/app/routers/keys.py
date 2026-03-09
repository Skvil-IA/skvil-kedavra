"""API key management — generate and issue keys (admin-only)."""

import hashlib
import secrets
import sqlite3
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..database import get_db
from ..middleware.auth import require_admin
from ..models import ApiKeyResponse, KeyTier

router = APIRouter(prefix="/keys", tags=["keys"])


@router.post("", status_code=status.HTTP_201_CREATED, response_model=ApiKeyResponse)
def create_key(
    tier: KeyTier = KeyTier.free,
    note: Optional[str] = Query(default=None, max_length=100),
    _admin: None = Depends(require_admin),
    db: sqlite3.Connection = Depends(get_db),
):
    raw_key = f"sk_{secrets.token_hex(24)}"
    key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
    key_prefix = raw_key[:12]

    try:
        db.execute(
            "INSERT INTO api_keys (key_hash, key_prefix, tier, note) VALUES (?, ?, ?, ?)",
            (key_hash, key_prefix, tier.value, note),
        )
        db.commit()
    except sqlite3.IntegrityError as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Key generation collision, try again",
        ) from e

    return ApiKeyResponse(api_key=raw_key, key_prefix=key_prefix, tier=tier)
