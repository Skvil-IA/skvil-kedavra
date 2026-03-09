"""Shared test fixtures for the Skvil backend test suite."""

import hashlib
import os
import sqlite3

import pytest
from fastapi.testclient import TestClient

# Set admin secret before importing the app (config reads env at import time)
os.environ["SKVIL_KEDAVRA_ADMIN_SECRET"] = "test-admin-secret-12345"

from app.database import SCHEMA, get_db  # noqa: E402
from app.main import app  # noqa: E402

ADMIN_SECRET = "test-admin-secret-12345"


def _compute_composite_hash(file_hashes: dict) -> str:
    """Compute composite hash from file_hashes — mirrors hasher.composite_hash()."""
    sha256 = hashlib.sha256()
    for path in sorted(file_hashes.keys()):
        sha256.update(f"{path}:{file_hashes[path]}\n".encode())
    return f"sha256:{sha256.hexdigest()}"


# File hashes for each test identity — composite hashes are derived from these,
# so server-side verification (C-02 fix) always passes for valid payloads.
_CLEAN_FILE_HASHES = {"main.py": "a" * 64, "util.py": "b" * 64}
_RISKY_FILE_HASHES = {"evil.py": "f" * 64, "bad.py": "c" * 64}
_OTHER_FILE_HASHES = {"other.py": "0" * 64, "helper.py": "1" * 64}

HASH_CLEAN = _compute_composite_hash(_CLEAN_FILE_HASHES)
HASH_RISKY = _compute_composite_hash(_RISKY_FILE_HASHES)
HASH_OTHER = _compute_composite_hash(_OTHER_FILE_HASHES)

_HASH_TO_FILES = {
    HASH_CLEAN: _CLEAN_FILE_HASHES,
    HASH_RISKY: _RISKY_FILE_HASHES,
    HASH_OTHER: _OTHER_FILE_HASHES,
}


@pytest.fixture()
def db(tmp_path):
    """Fresh SQLite database per test with full schema."""
    db_path = tmp_path / "test.db"
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(SCHEMA)
    yield conn
    conn.close()


@pytest.fixture()
def client(db):
    """FastAPI TestClient with database dependency overridden to use test DB."""
    from app.database import stats_cache, verify_cache
    from app.routers.badge import _badge_cache
    from app.routers.catalog import _catalog_cache
    from app.routers.certified import _certified_cache
    from app.routers.seal import _seal_cache

    verify_cache.clear()
    stats_cache.clear()
    _badge_cache.clear()
    _catalog_cache.clear()
    _certified_cache.clear()
    _seal_cache.clear()

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def _backdate_key(db: sqlite3.Connection, key_prefix: str, days: int = 8) -> None:
    """Backdate an API key's created_at to simulate an aged key."""
    db.execute(
        "UPDATE api_keys SET created_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', ?) WHERE key_prefix = ?",
        (f"-{days} days", key_prefix),
    )
    db.commit()


def _set_ip_address(db: sqlite3.Connection, key_prefix: str, ip: str) -> None:
    """Set the ip_address for an API key — used to test IP-based weekly cap."""
    db.execute(
        "UPDATE api_keys SET ip_address = ? WHERE key_prefix = ?",
        (ip, key_prefix),
    )
    db.commit()


def _set_scan_counter(db: sqlite3.Connection, key_prefix: str, count: int, days_ago: int = 0) -> None:
    """Set scans_today counter for a key. days_ago=0 means today, 1 means yesterday."""
    from datetime import date, timedelta

    scan_date = (date.today() - timedelta(days=days_ago)).isoformat()
    db.execute(
        "UPDATE api_keys SET scans_today = ?, last_scan_date = ? WHERE key_prefix = ?",
        (count, scan_date, key_prefix),
    )
    db.commit()


@pytest.fixture()
def api_key(client, db):
    """Create an aged API key (backdated 8 days) so tests use full EMA weight (0.2)."""
    resp = client.post("/keys", headers={"X-Admin-Secret": ADMIN_SECRET})
    assert resp.status_code == 201
    raw_key = resp.json()["api_key"]
    _backdate_key(db, raw_key[:12])
    return raw_key


@pytest.fixture()
def api_key_fresh(client):
    """Create a fresh API key (not backdated) for testing key-aging behavior."""
    resp = client.post("/keys", headers={"X-Admin-Secret": ADMIN_SECRET})
    assert resp.status_code == 201
    return resp.json()["api_key"]


def make_scan_payload(composite_hash=HASH_CLEAN, name="test-skill", findings=None):
    """Build a valid ScanSubmission payload with composite_hash matching file_hashes."""
    file_hashes = _HASH_TO_FILES.get(composite_hash, _CLEAN_FILE_HASHES)
    return {
        "name": name,
        "composite_hash": composite_hash,
        "file_count": len(file_hashes),
        "file_hashes": file_hashes,
        "score": 95,
        "risk_level": "safe",
        "findings": findings or [],
        "frontmatter": {"name": name, "version": "1.0"},
    }
