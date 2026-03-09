"""SQLite database schema, connection factory, connection pool, and FastAPI dependency."""

import logging
import queue
import sqlite3
import threading
import time

from .config import DB_PATH

logger = logging.getLogger("skvil.database")

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS api_keys (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key_hash TEXT NOT NULL UNIQUE,
    key_prefix TEXT NOT NULL,
    tier TEXT NOT NULL DEFAULT 'free' CHECK (tier IN ('free', 'premium', 'platform')),
    ip_address TEXT,
    scans_today INTEGER NOT NULL DEFAULT 0,
    last_scan_date TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    is_active INTEGER NOT NULL DEFAULT 1,
    note TEXT
);

CREATE TABLE IF NOT EXISTS skills (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    composite_hash TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    file_count INTEGER NOT NULL DEFAULT 0,
    file_hashes TEXT NOT NULL DEFAULT '{}',
    frontmatter TEXT NOT NULL DEFAULT '{}',
    skill_url TEXT,
    total_scans INTEGER NOT NULL DEFAULT 0,
    reputation_score REAL NOT NULL DEFAULT 50.0,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    provider TEXT,
    agent TEXT
);

CREATE TABLE IF NOT EXISTS scans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    skill_id INTEGER NOT NULL REFERENCES skills(id),
    api_key_id INTEGER REFERENCES api_keys(id),
    score INTEGER NOT NULL,
    risk_level TEXT NOT NULL CHECK (risk_level IN ('safe', 'caution', 'danger')),
    finding_count INTEGER NOT NULL DEFAULT 0,
    crucible_status TEXT NOT NULL DEFAULT 'skipped'
        CHECK (crucible_status IN ('skipped', 'pending', 'analyzing', 'done', 'error')),
    crucible_score REAL,
    crucible_verdict TEXT CHECK (crucible_verdict IN ('clean', 'suspicious', 'malicious')),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TABLE IF NOT EXISTS findings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scan_id INTEGER NOT NULL REFERENCES scans(id),
    severity TEXT NOT NULL CHECK (severity IN ('critical', 'high', 'medium', 'low')),
    category TEXT NOT NULL CHECK (category IN (
        'network', 'credentials', 'shell', 'file_access',
        'obfuscation', 'deserialization', 'native_code',
        'reverse_shell', 'prompt_injection', 'environment',
        'metadata'
    )),
    description TEXT NOT NULL,
    file TEXT NOT NULL,
    line INTEGER,
    context TEXT
);

CREATE TABLE IF NOT EXISTS certifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    composite_hash TEXT NOT NULL,
    level TEXT NOT NULL CHECK (level IN ('V1', 'V2', 'V3', 'Gold')),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'revoked', 'expired')),
    certified_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    expires_at TEXT,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS crucible_findings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scan_id INTEGER NOT NULL REFERENCES scans(id),
    composite_hash TEXT NOT NULL,
    syscall TEXT,
    target TEXT,
    severity TEXT CHECK (severity IN ('critical', 'high', 'medium', 'low')),
    description TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    skill_id INTEGER NOT NULL REFERENCES skills(id),
    api_key_id INTEGER REFERENCES api_keys(id),
    reason TEXT NOT NULL,
    details TEXT,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'reviewed', 'confirmed', 'dismissed')),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    reviewed_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_scans_skill_id ON scans(skill_id);
CREATE INDEX IF NOT EXISTS idx_scans_skill_created ON scans(skill_id, created_at);
CREATE INDEX IF NOT EXISTS idx_findings_scan_id ON findings(scan_id);
CREATE INDEX IF NOT EXISTS idx_findings_severity_scan ON findings(severity, scan_id);
CREATE INDEX IF NOT EXISTS idx_certifications_hash ON certifications(composite_hash);
CREATE INDEX IF NOT EXISTS idx_crucible_findings_scan ON crucible_findings(scan_id);
CREATE INDEX IF NOT EXISTS idx_crucible_findings_hash ON crucible_findings(composite_hash);
CREATE INDEX IF NOT EXISTS idx_reports_skill_id ON reports(skill_id);
CREATE INDEX IF NOT EXISTS idx_reports_api_key_id ON reports(api_key_id);
CREATE INDEX IF NOT EXISTS idx_api_keys_ip_address ON api_keys(ip_address);
"""


def get_connection() -> sqlite3.Connection:
    """Create a new database connection with standard settings."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=10, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    # foreign_keys must be set per connection; journal_mode=WAL is persistent
    # and is set once in init_db() — no need to repeat it on every connection.
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db() -> None:
    """Initialize the database schema."""
    conn = get_connection()
    try:
        conn.executescript(SCHEMA)
        # Migration: add ip_address column if it doesn't exist yet
        try:
            conn.execute("ALTER TABLE api_keys ADD COLUMN ip_address TEXT")
            conn.commit()
        except sqlite3.OperationalError:
            pass  # column already exists
        # Migration: add composite index for weekly unique-key cap query (H-04 fix)
        try:
            conn.execute("CREATE INDEX IF NOT EXISTS idx_scans_skill_created ON scans(skill_id, created_at)")
            conn.commit()
        except sqlite3.OperationalError:
            pass
        # Migration: add tier rate-limit tracking columns
        try:
            conn.execute("ALTER TABLE api_keys ADD COLUMN scans_today INTEGER NOT NULL DEFAULT 0")
            conn.commit()
        except sqlite3.OperationalError:
            pass  # column already exists
        try:
            conn.execute("ALTER TABLE api_keys ADD COLUMN last_scan_date TEXT")
            conn.commit()
        except sqlite3.OperationalError:
            pass  # column already exists
        # Migration: add missing indices for rate-limit and report queries
        try:
            conn.execute("CREATE INDEX IF NOT EXISTS idx_reports_api_key_id ON reports(api_key_id)")
            conn.commit()
        except sqlite3.OperationalError:
            pass
        try:
            conn.execute("CREATE INDEX IF NOT EXISTS idx_api_keys_ip_address ON api_keys(ip_address)")
            conn.commit()
        except sqlite3.OperationalError:
            pass
        # Migration: composite index on findings(severity, scan_id) for /stats query
        try:
            conn.execute("CREATE INDEX IF NOT EXISTS idx_findings_severity_scan ON findings(severity, scan_id)")
            conn.commit()
        except sqlite3.OperationalError:
            pass
        # Migration: add note column to api_keys for labelling test/CI keys
        try:
            conn.execute("ALTER TABLE api_keys ADD COLUMN note TEXT")
            conn.commit()
        except sqlite3.OperationalError:
            pass  # column already exists
        # Migration: skill_url on skills (used for crucible re-analysis)
        try:
            conn.execute("ALTER TABLE skills ADD COLUMN skill_url TEXT")
            conn.commit()
        except sqlite3.OperationalError:
            pass  # column already exists
        # Migration: crucible integration columns on scans
        for col_sql in [
            "ALTER TABLE scans ADD COLUMN crucible_status TEXT NOT NULL DEFAULT 'skipped'",
            "ALTER TABLE scans ADD COLUMN crucible_score REAL",
            "ALTER TABLE scans ADD COLUMN crucible_verdict TEXT",
        ]:
            try:
                conn.execute(col_sql)
                conn.commit()
            except sqlite3.OperationalError:
                pass  # column already exists
        # Migration: add context column to findings (regex context-aware suppression)
        try:
            conn.execute("ALTER TABLE findings ADD COLUMN context TEXT")
            conn.commit()
        except sqlite3.OperationalError:
            pass  # column already exists
        # Migration: crucible_findings table + indices
        try:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS crucible_findings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    scan_id INTEGER NOT NULL REFERENCES scans(id),
                    composite_hash TEXT NOT NULL,
                    syscall TEXT,
                    target TEXT,
                    severity TEXT CHECK (severity IN ('critical', 'high', 'medium', 'low')),
                    description TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
                )"""
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_crucible_findings_scan ON crucible_findings(scan_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_crucible_findings_hash ON crucible_findings(composite_hash)")
            conn.commit()
        except sqlite3.OperationalError:
            pass
        # Migration: add provider and agent columns to skills
        for col_sql in [
            "ALTER TABLE skills ADD COLUMN provider TEXT",
            "ALTER TABLE skills ADD COLUMN agent TEXT",
        ]:
            try:
                conn.execute(col_sql)
                conn.commit()
            except sqlite3.OperationalError:
                pass  # column already exists
        # Expire stale certifications: set status='expired' for active certs whose
        # expires_at is in the past. Keeps the DB semantically correct so admin
        # queries on status='active' always reflect reality (DADOS-03 fix).
        conn.execute(
            """UPDATE certifications
               SET status = 'expired'
               WHERE status = 'active'
                 AND expires_at IS NOT NULL
                 AND expires_at < strftime('%Y-%m-%d', 'now')"""
        )
        conn.commit()
    finally:
        conn.close()


class _ConnectionPool:
    """Thread-safe SQLite connection pool — reuses connections across requests.

    Each uvicorn worker process gets its own pool instance (module-level global).
    Connections are lazily created up to max_size, then callers block until one
    is returned. Connections are rolled back before reuse to ensure clean state.
    """

    def __init__(self, max_size: int = 8):
        self._pool: queue.Queue[sqlite3.Connection] = queue.Queue(maxsize=max_size)
        self._max_size = max_size
        self._size = 0
        self._lock = threading.Lock()

    def acquire(self) -> sqlite3.Connection:
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            with self._lock:
                if self._size < self._max_size:
                    self._size += 1
                    return get_connection()
            return self._pool.get(timeout=10)

    def release(self, conn: sqlite3.Connection) -> None:
        try:
            conn.rollback()  # no-op if already committed; clears stale transactions
        except Exception:
            self._discard(conn)
            return
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            self._discard(conn)

    def _discard(self, conn: sqlite3.Connection) -> None:
        try:
            conn.close()
        except Exception:
            pass
        with self._lock:
            self._size -= 1


_pool = _ConnectionPool(max_size=8)


class TTLCache:
    """Thread-safe in-memory cache with per-key TTL expiration."""

    def __init__(self, ttl: int = 30):
        self._data: dict = {}
        self._ttl = ttl
        self._lock = threading.Lock()

    def get(self, key: str):
        with self._lock:
            entry = self._data.get(key)
            if entry and time.monotonic() - entry[1] < self._ttl:
                return entry[0]
        return None

    def set(self, key: str, value) -> None:
        with self._lock:
            self._data[key] = (value, time.monotonic())

    def delete(self, key: str) -> None:
        with self._lock:
            self._data.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()


# Shared cache instances — imported by routers for reads and write-path invalidation.
# Per-process (each uvicorn worker has its own cache), TTL bounds max staleness.
verify_cache = TTLCache(ttl=15)
stats_cache = TTLCache(ttl=30)


def get_db():
    """FastAPI dependency — acquires a pooled connection and releases it after use."""
    conn = _pool.acquire()
    try:
        yield conn
    finally:
        _pool.release(conn)
