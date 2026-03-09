"""Tests for Pydantic model validation."""

import pytest
from app.models import ScanSubmission

VALID_HASH = "sha256:" + "a" * 64


def _base_payload(**overrides):
    payload = {
        "name": "test-skill",
        "composite_hash": VALID_HASH,
        "file_count": 1,
        "file_hashes": {"main.py": "a" * 64},
        "score": 80,
        "risk_level": "safe",
        "findings": [],
        "frontmatter": {},
    }
    payload.update(overrides)
    return payload


def test_valid_scan_submission():
    s = ScanSubmission(**_base_payload())
    assert s.name == "test-skill"
    assert s.composite_hash == VALID_HASH


def test_invalid_hash_format():
    with pytest.raises(ValueError):
        ScanSubmission(**_base_payload(composite_hash="bad-hash"))


def test_invalid_hash_missing_prefix():
    with pytest.raises(ValueError):
        ScanSubmission(**_base_payload(composite_hash="a" * 64))


def test_invalid_file_hash_value():
    with pytest.raises(ValueError):
        ScanSubmission(**_base_payload(file_hashes={"main.py": "not-a-sha256"}))


def test_file_hash_key_too_long():
    with pytest.raises(ValueError):
        ScanSubmission(**_base_payload(file_hashes={"x" * 501: "a" * 64}))


def test_score_too_high():
    with pytest.raises(ValueError):
        ScanSubmission(**_base_payload(score=150))


def test_score_negative():
    with pytest.raises(ValueError):
        ScanSubmission(**_base_payload(score=-1))


def test_invalid_risk_level():
    with pytest.raises(ValueError):
        ScanSubmission(**_base_payload(risk_level="unknown"))


def test_invalid_finding_severity():
    with pytest.raises(ValueError):
        ScanSubmission(
            **_base_payload(
                findings=[
                    {
                        "severity": "extreme",
                        "category": "shell",
                        "description": "test",
                        "file": "a.py",
                    }
                ]
            )
        )


def test_invalid_finding_category():
    with pytest.raises(ValueError):
        ScanSubmission(
            **_base_payload(
                findings=[
                    {
                        "severity": "high",
                        "category": "unknown_category",
                        "description": "test",
                        "file": "a.py",
                    }
                ]
            )
        )
