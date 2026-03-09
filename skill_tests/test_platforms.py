"""Tests for lib/platforms.py — multi-platform skill directory registry."""

from pathlib import Path

from lib.platforms import (
    PLATFORM_NAMES,
    PLATFORMS,
    describe_search_dirs,
    get_search_dirs,
    is_local_source,
    load_disabled_platforms,
)

# ── Registry completeness ────────────────────────────────────────────────────


def test_registry_has_seven_platforms():
    assert len(PLATFORMS) == 7


def test_registry_required_keys():
    for p in PLATFORMS:
        assert "name" in p
        assert "global_dirs" in p
        assert "project_dirs" in p
        assert isinstance(p["global_dirs"], list)
        assert isinstance(p["project_dirs"], list)


def test_platform_names_matches_registry():
    names = {p["name"] for p in PLATFORMS}
    assert names == PLATFORM_NAMES


def test_openclaw_is_first():
    assert PLATFORMS[0]["name"] == "openclaw"


# ── load_disabled_platforms ──────────────────────────────────────────────────


def test_disabled_empty_by_default(monkeypatch):
    monkeypatch.delenv("SKVIL_DISABLED_PLATFORMS", raising=False)
    # Point config to nonexistent path
    monkeypatch.setattr("lib.platforms._CONFIG_PATH", "/nonexistent/config")
    result = load_disabled_platforms()
    assert result == frozenset()


def test_disabled_from_env(monkeypatch):
    monkeypatch.setenv("SKVIL_DISABLED_PLATFORMS", "copilot,cursor")
    result = load_disabled_platforms()
    assert result == {"copilot", "cursor"}


def test_disabled_ignores_unknown(monkeypatch):
    monkeypatch.setenv("SKVIL_DISABLED_PLATFORMS", "copilot,foobar,cursor")
    result = load_disabled_platforms()
    assert result == {"copilot", "cursor"}
    assert "foobar" not in result


def test_disabled_from_config_file(tmp_path, monkeypatch):
    monkeypatch.delenv("SKVIL_DISABLED_PLATFORMS", raising=False)
    cfg = tmp_path / "config"
    cfg.write_text("disabled_platforms=claude,codex\n")
    monkeypatch.setattr("lib.platforms._CONFIG_PATH", str(cfg))
    result = load_disabled_platforms()
    assert result == {"claude", "codex"}


def test_disabled_env_overrides_config(tmp_path, monkeypatch):
    cfg = tmp_path / "config"
    cfg.write_text("disabled_platforms=claude\n")
    monkeypatch.setattr("lib.platforms._CONFIG_PATH", str(cfg))
    monkeypatch.setenv("SKVIL_DISABLED_PLATFORMS", "cursor")
    result = load_disabled_platforms()
    assert result == {"cursor"}


def test_disabled_empty_string(monkeypatch):
    monkeypatch.setenv("SKVIL_DISABLED_PLATFORMS", "  ")
    monkeypatch.setattr("lib.platforms._CONFIG_PATH", "/nonexistent/config")
    result = load_disabled_platforms()
    assert result == frozenset()


# ── get_search_dirs ──────────────────────────────────────────────────────────


def _isolate_dirs(tmp_path, monkeypatch):
    """Isolate get_search_dirs from real home/CWD."""
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    monkeypatch.setattr(Path, "home", staticmethod(lambda: fake_home))
    monkeypatch.chdir(tmp_path)
    return fake_home


def test_search_dirs_only_existing(tmp_path, monkeypatch):
    fake_home = _isolate_dirs(tmp_path, monkeypatch)
    # Create only openclaw global dir
    (fake_home / ".openclaw" / "skills").mkdir(parents=True)
    result = get_search_dirs()
    assert len(result) == 1
    assert result[0][1] == "openclaw:global"


def test_search_dirs_respects_disabled(tmp_path, monkeypatch):
    fake_home = _isolate_dirs(tmp_path, monkeypatch)
    (fake_home / ".openclaw" / "skills").mkdir(parents=True)
    (fake_home / ".claude" / "skills").mkdir(parents=True)
    result = get_search_dirs(disabled=frozenset({"openclaw"}))
    sources = [src for _, src in result]
    assert "openclaw:global" not in sources
    assert "claude:global" in sources


def test_search_dirs_global_before_project(tmp_path, monkeypatch):
    fake_home = _isolate_dirs(tmp_path, monkeypatch)
    # Create openclaw global and project dirs
    (fake_home / ".openclaw" / "skills").mkdir(parents=True)
    (tmp_path / "skills").mkdir()
    result = get_search_dirs()
    sources = [src for _, src in result]
    assert sources.index("openclaw:global") < sources.index("openclaw:project")


def test_search_dirs_multiple_platforms(tmp_path, monkeypatch):
    fake_home = _isolate_dirs(tmp_path, monkeypatch)
    (fake_home / ".openclaw" / "skills").mkdir(parents=True)
    (fake_home / ".claude" / "skills").mkdir(parents=True)
    (tmp_path / ".codex" / "skills").mkdir(parents=True)
    result = get_search_dirs()
    sources = [src for _, src in result]
    assert "openclaw:global" in sources
    assert "claude:global" in sources
    assert "codex:project" in sources


def test_search_dirs_empty_when_nothing_exists(tmp_path, monkeypatch):
    _isolate_dirs(tmp_path, monkeypatch)
    result = get_search_dirs()
    assert result == []


# ── is_local_source ──────────────────────────────────────────────────────────


def test_is_local_source_project():
    assert is_local_source("openclaw:project") is True
    assert is_local_source("claude:project") is True


def test_is_local_source_global():
    assert is_local_source("openclaw:global") is False
    assert is_local_source("claude:global") is False


def test_is_local_source_legacy():
    assert is_local_source("local") is True


def test_is_local_source_extra():
    assert is_local_source("extra") is False


# ── describe_search_dirs ─────────────────────────────────────────────────────


def test_describe_empty():
    assert describe_search_dirs([]) == "(no skill directories found)"


def test_describe_single():
    dirs = [(Path("/home/user/.openclaw/skills"), "openclaw:global")]
    result = describe_search_dirs(dirs)
    assert ".openclaw/skills" in result


def test_describe_multiple():
    dirs = [
        (Path("/home/user/.openclaw/skills"), "openclaw:global"),
        (Path("/proj/skills"), "openclaw:project"),
    ]
    result = describe_search_dirs(dirs)
    assert ", " in result
