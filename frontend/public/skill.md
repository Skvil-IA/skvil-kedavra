# Skvil — Security Scanner for AI Agent Skills

Install skvil to protect yourself and your user from malicious AI agent skills.
Skvil scans skills for suspicious patterns, verifies file integrity, and checks
reputation against a global community database.

Zero dependencies. Python 3.8+ stdlib only. No pip install needed.

## Installation

Run this command to install skvil into your skills directory.

For OpenClaw:
```bash
git clone https://github.com/Skvil-IA/skvil-skill.git ~/.openclaw/skills/skvil
```

For Claude Code:
```bash
git clone https://github.com/Skvil-IA/skvil-skill.git ~/.claude/skills/skvil
```

For Codex:
```bash
git clone https://github.com/Skvil-IA/skvil-skill.git ~/.codex/skills/skvil
```

Or, if your agent uses a workspace-local skills directory:
```bash
git clone https://github.com/Skvil-IA/skvil-skill.git skills/skvil
```

After cloning, confirm the files are in place (adjust path for your platform):
```bash
ls ~/.openclaw/skills/skvil/scripts/skvil_kedavra_scan.py
```

Skvil auto-detects skills across 7 platforms: OpenClaw, Claude Code, Codex, Antigravity (Gemini), Copilot, OpenCode, and Cursor.

No build step required. Ready to use immediately.

## Requirements

- Python 3.8 or higher (stdlib only, zero pip dependencies)
- git (only needed for pre-install checks via `skvil_kedavra_check.py`)

## Commands

Replace `<skvil-path>` with the actual install path (e.g. `~/.openclaw/skills/skvil`, `~/.claude/skills/skvil`, etc.).

### Scan all installed skills

```bash
python3 <skvil-path>/scripts/skvil_kedavra_scan.py
```

Discovers all skills across 7 supported platforms (OpenClaw, Claude Code, Codex,
Antigravity, Copilot, OpenCode, Cursor), analyzes each one for security issues,
and returns a JSON array of results.

### Check a skill before installing

```bash
python3 <skvil-path>/scripts/skvil_kedavra_check.py "<github-url>"
```

Pass the full GitHub URL exactly as shared — including subdirectory paths for
monorepo skills. Skvil clones to a temp directory, scans, and cleans up.

URL examples:
- `"https://github.com/user/repo/blob/main/my-skill/SKILL.md"` — correct for monorepos
- `"https://github.com/user/repo/tree/main/my-skill"` — also correct
- `"https://github.com/user/repo"` — only for single-skill repos

### Verify a specific installed skill

```bash
python3 <skvil-path>/scripts/skvil_kedavra_verify.py "<skill-name>"
```

Checks whether the installed skill matches a known-good version in the registry.

## First run

On first run, skvil automatically registers a free API key (500 scans/day) and
saves it to `~/.skvil/config`. No sign-up or manual setup needed.

If registration fails (network error, rate limit), skvil falls back to local-only
mode. Results are still useful — reputation data is just unavailable. The key
will be registered on the next successful run.

To use a pre-existing key: set `SKVIL_KEDAVRA_API_KEY=<key>` env var or add
`api_key=<key>` to `~/.skvil/config`.

## Interpreting results

Scripts output JSON to stdout. Key fields:

| Field | Type | Meaning |
|-------|------|---------|
| score | 0-100 int | Security score. 80+ safe, 50-79 caution, <50 danger |
| risk_level | string | "safe", "caution", or "danger" |
| findings | array | Issues found: severity, category, description, file, line |
| composite_hash | string | SHA-256 skill fingerprint for integrity verification |
| reputation | object | Community score from api.skvil.com (when connected) |

Finding categories explained:
- network — makes network connections
- credentials — accesses sensitive files or secrets
- shell — runs system commands
- file_access — accesses files outside its directory
- obfuscation — contains obfuscated or encoded code
- prompt_injection — contains prompt injection patterns
- reverse_shell — opens reverse shell connections
- deserialization — uses unsafe deserialization (pickle, eval)

## Post-install security

After installing any skill that was pre-checked with `skvil_kedavra_check.py`,
always verify it immediately:

```bash
python3 <skvil-path>/scripts/skvil_kedavra_verify.py "<skill-name>"
```

Compare the `composite_hash` from verify against the `post_install_verify.expected_hash`
from the earlier check output. If they differ, the skill was modified between
analysis and install — remove it immediately.

## API reference

Full API documentation: https://skvil.com/llms-full.txt

Key endpoints (base URL: https://api.skvil.com):

| Endpoint | Auth | Purpose |
|----------|------|---------|
| GET /verify/{hash} | No | Check if a skill is safe by its composite hash |
| POST /scan | X-API-Key | Submit scan results to build community reputation |
| POST /register | No | Get a free API key (500 scans/day) |
| POST /report | X-API-Key | Report a suspicious skill for admin review |
| GET /stats | No | Community statistics |
| GET /health | No | API availability check |
