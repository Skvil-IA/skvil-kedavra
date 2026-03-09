"""API key authentication — header extraction, hash lookup, rate limiting."""

import hashlib
import json
import logging
import os
import secrets
import sqlite3
import threading
import urllib.request as _urllib
from datetime import date, datetime, timezone
from typing import Optional

from fastapi import Depends, Header, HTTPException, Request, status

from ..config import ADMIN_SECRET, RATE_LIMITS
from ..database import get_db

security_logger = logging.getLogger("skvil-kedavra.security")

# Only trust proxy-injected IP headers when the TCP connection originates from localhost
# (i.e. nginx running on the same host proxying to 127.0.0.1:8000).
# Prevents an attacker from spoofing X-Real-IP / CF-Connecting-IP if port 8000 is
# ever reachable directly (misconfigured UFW, IPv6, docker network leak, etc.).
_TRUSTED_PROXY_HOSTS = frozenset({"127.0.0.1", "::1"})

# Discord alert — fired on every admin auth failure, rate-limited to one per minute.
_DISCORD_WEBHOOK: Optional[str] = os.environ.get("DISCORD_WEBHOOK")
_alert_lock = threading.Lock()
_last_alert: Optional[datetime] = None
_ALERT_COOLDOWN_S = 60


def _fire_discord_alert(ip: str, path: str) -> None:
    """Send a Discord webhook alert for admin auth failures (at most once per minute)."""
    if not _DISCORD_WEBHOOK:
        return
    global _last_alert
    now = datetime.now(timezone.utc)
    with _alert_lock:
        if _last_alert and (now - _last_alert).total_seconds() < _ALERT_COOLDOWN_S:
            return
        _last_alert = now

    def _send() -> None:
        payload = json.dumps(
            {"content": f"\U0001f6a8 **Admin auth failure** \u2014 IP `{ip}` \u00b7 path `{path}`"}
        ).encode()
        try:
            req = _urllib.Request(
                _DISCORD_WEBHOOK,  # type: ignore[arg-type]
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            _urllib.urlopen(req, timeout=5)  # noqa: S310
        except Exception:
            pass

    threading.Thread(target=_send, daemon=True).start()


def _client_ip(request: Request) -> str:
    """Extract client IP.

    Trusts X-Real-IP (set by nginx from CF-Connecting-IP) only when the direct TCP
    connection originates from a trusted proxy host (127.0.0.1). If port 8000 is
    reached directly, falls back to the raw TCP peer so spoofed headers are ignored.
    """
    peer = request.client.host if request.client else "unknown"
    if peer in _TRUSTED_PROXY_HOSTS:
        return request.headers.get("X-Real-IP") or peer
    return peer


def _sec_event(event: str, **kwargs) -> None:
    """Emit a structured security event to the skvil-kedavra.security logger."""
    security_logger.warning(json.dumps({"event": event, **kwargs}))


def require_admin(x_admin_secret: str = Header(), request: Request = None):
    """Require admin secret via X-Admin-Secret header."""
    if not ADMIN_SECRET:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin access not configured",
        )
    if not secrets.compare_digest(x_admin_secret, ADMIN_SECRET):
        ip = _client_ip(request) if request else "unknown"
        path = str(request.url.path) if request else "unknown"
        _sec_event("admin_auth_failure", ip=ip, path=path)
        _fire_discord_alert(ip, path)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid admin secret",
        )


def _hash_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode()).hexdigest()


def get_api_key(request: Request, db: sqlite3.Connection = Depends(get_db)):
    """Require a valid API key via X-API-Key header. Returns the key row."""
    raw_key = request.headers.get("X-API-Key")
    if not raw_key:
        _sec_event("auth_missing_key", ip=_client_ip(request), path=request.url.path)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-API-Key header",
        )

    key_hash = _hash_key(raw_key)
    row = db.execute(
        "SELECT id, tier, scans_today, last_scan_date, is_active, key_prefix FROM api_keys WHERE key_hash = ?",
        (key_hash,),
    ).fetchone()

    if not row or not row["is_active"]:
        _sec_event(
            "auth_invalid_key",
            ip=_client_ip(request),
            path=request.url.path,
            key_prefix=raw_key[:12] + "..." if len(raw_key) > 12 else "***",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or inactive API key",
        )

    today = date.today().isoformat()
    limit = RATE_LIMITS.get(row["tier"], RATE_LIMITS["free"])

    # Single atomic UPDATE handles both new-day (reset to 1) and same-day (increment) paths.
    # WHERE clause ensures: new day always succeeds; same day succeeds only while under limit.
    # This eliminates the TOCTOU window that existed when the two paths were separate reads+writes.
    cursor = db.execute(
        """UPDATE api_keys SET
               scans_today = CASE WHEN last_scan_date = ? THEN scans_today + 1 ELSE 1 END,
               last_scan_date = ?
           WHERE id = ? AND (last_scan_date IS NULL OR last_scan_date != ? OR scans_today < ?)""",
        (today, today, row["id"], today, limit),
    )
    db.commit()

    if cursor.rowcount == 0:
        _sec_event(
            "rate_limit_exceeded",
            ip=_client_ip(request),
            path=request.url.path,
            tier=row["tier"],
            limit=limit,
            key_prefix=row["key_prefix"],
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded ({limit}/day for {row['tier']} tier)",
            headers={"Retry-After": "86400"},
        )

    return {"id": row["id"], "tier": row["tier"]}
