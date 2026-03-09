"""Tests for lib/formatter.py — scoring, risk levels, output formatting."""

from lib.formatter import (
    compute_score,
    format_check_output,
    format_skill_result,
    risk_level,
    to_json,
)

# ── compute_score ─────────────────────────────────────────────────────────────


def test_score_no_findings():
    assert compute_score([]) == 100


def test_score_no_findings_no_code():
    # file_count=0 → capped at 70
    assert compute_score([], file_count=0) == 70


def test_score_deductions():
    findings = [
        {"severity": "critical"},  # -25
        {"severity": "high"},  # -10
        {"severity": "medium"},  # -5
        {"severity": "low"},  # -2
    ]
    assert compute_score(findings) == 100 - 25 - 10 - 5 - 2


def test_score_clamps_to_zero():
    findings = [{"severity": "critical"}] * 10  # -250
    assert compute_score(findings) == 0


def test_score_unknown_severity_uses_low():
    findings = [{"severity": "unknown"}]
    assert compute_score(findings) == 98  # -2 (low default)


def test_score_skips_pattern_definition_context():
    """Findings with context='pattern_definition' are excluded from score."""
    findings = [
        {"severity": "critical", "category": "shell", "context": "pattern_definition"},
        {"severity": "high", "category": "network"},
    ]
    # Only the high finding (-10) should count; critical is skipped
    assert compute_score(findings) == 90


# ── risk_level ────────────────────────────────────────────────────────────────


def test_risk_level_safe():
    assert risk_level(100) == "safe"
    assert risk_level(80) == "safe"


def test_risk_level_caution():
    assert risk_level(79) == "caution"
    assert risk_level(50) == "caution"


def test_risk_level_danger():
    assert risk_level(49) == "danger"
    assert risk_level(0) == "danger"


# ── format_skill_result ───────────────────────────────────────────────────────


def test_format_skill_result_structure():
    result = format_skill_result(
        name="my-skill",
        path="/path/to/skill",
        composite_hash="abc123",
        file_hashes={"main.py": "deadbeef"},
        findings=[],
        frontmatter={"version": "1.0"},
    )
    assert result["name"] == "my-skill"
    assert result["composite_hash"] == "sha256:abc123"
    assert result["file_count"] == 1
    assert result["score"] == 100
    assert result["risk_level"] == "safe"
    assert result["findings"] == []
    assert result["frontmatter"] == {"version": "1.0"}


def test_format_skill_result_score_from_findings():
    findings = [{"severity": "critical", "category": "shell", "description": "x", "file": "f.py", "line": 1}]
    result = format_skill_result(
        name="bad-skill",
        path="/path",
        composite_hash="abc",
        file_hashes={"f.py": "hash"},
        findings=findings,
        frontmatter={},
    )
    assert result["score"] == 75  # 100 - 25
    assert result["risk_level"] == "caution"  # 75 < 80


# ── format_check_output ───────────────────────────────────────────────────────


def test_format_check_output_has_post_install_verify():
    result = format_skill_result("s", "/p", "abc", {"f.py": "h"}, [], {})
    output = format_check_output("https://github.com/user/s", result)
    assert output["type"] == "check"
    assert "post_install_verify" in output
    piv = output["post_install_verify"]
    assert piv["skill_name"] == "s"
    assert piv["expected_hash"] == "sha256:abc"
    assert "composite_hash" in piv["instruction"]


# ── to_json ───────────────────────────────────────────────────────────────────


def test_to_json_valid():
    import json

    result = to_json({"key": "value"})
    parsed = json.loads(result)
    assert parsed["key"] == "value"


def test_to_json_unicode():
    result = to_json({"msg": "héllo"})
    assert "héllo" in result
