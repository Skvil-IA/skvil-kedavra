# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Skvil is a security scanner for AI agent skills — a two-part system: a **client-side scanner** (Python stdlib only, compatible with 7+ agent platforms) and a **backend API** (FastAPI + SQLite) for reputation tracking, certification lookup, and community reporting.

## Commands

```bash
# --- Lint ---
./lint.sh                                               # Quick one-click: ruff check + format
ruff check .                                            # Lint only
ruff format --check .                                   # Format check only

# --- Backend API (local dev) ---
cd backend && pip install -r requirements.txt
uvicorn app.main:app --reload                            # Dev server on :8000
curl http://localhost:8000/health                        # Health check

# --- Tests ---
python -m pytest backend/tests/ -v                      # All backend tests
python -m pytest backend/tests/test_scan.py -v          # Single test file
python -m pytest backend/tests/ -v -k "test_ema"        # Single test by name
python -m pytest skill_tests/ -v                        # Skill scanner tests

# --- Client (skill scanner) ---
python3 skill/scripts/skvil_kedavra_scan.py                     # Scan all installed skills
python3 skill/scripts/skvil_kedavra_check.py "<github-url>"     # Pre-install check from URL
python3 skill/scripts/skvil_kedavra_verify.py "<skill-name>"    # Verify specific installed skill

# --- Frontend ---
cd frontend && bun install && bun dev                   # Dev server on :4321
cd frontend && bun run build                            # Build to frontend/dist/

# --- Smoke tests ---
./smoke_test.sh                                         # Public endpoints only
SKVIL_KEDAVRA_ADMIN_SECRET=xxx ./smoke_test.sh                  # Include authenticated tests
```

No build step for the client — only Python 3.8+ stdlib. Git required for `skvil_kedavra_check.py`.

## Git Workflow

**Branch `main` is protected. All changes go through PRs.**

1. Create a feature branch (`git checkout -b feature/xyz`)
2. Push and open a PR (`gh pr create`)
3. After creating a PR, run `gh pr checks --watch` and wait for all checks to pass. Fix any failures before notifying the user.
4. **ONLY the user (Luis) merges PRs.** Claude must NEVER merge, approve, or auto-merge PRs. Always leave the PR open for the user to review and merge manually.

## CI/CD Pipeline

Push to `main` triggers `.github/workflows/deploy.yml`:
1. **Lint** — ruff check, ruff format, py_compile
2. **Test** — pytest backend + skill tests (needs lint)
3. **Build** — Bun builds frontend, Docker image → `ghcr.io/skvil-ia/skvil-kedavra:latest` + SHA tag (needs test)
4. **Deploy** — SCP frontend dist to VPS, SSH docker pull + restart, reload Nginx
5. **Smoke test** — runs `smoke_test.sh` against `https://skvil.com` + `https://api.skvil.com`
6. **Notify** — Discord notification (success or failure)

PRs run lint + test jobs only (no build/deploy). Secrets: `VPS_HOST`, `VPS_SSH_KEY`, `SKVIL_KEDAVRA_ADMIN_SECRET`, `DISCORD_WEBHOOK`.

A separate `quota-check.yml` workflow runs daily at 9am UTC (and after each deploy) to report GitHub Actions minutes and GHCR image counts to a Discord webhook (`DISCORD_WEBHOOK_QUOTA`).

## Architecture

### Client (`skill/scripts/`)

Three entry points, all output structured JSON to stdout:
- `skvil_kedavra_scan.py` — discovers skills across all supported platforms (OpenClaw, Claude Code, Codex, Antigravity, Copilot, OpenCode, Cursor), scans all (excluding itself)
- `skvil_kedavra_check.py` — clones a GitHub repo to a temp dir, analyzes it, cleans up
- `skvil_kedavra_verify.py` — finds a specific installed skill by name and analyzes it

Shared library (`skill/scripts/lib/`):
- `collector.py` — skill discovery, SKILL.md frontmatter parsing (no PyYAML), code file reading (50KB limit per file, 1000 files max)
- `platforms.py` — multi-platform registry (7 platforms), directory resolution, opt-out config
- `hasher.py` — SHA-256 per-file and composite hashing (deterministic: sorted paths, `"path:hash\n"` concatenated)
- `patterns.py` — 30+ regex patterns across 10 categories (network, credentials, shell, file_access, obfuscation, deserialization, native_code, reverse_shell, prompt_injection, environment)
- `formatter.py` — scoring (100 minus severity deductions), risk levels (safe/caution/danger)
- `client.py` — HTTP client for backend API (stdlib `urllib.request` only)

**Data flow**: discover/clone → collect metadata+code → hash files → scan patterns → score → POST to backend (if API key set) → merge reputation → format JSON to stdout.

**Multi-platform discovery**: The scanner auto-detects skills installed by any supported platform (OpenClaw, Claude Code, Codex, Antigravity, Copilot, OpenCode, Cursor). Platforms can be disabled via `SKVIL_DISABLED_PLATFORMS` env var or `disabled_platforms=` in `~/.skvil/config`. Adding a new platform = one entry in `platforms.PLATFORMS`.

**Connected vs local mode**: when `SKVIL_KEDAVRA_API_KEY` env var or `~/.skvil-kedavra/config` is set, scripts POST results to the backend and enrich output with reputation data. Without it, everything works locally. Backend errors fall back gracefully to local mode.

### Backend (`backend/app/`)

FastAPI with raw SQL + sqlite3 (no ORM). Only deps: FastAPI, Pydantic, uvicorn. OpenAPI docs disabled in production.

| Route | Auth | Purpose |
|-------|------|---------|
| `GET /health` | No | Health check (status + DB connectivity) |
| `POST /register` | No | Self-serve API key registration (3/day per IP, premium tier) |
| `POST /scan` | X-API-Key | Submit scan results, compute EMA reputation, return reputation data |
| `GET /verify/{hash}` | No | Look up skill reputation + certification by composite hash |
| `POST /report` | X-API-Key | Community reporting of suspicious skills (10/day limit) |
| `GET /stats` | No | Aggregate statistics (total, trusted, critical, certified counts) |
| `POST /keys` | X-Admin-Secret | Generate API key (admin-only) |
| `*  /admin` | X-Admin-Secret | Admin endpoints (certify skills, review reports) |

**Reputation**: Exponential Moving Average — `new = old * 0.8 + score * 0.2`. New skills start at 50.0. Updated atomically in SQL. Sybil protection: fresh keys (< 7 days) use weight 0.1 instead of 0.2; max 10 distinct keys can update EMA per skill per 7-day window.

**Database**: 6 tables (skills, scans, findings, api_keys, certifications, reports). SQLite WAL mode. Data in `backend/data/skvil-kedavra.db` (gitignored).

**Middleware**: `auth.py` — API key lookup + rate limiting (atomic UPDATE, no TOCTOU). `logging.py` — structured JSON logs (request_id, method, path, status, latency_ms).

### Frontend (`frontend/`)

Astro 4 + Tailwind CSS static site, built with Bun. Pages: index, privacy, terms, maintenance. Built output in `frontend/dist/` is deployed via SCP to `/var/www/skvil-kedavra/` on the VPS.

### Deploy (`deploy/`)

Production: Ubuntu 24.04 VPS + Cloudflare Proxy (Full SSL with Origin Certificate).

- `nginx.conf` — template with `{{DOMAIN}}` placeholder; CI replaces it with `sed` on deploy. Two server blocks: main domain (landing page at `/var/www/skvil-kedavra/`) and `api.{{DOMAIN}}` subdomain (reverse proxy to `127.0.0.1:8000`).
- `setup.sh` — installs Docker, Nginx, UFW (ports 80/443 restricted to Cloudflare IPs only)
- `backup.sh` — SQLite integrity check + backup with gzip (30-day rotation), for daily cron
- `docker-compose.prod.yml` — manual/fallback deploy only; CI uses direct `docker run`

Primary deploy method is CI/CD (GitHub Actions → GHCR → SSH pull). Manual deploy via `deploy.sh` is a fallback.

## Key Design Decisions

- **Zero deps on client** — only Python stdlib, no pip install, no supply chain risk
- **Composite hash is deterministic** — sorted paths, `"path:hash\n"` format, then SHA-256'd
- **Pattern scanning deduplicates** findings by `(category, description, file)` to reduce noise
- **Git clone safety** — hooks disabled (`core.hooksPath=/dev/null`, empty `GIT_TEMPLATE_DIR`), depth 1, 30s timeout, 50MB max
- **Path traversal protection** — resolves symlinks, validates paths stay within skills directory with `os.sep` suffix check
- **Skills without code files** get max score of 70
- **API keys stored hashed** — SHA-256, only plaintext returned once on creation
- **Single SQLite transaction** per scan submission — upsert skill + insert scan + insert findings + update reputation, committed atomically
- **Atomic reputation update** — `SET reputation_score = reputation_score * 0.8 + ? * 0.2` in SQL, no read-modify-write
- **Cloudflare Origin Certificate** — 15-year validity, no auto-renewal needed; firewall only allows Cloudflare IPs

## Linting

Ruff config in `pyproject.toml`: target Python 3.8, 120 char lines, 8 rulesets (E, W, F, I, UP, B, SIM, S). See `ignore` list for intentional suppressions (FastAPI Depends, subprocess with validated inputs, SHA-256 for integrity). Test files additionally ignore S101/S105/S106 (assert, hardcoded passwords in fixtures).
