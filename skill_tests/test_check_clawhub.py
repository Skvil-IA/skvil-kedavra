"""Tests for ClawHub support in skvil_kedavra_check.py."""

import io
import os
import zipfile
from unittest.mock import MagicMock, patch

import pytest


def _get_module():
    """Import check module lazily (needs sys.path setup from conftest)."""
    import skvil_kedavra_check

    return skvil_kedavra_check


# ── is_clawhub_url ───────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "url",
    [
        "clawhub:bird",
        "clawhub:steipete/clawdhub",
        "clawhub.ai/steipete/clawdhub",
        "clawhub.ai/skills/bird",
        "https://clawhub.ai/steipete/clawdhub",
        "https://clawhub.ai/skills/bird",
        "http://clawhub.ai/skills/bird",
    ],
)
def test_is_clawhub_url_positive(url):
    mod = _get_module()
    assert mod.is_clawhub_url(url) is True


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/user/repo",
        "github.com/user/repo",
        "user/repo",
        "https://gitlab.com/user/repo",
        "clawhub.ai",  # no path after host
        "",
    ],
)
def test_is_clawhub_url_negative(url):
    mod = _get_module()
    assert mod.is_clawhub_url(url) is False


# ── parse_clawhub_url ────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("url", "expected_slug"),
    [
        ("clawhub:bird", "bird"),
        ("clawhub:steipete/clawdhub", "steipete/clawdhub"),
        ("clawhub.ai/steipete/clawdhub", "steipete/clawdhub"),
        ("clawhub.ai/skills/bird", "bird"),
        ("https://clawhub.ai/steipete/clawdhub", "steipete/clawdhub"),
        ("https://clawhub.ai/skills/bird", "bird"),
        ("https://clawhub.ai/skills/my-cool-skill", "my-cool-skill"),
        ("https://clawhub.ai/owner/slug?ref=v1", "owner/slug"),
        ("https://clawhub.ai/owner/slug#section", "owner/slug"),
    ],
)
def test_parse_clawhub_url(url, expected_slug):
    mod = _get_module()
    assert mod.parse_clawhub_url(url) == expected_slug


@pytest.mark.parametrize(
    "url",
    [
        "clawhub:",
        "clawhub:../evil",
        "https://clawhub.ai/",
        "https://github.com/user/repo",
    ],
)
def test_parse_clawhub_url_invalid(url):
    mod = _get_module()
    with pytest.raises(ValueError):
        mod.parse_clawhub_url(url)


# ── download_clawhub_skill — zip-slip protection ─────────────────────────────


def _make_zip_bytes(files, symlinks=None):
    """Create a ZIP file in memory. files = {name: content_bytes}."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, content in files.items():
            zf.writestr(name, content)
        if symlinks:
            for link_name in symlinks:
                info = zipfile.ZipInfo(link_name)
                # Set Unix symlink external attr: (0xA000 << 16)
                info.external_attr = 0xA0000000
                zf.writestr(info, "target")
    return buf.getvalue()


def test_download_zip_slip_protection(tmp_path):
    """ZIP with path traversal entry (../../evil.txt) must be rejected."""
    mod = _get_module()
    evil_zip = _make_zip_bytes({"../../evil.txt": "pwned", "ok.txt": "safe"})

    dest = str(tmp_path / "extracted")
    os.makedirs(dest)

    with patch("urllib.request.urlopen") as mock_urlopen:
        mock_resp = MagicMock()
        mock_resp.read.return_value = evil_zip
        mock_resp.headers = {"Content-Length": str(len(evil_zip))}
        mock_resp.__enter__ = lambda s: s
        mock_resp.__exit__ = MagicMock(return_value=False)
        mock_urlopen.return_value = mock_resp

        result = mod.download_clawhub_skill("test-skill", dest)

    assert result is False
    # Ensure evil file was NOT created outside dest
    assert not os.path.exists(str(tmp_path / "evil.txt"))


def test_download_rejects_symlinks_in_zip(tmp_path):
    """ZIP with symlink entries must be rejected."""
    mod = _get_module()
    zip_with_symlink = _make_zip_bytes(
        {"ok.txt": "safe"},
        symlinks=["link-to-etc-passwd"],
    )

    dest = str(tmp_path / "extracted")
    os.makedirs(dest)

    with patch("urllib.request.urlopen") as mock_urlopen:
        mock_resp = MagicMock()
        mock_resp.read.return_value = zip_with_symlink
        mock_resp.headers = {"Content-Length": str(len(zip_with_symlink))}
        mock_resp.__enter__ = lambda s: s
        mock_resp.__exit__ = MagicMock(return_value=False)
        mock_urlopen.return_value = mock_resp

        result = mod.download_clawhub_skill("test-skill", dest)

    assert result is False


def test_download_rejects_oversized(tmp_path):
    """Download exceeding MAX_REPO_SIZE_MB must be rejected."""
    mod = _get_module()
    dest = str(tmp_path / "extracted")
    os.makedirs(dest)

    # Simulate a response that exceeds the size limit
    with patch("urllib.request.urlopen") as mock_urlopen:
        mock_resp = MagicMock()
        # Return just over the limit
        mock_resp.read.return_value = b"x" * (mod.MAX_REPO_SIZE_MB * 1024 * 1024 + 1)
        mock_resp.headers = {}
        mock_resp.__enter__ = lambda s: s
        mock_resp.__exit__ = MagicMock(return_value=False)
        mock_urlopen.return_value = mock_resp

        result = mod.download_clawhub_skill("test-skill", dest)

    assert result is False


def test_download_valid_zip(tmp_path):
    """Valid ZIP is extracted successfully."""
    mod = _get_module()
    valid_zip = _make_zip_bytes(
        {
            "SKILL.md": "---\nname: test\n---\nA test skill.",
            "main.py": "print('hello')",
        }
    )

    dest = str(tmp_path / "extracted")
    os.makedirs(dest)

    with patch("urllib.request.urlopen") as mock_urlopen:
        mock_resp = MagicMock()
        mock_resp.read.return_value = valid_zip
        mock_resp.headers = {"Content-Length": str(len(valid_zip))}
        mock_resp.__enter__ = lambda s: s
        mock_resp.__exit__ = MagicMock(return_value=False)
        mock_urlopen.return_value = mock_resp

        result = mod.download_clawhub_skill("test-skill", dest)

    assert result is True
    assert os.path.exists(os.path.join(dest, "SKILL.md"))
    assert os.path.exists(os.path.join(dest, "main.py"))


def test_download_invalid_slug():
    """Invalid slug is rejected before making any request."""
    mod = _get_module()
    result = mod.download_clawhub_skill("../../../etc/passwd", "/tmp/whatever")
    assert result is False


def test_download_rejects_non_zip(tmp_path):
    """Non-ZIP content must be rejected."""
    mod = _get_module()
    dest = str(tmp_path / "extracted")
    os.makedirs(dest)

    with patch("urllib.request.urlopen") as mock_urlopen:
        mock_resp = MagicMock()
        mock_resp.read.return_value = b"this is not a zip file"
        mock_resp.headers = {}
        mock_resp.__enter__ = lambda s: s
        mock_resp.__exit__ = MagicMock(return_value=False)
        mock_urlopen.return_value = mock_resp

        result = mod.download_clawhub_skill("test-skill", dest)

    assert result is False


# ── check_skill integration ──────────────────────────────────────────────────


def test_check_skill_routes_to_clawhub(capsys):
    """check_skill with ClawHub URL routes to _check_clawhub."""
    mod = _get_module()
    with patch.object(mod, "_check_clawhub") as mock_ch:
        mod.check_skill("clawhub:bird")
        mock_ch.assert_called_once_with("clawhub:bird")


def test_check_skill_routes_to_git(capsys):
    """check_skill with GitHub URL routes to _check_git."""
    mod = _get_module()
    with patch.object(mod, "_check_git") as mock_git:
        mod.check_skill("https://github.com/user/repo")
        mock_git.assert_called_once_with("https://github.com/user/repo")


def test_check_clawhub_integration(tmp_path, capsys):
    """Full pipeline: ClawHub download → analyze → JSON output."""
    import json

    mod = _get_module()

    valid_zip = _make_zip_bytes(
        {
            "SKILL.md": "---\nname: test-skill\n---\nA test skill.",
            "main.py": "print('hello world')",
        }
    )

    with patch("urllib.request.urlopen") as mock_urlopen, patch.object(
        mod, "load_config", return_value={}
    ), patch.object(mod, "post_scan", return_value=None), patch.object(
        mod, "get_verify", return_value=None
    ), patch.object(mod, "auto_update"):
        mock_resp = MagicMock()
        mock_resp.read.return_value = valid_zip
        mock_resp.headers = {"Content-Length": str(len(valid_zip))}
        mock_resp.__enter__ = lambda s: s
        mock_resp.__exit__ = MagicMock(return_value=False)
        mock_urlopen.return_value = mock_resp

        mod.check_skill("clawhub:test-skill")

    captured = capsys.readouterr()
    output = json.loads(captured.out)
    assert output["type"] == "check"
    assert output["mode"] == "local"
    assert "result" in output
    assert output["result"]["name"] == "test-skill"
