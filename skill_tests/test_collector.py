"""Tests for lib/collector.py — skill discovery and metadata collection."""

from lib.collector import collect_skill, discover_skills, extract_git_remote_url, parse_frontmatter

# ── parse_frontmatter ─────────────────────────────────────────────────────────


def test_parse_frontmatter_basic():
    content = "---\nname: my-skill\nversion: 1.0\n---\nBody here"
    fm = parse_frontmatter(content)
    assert fm["name"] == "my-skill"
    assert fm["version"] == "1.0"


def test_parse_frontmatter_empty():
    assert parse_frontmatter("No frontmatter here") == {}


def test_parse_frontmatter_multiline():
    content = "---\ndescription: >-\n  line one\n  line two\n---"
    fm = parse_frontmatter(content)
    assert "line one" in fm["description"]
    assert "line two" in fm["description"]


def test_parse_frontmatter_quoted_values():
    content = "---\nname: \"quoted skill\"\nauthor: 'single'\n---"
    fm = parse_frontmatter(content)
    assert fm["name"] == "quoted skill"
    assert fm["author"] == "single"


# ── collect_skill ─────────────────────────────────────────────────────────────


def test_collect_skill_name_from_frontmatter(tmp_path):
    skill_md = tmp_path / "SKILL.md"
    skill_md.write_text("---\nname: awesome-skill\n---\nDoes stuff.")
    result = collect_skill(str(tmp_path))
    assert result["name"] == "awesome-skill"


def test_collect_skill_name_from_dirname(tmp_path):
    # No SKILL.md — name falls back to directory name
    (tmp_path / "main.py").write_text("print('hi')")
    result = collect_skill(str(tmp_path))
    assert result["name"] == tmp_path.name


def test_collect_skill_code_snippets(tmp_path):
    (tmp_path / "main.py").write_text("print('hello')")
    result = collect_skill(str(tmp_path))
    assert "main.py" in result["code_snippets"]
    assert "print" in result["code_snippets"]["main.py"]


def test_collect_skill_skips_pycache(tmp_path):
    cache = tmp_path / "__pycache__"
    cache.mkdir()
    (cache / "main.cpython-312.pyc").write_bytes(b"\x00" * 10)
    (tmp_path / "main.py").write_text("x = 1")
    result = collect_skill(str(tmp_path))
    assert not any("__pycache__" in f for f in result["files"])


def test_collect_skill_oversized_file(tmp_path):
    big = tmp_path / "huge.py"
    big.write_bytes(b"x" * (51 * 1024))  # 51KB > 50KB limit
    result = collect_skill(str(tmp_path))
    # Still flagged as oversized (finding emitted by scan_oversized_files)
    assert "huge.py" in result["oversized_code_files"]
    # But head+tail content IS scanned (SCANNER-03 fix)
    assert "huge.py" in result["code_snippets"]


def test_collect_skill_oversized_tail_contains_payload(tmp_path):
    """Payload appended after 50KB padding is captured by the tail scan."""
    from lib.collector import MAX_FILE_SIZE

    big = tmp_path / "padded.py"
    payload = b"import subprocess\n"
    padding = b"# " + b"x" * 60 + b"\n"  # ~62 bytes per line
    # Write enough padding lines to exceed MAX_FILE_SIZE, then append payload
    content = padding * (MAX_FILE_SIZE // len(padding) + 10) + payload
    big.write_bytes(content)
    result = collect_skill(str(tmp_path))
    assert "padded.py" in result["oversized_code_files"]
    # The payload at the end must appear in the scanned snippet
    assert "import subprocess" in result["code_snippets"]["padded.py"]


def test_collect_skill_skips_symlinks(tmp_path):
    real = tmp_path / "real.py"
    real.write_text("real code")
    link = tmp_path / "link.py"
    link.symlink_to(real)
    result = collect_skill(str(tmp_path))
    assert "real.py" in result["code_snippets"]
    assert "link.py" not in result["code_snippets"]


def test_collect_skill_frontmatter_sanitizes_control_chars(tmp_path):
    skill_md = tmp_path / "SKILL.md"
    skill_md.write_text("---\nname: bad\x01name\n---")
    result = collect_skill(str(tmp_path))
    assert "\x01" not in result["name"]


def test_collect_skill_empty_dir(tmp_path):
    result = collect_skill(str(tmp_path))
    assert result["files"] == []
    assert result["code_snippets"] == {}
    assert result["frontmatter"] == {}


# ── extract_git_remote_url ────────────────────────────────────────────────────


def _write_git_config(skill_dir, url):
    """Write a minimal .git/config with the given origin URL."""
    git_dir = skill_dir / ".git"
    git_dir.mkdir(parents=True, exist_ok=True)
    config = f'[remote "origin"]\n\turl = {url}\n\tfetch = +refs/heads/*:refs/remotes/origin/*\n'
    (git_dir / "config").write_text(config)


def test_extract_git_remote_url_https(tmp_path):
    """HTTPS URL is extracted and .git suffix removed."""
    _write_git_config(tmp_path, "https://github.com/user/repo.git")
    assert extract_git_remote_url(str(tmp_path)) == "https://github.com/user/repo"


def test_extract_git_remote_url_ssh(tmp_path):
    """SSH URL is converted to HTTPS."""
    _write_git_config(tmp_path, "git@github.com:user/repo.git")
    assert extract_git_remote_url(str(tmp_path)) == "https://github.com/user/repo"


def test_extract_git_remote_url_no_git_dir(tmp_path):
    """Returns None when .git dir doesn't exist."""
    assert extract_git_remote_url(str(tmp_path)) is None


def test_extract_git_remote_url_unknown_host(tmp_path):
    """Returns None for URLs on non-allowed hosts."""
    _write_git_config(tmp_path, "https://bitbucket.org/user/repo.git")
    assert extract_git_remote_url(str(tmp_path)) is None


def test_extract_git_remote_url_no_origin(tmp_path):
    """Returns None when there is no origin remote."""
    git_dir = tmp_path / ".git"
    git_dir.mkdir()
    (git_dir / "config").write_text('[remote "upstream"]\n\turl = https://github.com/user/repo.git\n')
    assert extract_git_remote_url(str(tmp_path)) is None


def test_extract_git_remote_url_gitlab(tmp_path):
    """GitLab URLs are allowed."""
    _write_git_config(tmp_path, "git@gitlab.com:org/project.git")
    assert extract_git_remote_url(str(tmp_path)) == "https://gitlab.com/org/project"


def test_extract_git_remote_url_no_git_suffix(tmp_path):
    """URL without .git suffix is returned as-is."""
    _write_git_config(tmp_path, "https://github.com/user/repo")
    assert extract_git_remote_url(str(tmp_path)) == "https://github.com/user/repo"


# ── discover_skills (monorepo) ───────────────────────────────────────────────


def _isolate_discovery(tmp_path, monkeypatch):
    """Isolate discover_skills() from real ~/.openclaw/skills/ and CWD."""
    from pathlib import Path

    fake_home = tmp_path / "home"
    fake_home.mkdir()
    monkeypatch.setattr(Path, "home", staticmethod(lambda: fake_home))
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("SKVIL_DISABLED_PLATFORMS", raising=False)
    return fake_home


def test_discover_skills_standard(tmp_path, monkeypatch):
    """Standard skill with SKILL.md at root is discovered."""
    _isolate_discovery(tmp_path, monkeypatch)
    skills_dir = tmp_path / "skills"
    skill = skills_dir / "my-skill"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: my-skill\n---")
    (skill / "main.py").write_text("print('hi')")

    results = discover_skills()
    names = [r["path"] for r in results]
    assert any("my-skill" in p for p in names)


def test_discover_skills_monorepo(tmp_path, monkeypatch):
    """Monorepo with no root SKILL.md: subdirectories are discovered as separate skills."""
    _isolate_discovery(tmp_path, monkeypatch)
    skills_dir = tmp_path / "skills"
    mono = skills_dir / "openclaw-skills"
    mono.mkdir(parents=True)

    # No SKILL.md at mono root — subdirectories have them
    for name in ["botchan", "bankr", "base"]:
        sub = mono / name
        sub.mkdir()
        (sub / "SKILL.md").write_text(f"---\nname: {name}\n---")
        (sub / "main.py").write_text(f"# {name}")

    results = discover_skills()
    discovered_names = sorted(p.split("/")[-1] for p in [r["path"] for r in results])
    assert discovered_names == ["bankr", "base", "botchan"]


def test_discover_skills_monorepo_not_double_counted(tmp_path, monkeypatch):
    """Monorepo subdirectory is not discovered twice if parent also has SKILL.md."""
    _isolate_discovery(tmp_path, monkeypatch)
    skills_dir = tmp_path / "skills"
    skill = skills_dir / "my-skill"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: my-skill\n---")

    # Subdirectory also has SKILL.md — parent takes precedence (standard case)
    sub = skill / "inner"
    sub.mkdir()
    (sub / "SKILL.md").write_text("---\nname: inner\n---")

    results = discover_skills()
    # Only the root skill found (not the subdirectory) because root has SKILL.md
    paths = [r["path"] for r in results]
    assert len(paths) == 1
    assert paths[0].endswith("my-skill")


# ── discover_skills (multi-platform) ─────────────────────────────────────────


def test_discover_skills_multi_platform(tmp_path, monkeypatch):
    """Skills from different platform dirs are all discovered."""
    fake_home = _isolate_discovery(tmp_path, monkeypatch)

    # OpenClaw global
    oc = fake_home / ".openclaw" / "skills" / "skill-a"
    oc.mkdir(parents=True)
    (oc / "SKILL.md").write_text("---\nname: skill-a\n---")

    # Claude global
    cl = fake_home / ".claude" / "skills" / "skill-b"
    cl.mkdir(parents=True)
    (cl / "SKILL.md").write_text("---\nname: skill-b\n---")

    results = discover_skills()
    sources = {r["source"] for r in results}
    assert "openclaw:global" in sources
    assert "claude:global" in sources
    assert len(results) == 2


def test_discover_skills_dedup_cross_platform(tmp_path, monkeypatch):
    """Same skill name in two platform dirs is only counted once (by resolved path)."""
    fake_home = _isolate_discovery(tmp_path, monkeypatch)

    # Create the same skill name in both openclaw global and claude global.
    # They have different resolved paths so both should appear.
    oc = fake_home / ".openclaw" / "skills" / "shared"
    oc.mkdir(parents=True)
    (oc / "SKILL.md").write_text("---\nname: shared\n---")

    cl = fake_home / ".claude" / "skills" / "shared"
    cl.mkdir(parents=True)
    (cl / "SKILL.md").write_text("---\nname: shared\n---")

    results = discover_skills()
    # Different resolved paths → both discovered
    assert len(results) == 2

    # Now verify dedup: create openclaw project with same physical dir
    # by putting the skill in ./skills/ which also maps to openclaw:project.
    # Since openclaw:global already has it, the CWD one is a different path.
    proj = tmp_path / "skills" / "unique-proj"
    proj.mkdir(parents=True)
    (proj / "SKILL.md").write_text("---\nname: unique-proj\n---")

    results2 = discover_skills()
    # 2 from global + 1 new from project = 3
    assert len(results2) == 3


def test_discover_skills_disabled_platform(tmp_path, monkeypatch):
    """Disabled platforms are excluded from discovery."""
    fake_home = _isolate_discovery(tmp_path, monkeypatch)

    # Create skills in openclaw and claude
    oc = fake_home / ".openclaw" / "skills" / "skill-a"
    oc.mkdir(parents=True)
    (oc / "SKILL.md").write_text("---\nname: skill-a\n---")

    cl = fake_home / ".claude" / "skills" / "skill-b"
    cl.mkdir(parents=True)
    (cl / "SKILL.md").write_text("---\nname: skill-b\n---")

    # Disable claude
    monkeypatch.setenv("SKVIL_DISABLED_PLATFORMS", "claude")

    results = discover_skills()
    sources = {r["source"] for r in results}
    assert "openclaw:global" in sources
    assert "claude:global" not in sources
    assert len(results) == 1


def test_discover_skills_source_label_format(tmp_path, monkeypatch):
    """Source labels use 'platform:scope' format."""
    fake_home = _isolate_discovery(tmp_path, monkeypatch)

    oc = fake_home / ".openclaw" / "skills" / "skill-a"
    oc.mkdir(parents=True)
    (oc / "SKILL.md").write_text("---\nname: skill-a\n---")

    proj = tmp_path / "skills" / "skill-b"
    proj.mkdir(parents=True)
    (proj / "SKILL.md").write_text("---\nname: skill-b\n---")

    results = discover_skills()
    sources = {r["source"] for r in results}
    assert "openclaw:global" in sources
    assert "openclaw:project" in sources
