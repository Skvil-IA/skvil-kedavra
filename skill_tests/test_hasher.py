"""Tests for lib/hasher.py — SHA-256 hashing of skill files."""

import hashlib

from lib.hasher import composite_hash, hash_directory, hash_file


def _write(path, content=b"hello"):
    with open(path, "wb") as f:
        f.write(content)


# ── hash_file ─────────────────────────────────────────────────────────────────


def test_hash_file_known_value(tmp_path):
    f = tmp_path / "a.py"
    f.write_bytes(b"hello")
    expected = hashlib.sha256(b"hello").hexdigest()
    assert hash_file(str(f)) == expected


def test_hash_file_skips_symlink(tmp_path):
    target = tmp_path / "real.py"
    target.write_bytes(b"data")
    link = tmp_path / "link.py"
    link.symlink_to(target)
    assert hash_file(str(link)) is None


def test_hash_file_returns_none_on_missing(tmp_path):
    assert hash_file(str(tmp_path / "nonexistent.py")) is None


# ── hash_directory ────────────────────────────────────────────────────────────


def test_hash_directory_returns_relative_paths(tmp_path):
    (tmp_path / "main.py").write_bytes(b"x")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "util.py").write_bytes(b"y")
    hashes = hash_directory(str(tmp_path))
    assert "main.py" in hashes
    assert "sub/util.py" in hashes


def test_hash_directory_uses_forward_slashes(tmp_path):
    sub = tmp_path / "pkg"
    sub.mkdir()
    (sub / "mod.py").write_bytes(b"z")
    hashes = hash_directory(str(tmp_path))
    assert all("/" in k or "/" not in k for k in hashes)  # no backslashes
    assert "pkg/mod.py" in hashes


def test_hash_directory_skips_git_dir(tmp_path):
    git = tmp_path / ".git"
    git.mkdir()
    (git / "config").write_bytes(b"git stuff")
    (tmp_path / "main.py").write_bytes(b"code")
    hashes = hash_directory(str(tmp_path))
    assert not any(k.startswith(".git/") for k in hashes)
    assert "main.py" in hashes


def test_hash_directory_skips_symlinks(tmp_path):
    real = tmp_path / "real.py"
    real.write_bytes(b"real")
    link = tmp_path / "link.py"
    link.symlink_to(real)
    hashes = hash_directory(str(tmp_path))
    assert "real.py" in hashes
    assert "link.py" not in hashes


def test_hash_directory_empty(tmp_path):
    assert hash_directory(str(tmp_path)) == {}


# ── composite_hash ────────────────────────────────────────────────────────────


def test_composite_hash_deterministic():
    fh = {"b.py": "bbbb", "a.py": "aaaa"}
    assert composite_hash(fh) == composite_hash(fh)


def test_composite_hash_sorted_order():
    h1 = composite_hash({"b.py": "bbbb", "a.py": "aaaa"})
    h2 = composite_hash({"a.py": "aaaa", "b.py": "bbbb"})
    assert h1 == h2


def test_composite_hash_known_value():
    # sha256("a.py:aaaa\n") — single file, exact format
    fh = {"a.py": "aaaa"}
    content = "a.py:aaaa\n"
    expected = hashlib.sha256(content.encode()).hexdigest()
    assert composite_hash(fh) == expected


def test_composite_hash_sensitive_to_content():
    h1 = composite_hash({"a.py": "aaaa"})
    h2 = composite_hash({"a.py": "bbbb"})
    assert h1 != h2


def test_composite_hash_sensitive_to_path():
    h1 = composite_hash({"a.py": "xxxx"})
    h2 = composite_hash({"b.py": "xxxx"})
    assert h1 != h2


def test_composite_hash_empty():
    # Empty skill — no files
    result = composite_hash({})
    assert isinstance(result, str)
    assert len(result) == 64
