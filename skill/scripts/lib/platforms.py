"""Multi-platform skill directory registry.

Centralises the list of AI agent platforms that use the Agent Skills
(SKILL.md) convention and the logic to resolve their install directories
on the current system.  Adding a new platform = one entry in PLATFORMS.
"""

import os
from pathlib import Path

# ── Platform registry ────────────────────────────────────────────────────────
# Each entry describes where a platform stores skills.
#   global_dirs  — relative to $HOME, user-installed / trusted.
#   project_dirs — relative to CWD, workspace-local / potentially untrusted.

PLATFORMS = [
    {"name": "openclaw", "global_dirs": [".openclaw/skills"], "project_dirs": ["skills"]},
    {"name": "claude", "global_dirs": [".claude/skills"], "project_dirs": [".claude/skills"]},
    {"name": "codex", "global_dirs": [".codex/skills"], "project_dirs": [".codex/skills", ".agents/skills"]},
    {"name": "antigravity", "global_dirs": [".gemini/antigravity/skills"], "project_dirs": [".agent/skills"]},
    {"name": "copilot", "global_dirs": [".copilot/skills"], "project_dirs": [".github/skills"]},
    {"name": "opencode", "global_dirs": [".config/opencode/skills"], "project_dirs": [".opencode/skills"]},
    {"name": "cursor", "global_dirs": [".cursor/skills"], "project_dirs": [".cursor/skills"]},
]

PLATFORM_NAMES = frozenset(p["name"] for p in PLATFORMS)

# ── Config helpers ───────────────────────────────────────────────────────────

_CONFIG_PATH = os.path.join(str(Path.home()), ".skvil", "config")


def load_disabled_platforms():
    """Return a frozenset of platform names the user wants to skip.

    Reads ``SKVIL_DISABLED_PLATFORMS`` env var first (comma-separated).
    Falls back to ``disabled_platforms=`` line in ``~/.skvil/config``.
    Unknown names are silently ignored.
    """
    raw = os.environ.get("SKVIL_DISABLED_PLATFORMS", "").strip()
    if not raw:
        raw = _read_config_value("disabled_platforms")
    if not raw:
        return frozenset()
    names = {n.strip().lower() for n in raw.split(",") if n.strip()}
    return names & PLATFORM_NAMES


def _read_config_value(key):
    """Read a simple ``key=value`` from ~/.skvil/config (best effort)."""
    try:
        with open(_CONFIG_PATH, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line.startswith(key + "="):
                    return line[len(key) + 1 :].strip()
    except (FileNotFoundError, PermissionError, OSError):
        pass
    return ""


# ── Directory resolution ─────────────────────────────────────────────────────


def get_search_dirs(disabled=None):
    """Return ``[(Path, "platform:scope"), ...]`` for directories that exist.

    *disabled* is a frozenset of platform names to skip (default: none).
    Global dirs come before project dirs, ordered deterministically by
    the PLATFORMS list.
    """
    if disabled is None:
        disabled = frozenset()

    home = Path.home()
    cwd = Path.cwd()

    result = []
    for plat in PLATFORMS:
        if plat["name"] in disabled:
            continue
        for gdir in plat["global_dirs"]:
            p = home / gdir
            if p.exists():
                result.append((p, f"{plat['name']}:global"))
        for pdir in plat["project_dirs"]:
            p = cwd / pdir
            if p.exists():
                result.append((p, f"{plat['name']}:project"))

    return result


def is_local_source(source):
    """Return True if *source* indicates a project-local (potentially untrusted) origin.

    Handles both the new ``"platform:project"`` format and the legacy
    ``"local"`` label for backwards compatibility.
    """
    return source.endswith(":project") or source == "local"


def describe_search_dirs(tagged_dirs):
    """Human-readable summary of searched directories for error messages."""
    if not tagged_dirs:
        return "(no skill directories found)"
    return ", ".join(str(p) for p, _src in tagged_dirs)
