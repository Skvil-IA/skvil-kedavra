"""HTTP client for skvil-crucible — forwards scans for deep behavioral analysis.

Protocol (kedavra → crucible):
  POST {CRUCIBLE_URL}/submit
  Body: { scan_id, skill_url, composite_hash, file_hashes, callback_url, api_key, agent? }

Crucible calls back via POST /crucible/callback with X-Crucible-Secret header.
"""

import json
import logging
import re
import sqlite3
import urllib.error
import urllib.request
from typing import Optional

from .. import config
from ..database import get_connection

logger = logging.getLogger("skvil.crucible")

_GITHUB_REPO_RE = re.compile(r"^https://github\.com/([^/]+)/([^/]+)")


def _probe_repo(skill_url: str) -> bool:
    """HEAD-check that a GitHub repo is publicly accessible.

    Returns True for non-GitHub URLs (skips probe) and on network errors
    (fail-open: let Crucible try). Returns False only on definitive 404.
    """
    m = _GITHUB_REPO_RE.match(skill_url)
    if not m:
        return True
    owner, repo = m.group(1), m.group(2)
    if repo.endswith(".git"):
        repo = repo[:-4]
    url = f"https://github.com/{owner}/{repo}"
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "skvil-kedavra"})
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status < 400
    except urllib.error.HTTPError as e:
        return e.code != 404  # 404 → False; 403, 429, etc. → True (fail open)
    except Exception:
        return True  # timeout, DNS error — fail open


def _update_status(db: sqlite3.Connection, scan_id: int, status: str) -> None:
    try:
        db.execute("UPDATE scans SET crucible_status = ? WHERE id = ?", (status, scan_id))
        db.commit()
    except Exception as exc:
        logger.warning("crucible: could not update crucible_status for scan_id=%s: %s", scan_id, exc)


def submit(
    scan_id: int,
    skill_url: str,
    composite_hash: str,
    file_hashes: dict,
    agent: Optional[str] = None,
) -> None:
    """Fire-and-forget: forward a scan to crucible for deep analysis.

    Called as a FastAPI BackgroundTask — errors update crucible_status to 'error'
    but never propagate to the caller so the scan response is never affected.

    Skips silently if CRUCIBLE_URL or CRUCIBLE_SECRET are not configured.
    """
    if not config.CRUCIBLE_URL or not config.CRUCIBLE_SECRET:
        return

    # Probe repo existence before forwarding — avoids sending 404 repos to Crucible.
    if not _probe_repo(skill_url):
        logger.info(
            "crucible: repo not found (HTTP 404) for scan_id=%s url=%s — skipping submission",
            scan_id,
            skill_url,
        )
        db = get_connection()
        try:
            _update_status(db, scan_id, "skipped")
        finally:
            db.close()
        return

    payload_dict = {
        "scan_id": scan_id,
        "skill_url": skill_url,
        "composite_hash": composite_hash,
        "file_hashes": file_hashes,
        "callback_url": config.CRUCIBLE_CALLBACK_URL,
        "api_key": config.CRUCIBLE_SECRET,
    }
    if agent:
        payload_dict["agent"] = agent
    payload = json.dumps(payload_dict, sort_keys=True).encode()

    req = urllib.request.Request(
        f"{config.CRUCIBLE_URL.rstrip('/')}/submit",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "User-Agent": f"skvil-kedavra/{config.APP_VERSION}",
        },
        method="POST",
    )

    db: Optional[sqlite3.Connection] = None
    try:
        db = get_connection()
        with urllib.request.urlopen(req, timeout=10) as resp:
            logger.info(
                "crucible accepted scan_id=%s hash=%s status=%s",
                scan_id,
                composite_hash,
                resp.status,
            )
            _update_status(db, scan_id, "analyzing")
    except urllib.error.HTTPError as e:
        logger.warning("crucible /submit HTTP %s for scan_id=%s hash=%s", e.code, scan_id, composite_hash)
        if db:
            _update_status(db, scan_id, "error")
    except Exception as e:
        logger.warning("crucible /submit failed for scan_id=%s: %s", scan_id, e)
        if db:
            _update_status(db, scan_id, "error")
    finally:
        if db:
            db.close()
