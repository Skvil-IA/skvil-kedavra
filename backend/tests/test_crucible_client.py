"""Tests for the crucible HTTP client (app/clients/crucible.py)."""

import urllib.error
from unittest.mock import MagicMock, patch

from app.clients.crucible import _probe_repo


def test_probe_github_404_returns_false():
    """GitHub repo returning 404 should return False (repo not found)."""
    with patch("app.clients.crucible.urllib.request.urlopen") as mock:
        mock.side_effect = urllib.error.HTTPError("https://github.com/x/y", 404, "Not Found", {}, None)
        assert _probe_repo("https://github.com/nonexistent/repo") is False


def test_probe_github_200_returns_true():
    """Accessible GitHub repo should return True."""
    with patch("app.clients.crucible.urllib.request.urlopen") as mock:
        resp = MagicMock()
        resp.status = 200
        resp.__enter__ = MagicMock(return_value=resp)
        resp.__exit__ = MagicMock(return_value=False)
        mock.return_value = resp
        assert _probe_repo("https://github.com/valid/repo") is True


def test_probe_non_github_skips():
    """Non-GitHub URLs should skip the probe and return True."""
    with patch("app.clients.crucible.urllib.request.urlopen") as mock:
        assert _probe_repo("https://clawhub.ai/user/skill") is True
        assert _probe_repo("https://gitlab.com/user/project") is True
        mock.assert_not_called()


def test_probe_timeout_returns_true():
    """Network timeout should fail open (return True, let Crucible try)."""
    with patch("app.clients.crucible.urllib.request.urlopen") as mock:
        mock.side_effect = TimeoutError("Connection timed out")
        assert _probe_repo("https://github.com/some/repo") is True


def test_probe_github_403_returns_true():
    """403 (rate-limited or private) should fail open — let Crucible try."""
    with patch("app.clients.crucible.urllib.request.urlopen") as mock:
        mock.side_effect = urllib.error.HTTPError("https://github.com/x/y", 403, "Forbidden", {}, None)
        assert _probe_repo("https://github.com/private/repo") is True


def test_probe_github_429_returns_true():
    """429 (rate-limited) should fail open."""
    with patch("app.clients.crucible.urllib.request.urlopen") as mock:
        mock.side_effect = urllib.error.HTTPError("https://github.com/x/y", 429, "Too Many Requests", {}, None)
        assert _probe_repo("https://github.com/any/repo") is True


def test_probe_strips_git_suffix():
    """URL with .git suffix should probe the clean repo URL."""
    with patch("app.clients.crucible.urllib.request.urlopen") as mock:
        mock.side_effect = urllib.error.HTTPError("https://github.com/x/y", 404, "Not Found", {}, None)
        assert _probe_repo("https://github.com/owner/repo.git") is False
        req = mock.call_args[0][0]
        assert req.full_url == "https://github.com/owner/repo"


def test_probe_deep_github_path():
    """GitHub URL with extra path segments should still extract owner/repo."""
    with patch("app.clients.crucible.urllib.request.urlopen") as mock:
        resp = MagicMock()
        resp.status = 200
        resp.__enter__ = MagicMock(return_value=resp)
        resp.__exit__ = MagicMock(return_value=False)
        mock.return_value = resp
        assert _probe_repo("https://github.com/owner/repo/tree/main/sub") is True
        req = mock.call_args[0][0]
        assert req.full_url == "https://github.com/owner/repo"
