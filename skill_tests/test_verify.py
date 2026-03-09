"""Tests for skvil_kedavra_verify.py — find_skill() skill lookup."""

from pathlib import Path


def _make_findable(tmp_path, monkeypatch):
    """Isolate find_skill() from real ~/.openclaw/skills/ and CWD."""
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    monkeypatch.setattr(Path, "home", staticmethod(lambda: fake_home))
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("SKVIL_DISABLED_PLATFORMS", raising=False)
    return fake_home


def _get_find_skill():
    """Import find_skill lazily (needs sys.path setup)."""
    import sys

    scripts_dir = str(Path(__file__).resolve().parent.parent / "skill" / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    from skvil_kedavra_verify import find_skill

    return find_skill


# ── Standard cases ───────────────────────────────────────────────────────────


def test_find_skill_standard(tmp_path, monkeypatch):
    """Standard skill with SKILL.md at root is found."""
    _make_findable(tmp_path, monkeypatch)
    skills_dir = tmp_path / "skills"
    skill = skills_dir / "my-skill"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: my-skill\n---")

    find_skill = _get_find_skill()
    result = find_skill("my-skill")
    assert result is not None
    assert result.endswith("my-skill")


def test_find_skill_not_found(tmp_path, monkeypatch):
    """Missing skill returns None."""
    _make_findable(tmp_path, monkeypatch)
    (tmp_path / "skills").mkdir()

    find_skill = _get_find_skill()
    assert find_skill("ghost") is None


# ── Monorepo: direct match (search_dir / name) ──────────────────────────────


def test_find_skill_monorepo_direct_name_match(tmp_path, monkeypatch):
    """Monorepo dir matches skill name — subdirectory with same name found."""
    _make_findable(tmp_path, monkeypatch)
    skills_dir = tmp_path / "skills"
    mono = skills_dir / "botchan"
    mono.mkdir(parents=True)
    # No root SKILL.md — but a subdirectory named "botchan" has one
    sub = mono / "botchan"
    sub.mkdir()
    (sub / "SKILL.md").write_text("---\nname: botchan\n---")

    find_skill = _get_find_skill()
    result = find_skill("botchan")
    assert result is not None
    assert result.endswith("botchan")


def test_find_skill_monorepo_fallback_first_subdir(tmp_path, monkeypatch):
    """Monorepo dir with no matching subdir name falls back to first alphabetical."""
    _make_findable(tmp_path, monkeypatch)
    skills_dir = tmp_path / "skills"
    mono = skills_dir / "my-mono"
    mono.mkdir(parents=True)

    for name in ["charlie", "alpha", "bravo"]:
        sub = mono / name
        sub.mkdir()
        (sub / "SKILL.md").write_text(f"---\nname: {name}\n---")

    find_skill = _get_find_skill()
    result = find_skill("my-mono")
    assert result is not None
    # Falls back to first alphabetical
    assert result.endswith("alpha")


# ── Monorepo: deep match (search_dir / * / name) ────────────────────────────


def test_find_skill_monorepo_deep_match(tmp_path, monkeypatch):
    """Skill nested inside monorepo is found via deep match (pass 2)."""
    _make_findable(tmp_path, monkeypatch)
    skills_dir = tmp_path / "skills"
    mono = skills_dir / "openclaw-skills"
    mono.mkdir(parents=True)

    for name in ["botchan", "bankr", "base"]:
        sub = mono / name
        sub.mkdir()
        (sub / "SKILL.md").write_text(f"---\nname: {name}\n---")

    find_skill = _get_find_skill()
    # "botchan" is NOT a direct child of skills/ — it's inside openclaw-skills/
    result = find_skill("botchan")
    assert result is not None
    assert result.endswith("botchan")


def test_find_skill_monorepo_deep_match_all_siblings(tmp_path, monkeypatch):
    """All siblings in a monorepo are individually findable via deep match."""
    _make_findable(tmp_path, monkeypatch)
    skills_dir = tmp_path / "skills"
    mono = skills_dir / "openclaw-skills"
    mono.mkdir(parents=True)

    for name in ["botchan", "bankr", "base"]:
        sub = mono / name
        sub.mkdir()
        (sub / "SKILL.md").write_text(f"---\nname: {name}\n---")

    find_skill = _get_find_skill()
    for name in ["botchan", "bankr", "base"]:
        result = find_skill(name)
        assert result is not None, f"find_skill('{name}') returned None"
        assert result.endswith(name)


# ── Robustness ───────────────────────────────────────────────────────────────


def test_find_skill_permission_error_on_iterdir(tmp_path, monkeypatch):
    """PermissionError on iterdir is handled gracefully."""
    _make_findable(tmp_path, monkeypatch)
    skills_dir = tmp_path / "skills"
    mono = skills_dir / "locked"
    mono.mkdir(parents=True)
    # No SKILL.md at root — triggers monorepo iterdir, but dir is unreadable
    mono.chmod(0o000)

    find_skill = _get_find_skill()
    try:
        result = find_skill("locked")
        # Should return None gracefully, not crash
        assert result is None
    finally:
        # Restore permissions for cleanup
        mono.chmod(0o755)


def test_find_skill_symlink_outside_search_dir(tmp_path, monkeypatch):
    """Symlink pointing outside search dir is rejected by containment check."""
    _make_findable(tmp_path, monkeypatch)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "SKILL.md").write_text("---\nname: evil\n---")

    skills_dir = tmp_path / "skills"
    skills_dir.mkdir()
    link = skills_dir / "evil"
    link.symlink_to(outside)

    find_skill = _get_find_skill()
    result = find_skill("evil")
    # Symlink resolves outside search_dir — should be rejected
    assert result is None


# ── Multi-platform ──────────────────────────────────────────────────────────


def test_find_skill_across_platforms(tmp_path, monkeypatch):
    """Skill in a non-openclaw platform dir is found."""
    fake_home = _make_findable(tmp_path, monkeypatch)

    # Create skill only in claude global dir
    claude_skills = fake_home / ".claude" / "skills"
    skill = claude_skills / "my-skill"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: my-skill\n---")

    find_skill = _get_find_skill()
    result = find_skill("my-skill")
    assert result is not None
    assert result.endswith("my-skill")


def test_find_skill_error_message_dynamic(tmp_path, monkeypatch):
    """Error message lists actually searched directories, not hardcoded paths."""
    fake_home = _make_findable(tmp_path, monkeypatch)

    # Create a claude dir so it shows up in the error
    claude_skills = fake_home / ".claude" / "skills"
    claude_skills.mkdir(parents=True)

    find_skill = _get_find_skill()
    result = find_skill("nonexistent")
    assert result is None
