> **This project has been discontinued.** The code is available as-is for reference purposes. No further updates, bug fixes, or feature development will be made.

# skvil-kedavra
DEMO FRONT -> https://skvil-ia.github.io/skvil-kedavra/pt-br/

Security scanner for AI agent skills. Detects suspicious patterns, verifies integrity hashes, and tracks community reputation — before and after you install.

---

## Architecture

Two-part system:

```
skill/scripts/      ← client-side scanner (Python stdlib only, zero deps)
backend/app/        ← FastAPI + SQLite API (reputation, certification, reports)
docs/               ← landing page (static HTML, served by Nginx)
deploy/             ← Nginx config, setup/deploy/backup scripts
```

### Client (`skill/scripts/`)

Three entry points, all output structured JSON to stdout:

| Script | Purpose |
|---|---|
| `skvil_kedavra_scan.py` | Scan all installed skills across 7 supported platforms |
| `skvil_kedavra_check.py <github-url>` | Clone repo to temp dir, analyze, clean up |
| `skvil_kedavra_verify.py <skill-name>` | Find and analyze a specific installed skill |

Shared lib (`skill/scripts/lib/`):

| File | Purpose |
|---|---|
| `collector.py` | Skill discovery, SKILL.md frontmatter parsing, file reading (50KB limit) |
| `hasher.py` | SHA-256 per-file + deterministic composite hash (sorted paths, `"path:hash\n"`) |
| `patterns.py` | 30+ regex patterns across 10 categories |
| `formatter.py` | Score (100 − severity deductions), risk levels |
| `client.py` | HTTP client for backend API (`urllib.request` only) |

**Security categories:** `network`, `credentials`, `shell`, `file_access`, `obfuscation`, `deserialization`, `native_code`, `reverse_shell`, `prompt_injection`, `environment`

**Connected mode:** set `SKVIL_KEDAVRA_API_KEY` env var or `~/.skvil-kedavra/config` to POST results to the backend and enrich output with reputation data. Without it, everything runs locally. Backend errors fall back gracefully.

### Backend (`backend/app/`)

FastAPI + raw SQL + sqlite3. No ORM. Deps: FastAPI, Pydantic, uvicorn.

| Route | Auth | Purpose |
|---|---|---|
| `GET /health` | — | Health check |
| `POST /scan` | `X-API-Key` | Submit scan results, compute EMA reputation |
| `GET /verify/{hash}` | — | Lookup skill reputation + certification by composite hash |
| `POST /report` | `X-API-Key` | Flag suspicious skill (10/day limit per key) |
| `POST /keys` | `X-Admin-Secret` | Generate API key |

**Reputation model:** Exponential Moving Average — `new = old * 0.8 + score * 0.2`. New skills start at 50.0. Updated atomically in SQL.

**Hash format:** `sha256:<64 hex chars>` — e.g. `sha256:aabb...ccdd`

**API key tiers:** `free`, `premium`, `platform`

---

## Infrastructure

| Component | Detail |
|---|---|
| VPS | KVM4, Ubuntu 24.04, `<VPS_IP>` |
| Domain | `skvil.com` (Cloudflare proxied) |
| SSL | Cloudflare Origin Certificate (Full Strict), 15-year validity |
| Docker image | `ghcr.io/Skvil-IA/skvil-kedavra:latest` |
| DB | SQLite WAL, `/opt/skvil-kedavra/data/skvil-kedavra.db` |
| Secrets | `/opt/skvil-kedavra/.env` |
| SSH key | `~/.ssh/id_ed25519` (Windows) / `~/.ssh/id_ed25519` (WSL) |

---

## CI/CD Pipeline

Push to `main` triggers `.github/workflows/deploy.yml`:

```
lint → test → build image → [boot test] → push GHCR → deploy VPS → smoke test
```

1. **lint** — ruff check + format + py_compile
2. **test** — pytest 46 tests
3. **build** — `docker build` locally on runner
4. **boot test** — container sobe + `GET /health` responde (imagem quebrada nunca chega ao VPS)
5. **push** — `ghcr.io/Skvil-IA/skvil-kedavra:latest` + SHA tag
6. **deploy** — SSH → docker pull → restart container
7. **smoke test** — `smoke_test.sh` contra `skvil.com` (endpoints públicos + autenticados via `SKVIL_KEDAVRA_ADMIN_SECRET` secret)

PRs against `main` run only lint + test.

GitHub secrets required: `VPS_HOST`, `VPS_SSH_KEY`, `SKVIL_KEDAVRA_ADMIN_SECRET`

---

## Local Development

```bash
# Lint
./lint.sh

# Backend
cd backend && pip install -r requirements-dev.txt
uvicorn app.main:app --reload       # :8000
curl http://localhost:8000/health

# Tests
python3 -m pytest backend/tests/ -v

# Client
python3 skill/scripts/skvil_kedavra_scan.py
python3 skill/scripts/skvil_kedavra_check.py "https://github.com/user/skill"
```

---

## Testing

### Unit + integration (pytest)

```bash
python3 -m pytest backend/tests/ -v
```

46 tests covering: health, key generation, scan submission, EMA reputation, verify lookup, reports, rate limits, Pydantic validation, logging, e2e pipeline.

### API flow test

```bash
./api_test.sh                                    # health + verify only
SKVIL_KEDAVRA_API_KEY=sk_xxx ./api_test.sh               # full flow
SKVIL_KEDAVRA_ADMIN_SECRET=xxx ./api_test.sh             # generates key + full flow
```

Runs: health → generate key → scan safe → scan danger → verify → report → error validation.

### Smoke test (post-deploy)

```bash
./smoke_test.sh                                  # public endpoints only
SKVIL_KEDAVRA_ADMIN_SECRET=xxx ./smoke_test.sh           # includes authenticated endpoints
SKVIL_KEDAVRA_BASE_URL=http://localhost:8000 ./smoke_test.sh  # against local
```

---

## Git Workflow

`main` is protected. All changes via PRs.

```bash
git checkout -b feature/xyz
# ... work ...
gh pr create
```

**Never merge your own PRs.** Only the maintainer reviews and merges.

---

## Key Design Decisions

- **Zero deps on client** — stdlib only, no pip install, no supply chain risk
- **Composite hash is deterministic** — sorted paths, `"path:hash\n"`, then SHA-256
- **Findings deduplicated** by `(category, description, file)` to reduce noise
- **Git clone safety** — hooks disabled, depth 1, 30s timeout, 50MB max
- **Path traversal protection** — symlinks resolved, paths validated with `os.sep` suffix
- **Skills without code** get max score of 70
- **API keys stored hashed** — SHA-256, plaintext returned once on creation
- **Atomic reputation update** — `SET reputation_score = reputation_score * 0.8 + ? * 0.2` in SQL
- **Cloudflare IPs only** — UFW blocks all other traffic on 80/443
- **Boot test in CI** — container tested locally before pushing to GHCR

---

## Database Schema

6 tables: `skills`, `scans`, `findings`, `api_keys`, `certifications`, `reports`. SQLite WAL mode. Located at `backend/data/skvil-kedavra.db` (gitignored, backed up daily via `deploy/backup.sh`).

---

## Backups

```bash
# Manual
bash deploy/backup.sh

# Daily cron (on VPS)
0 2 * * * /opt/skvil-kedavra/backup.sh
```

Backups stored at `/opt/skvil-kedavra/backups/`, gzipped, 30-day rotation.
