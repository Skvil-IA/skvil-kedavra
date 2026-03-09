"""Pydantic models mirroring client data structures."""

import json
import re
from datetime import date
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, field_validator

# --- Enums (match client's patterns.py and formatter.py) ---


class Severity(str, Enum):
    critical = "critical"
    high = "high"
    medium = "medium"
    low = "low"


class RiskLevel(str, Enum):
    safe = "safe"
    caution = "caution"
    danger = "danger"


class Category(str, Enum):
    network = "network"
    credentials = "credentials"
    shell = "shell"
    file_access = "file_access"
    obfuscation = "obfuscation"
    deserialization = "deserialization"
    native_code = "native_code"
    reverse_shell = "reverse_shell"
    prompt_injection = "prompt_injection"
    environment = "environment"
    metadata = "metadata"


class KeyTier(str, Enum):
    free = "free"
    premium = "premium"
    platform = "platform"


class CertLevel(str, Enum):
    V1 = "V1"
    V2 = "V2"
    V3 = "V3"
    Gold = "Gold"


class CertStatus(str, Enum):
    active = "active"
    revoked = "revoked"
    expired = "expired"


class ReportStatus(str, Enum):
    pending = "pending"
    reviewed = "reviewed"
    confirmed = "confirmed"
    dismissed = "dismissed"


# --- Request/Response Models ---


class Finding(BaseModel):
    severity: Severity
    category: Category
    description: str = Field(..., max_length=1000)
    file: str = Field(..., max_length=500)
    line: Optional[int] = None
    context: Optional[str] = Field(None, max_length=50)


class ScanSubmission(BaseModel):
    name: str = Field(..., max_length=256)
    composite_hash: str = Field(..., pattern=r"^sha256:[a-f0-9]{64}$")
    file_count: int = Field(..., ge=0, le=10000)
    file_hashes: dict[str, str]
    score: int = Field(..., ge=0, le=100)
    risk_level: RiskLevel
    findings: list[Finding] = Field(default_factory=list, max_length=500)
    frontmatter: dict = Field(default_factory=dict)
    skill_url: Optional[str] = Field(
        None, max_length=512, pattern=r"^https://(github\.com|gitlab\.com|clawhub\.ai)/[^/]+/[^/].*$"
    )
    provider: Optional[str] = Field(None, max_length=50)
    agent: Optional[str] = Field(None, max_length=50)

    @field_validator("file_hashes")
    @classmethod
    def validate_file_hashes(cls, v):
        if len(v) > 10000:
            raise ValueError("file_hashes exceeds maximum of 10000 entries")
        hash_re = re.compile(r"^[a-f0-9]{64}$")
        for key, val in v.items():
            if len(key) > 500:
                raise ValueError("file_hashes key too long")
            if not hash_re.match(val):
                raise ValueError(f"file_hashes value is not a valid SHA-256 hash: {key}")
        return v

    @field_validator("frontmatter")
    @classmethod
    def validate_frontmatter(cls, v):
        if len(json.dumps(v)) > 50000:
            raise ValueError("frontmatter exceeds maximum size")
        return v


class ScanResponse(BaseModel):
    scan_id: int
    reputation_score: float
    total_scans: int
    certification: Optional[str] = None


class VerifyRequest(BaseModel):
    composite_hash: str = Field(..., pattern=r"^sha256:[a-f0-9]{64}$")


class CrucibleVerifyData(BaseModel):
    """Crucible analysis summary returned in GET /verify response."""

    status: str  # clean | suspicious | malicious
    score: float
    certified: bool
    behavioral_findings: list[dict]
    analyzed_at: Optional[str] = None


class VerifyResponse(BaseModel):
    known: bool
    reputation_score: Optional[float] = None
    total_scans: Optional[int] = None
    certification: Optional[str] = None
    risk_summary: Optional[dict] = None
    confirmed_malicious: bool = False
    crucible: Optional[CrucibleVerifyData] = None


class ReportSubmission(BaseModel):
    composite_hash: str = Field(..., pattern=r"^sha256:[a-f0-9]{64}$")
    reason: str = Field(..., min_length=10, max_length=1000)
    details: Optional[str] = Field(None, max_length=5000)


class ReportResponse(BaseModel):
    report_id: int
    status: ReportStatus


class ApiKeyResponse(BaseModel):
    api_key: str
    key_prefix: str
    tier: KeyTier


class HealthResponse(BaseModel):
    status: str
    database: str


class CertifyRequest(BaseModel):
    composite_hash: str = Field(..., pattern=r"^sha256:[a-f0-9]{64}$")
    level: CertLevel
    expires_at: Optional[str] = None
    notes: Optional[str] = Field(None, max_length=1000)

    @field_validator("expires_at")
    @classmethod
    def validate_expires_at(cls, v):
        if v is None:
            return v
        try:
            date.fromisoformat(v)
        except ValueError as e:
            raise ValueError("expires_at must be a valid ISO date (YYYY-MM-DD)") from e
        return v


class CertificationDetail(BaseModel):
    composite_hash: str
    level: CertLevel
    status: CertStatus
    certified_at: str
    expires_at: Optional[str] = None
    notes: Optional[str] = None


class ReportDetail(BaseModel):
    id: int
    skill_name: str
    skill_composite_hash: str
    reason: str
    details: Optional[str] = None
    status: ReportStatus
    created_at: str
    reviewed_at: Optional[str] = None


class ReportStatusUpdate(BaseModel):
    status: ReportStatus

    @field_validator("status")
    @classmethod
    def not_pending(cls, v):
        if v == ReportStatus.pending:
            raise ValueError("Cannot set status to pending")
        return v


class StatsResponse(BaseModel):
    total: int
    trusted: int
    critical: int
    certified: int
    verifiable: int


class CertifiedSkillPublic(BaseModel):
    name: str
    composite_hash: str
    level: CertLevel
    reputation_score: float
    certified_at: str
    total_scans: int


class CatalogSkillPublic(BaseModel):
    name: str
    composite_hash: str
    level: CertLevel
    reputation_score: float
    certified_at: str
    total_scans: int
    skill_url: Optional[str] = None
    provider: Optional[str] = None
    agent: Optional[str] = None
    file_count: int = 0
    author: Optional[str] = None
    version: Optional[str] = None
    description: Optional[str] = None


# ── Admin panel response models ──────────────────────────────────────────────


class AdminSkillRow(BaseModel):
    id: int
    name: str
    composite_hash: str
    reputation_score: float
    total_scans: int
    file_count: int
    skill_url: Optional[str] = None
    provider: Optional[str] = None
    agent: Optional[str] = None
    certification: Optional[str] = None
    crucible_status: Optional[str] = None  # lifecycle status of latest scan
    crucible_verdict: Optional[str] = None  # clean | suspicious | malicious
    created_at: str
    updated_at: str


class AdminKeyRow(BaseModel):
    id: int
    key_prefix: str
    tier: str
    ip_address: Optional[str] = None
    scans_today: int
    last_scan_date: Optional[str] = None
    created_at: str
    is_active: bool
    total_scans: int


class AdminScanRow(BaseModel):
    id: int
    skill_name: str
    skill_hash: str
    score: int
    risk_level: str
    finding_count: int
    key_prefix: Optional[str] = None
    key_tier: Optional[str] = None
    crucible_status: str = "skipped"
    crucible_score: Optional[float] = None
    crucible_verdict: Optional[str] = None
    created_at: str


class MaintenanceStatus(BaseModel):
    enabled: bool


# ── Crucible integration models ───────────────────────────────────────────────


class BehavioralFinding(BaseModel):
    """A single behavioral observation from the crucible sandbox."""

    syscall: Optional[str] = Field(None, max_length=100)
    target: Optional[str] = Field(None, max_length=512)
    severity: str = Field("medium", pattern=r"^(critical|high|medium|low)$")
    description: str = Field(..., max_length=1000)


class CrucibleCallback(BaseModel):
    """Payload crucible POSTs to /crucible/callback after analysis completes.

    composite_hash is None when crucible reports a pipeline error — in that case
    kedavra marks the scan as 'error' without updating EMA or certification.
    """

    scan_id: int
    composite_hash: Optional[str] = Field(None, pattern=r"^sha256:[a-f0-9]{64}$")
    status: str = Field(..., pattern=r"^(clean|suspicious|malicious|error)$")
    behavioral_findings: list[BehavioralFinding] = Field(default_factory=list, max_length=200)
    certified: bool = False
    crucible_score: float = Field(..., ge=0, le=100)
    sandbox_duration_ms: int = Field(..., ge=0)


class CrucibleCallbackResponse(BaseModel):
    accepted: bool
    scan_id: int
