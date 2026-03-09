# Changelog

All notable changes to Skvil are documented here.
Format based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

---

## [0.3.0] — 2026-02-20

Two hardening passes (PRs #68, #69) closing 19 findings across security, correctness, and quality layers.

### Backend API

**Security:**
- `S2`: Nginx now serves `/admin` location — admin endpoints were returning 404 in production
- `B3` / `BACKEND-02`: Both `/report` and `/register` IP-limit checks wrapped in `BEGIN IMMEDIATE` — prevents TOCTOU race where concurrent requests bypass daily limits
- `LOGICA-01`: Rate-limit counter replaced with a single atomic `UPDATE … CASE WHEN` — eliminates the 1-request window at the day boundary
- `MOD-02`: `/report` deduplicated to one report per `(api_key_id, skill_id)` per day — prevents admin queue flooding
- `ABUSO-05`: Findings only persisted for EMA-contributing scans — blocks storage attacks where many keys submit voluminous findings with no reputation effect (~50 MB/day)

**Correctness:**
- `B2`: `/scan` recomputes `risk_level` server-side from the verified score — clients could previously submit `"safe"` for a score of 20
- `L1` / `LOGICA-05`: Certification expiry check uses `>=` — certs remain valid through the full expiry date (affected both `/scan` and `/verify`)
- `E2`: `CertifyRequest` now validates `expires_at` format as `YYYY-MM-DD`
- `LOGICA-03`: `name` removed from `ON CONFLICT DO UPDATE SET` — the first registered name is preserved; prevents skill name spoofing by parties who know the file hashes
- `LOGICA-06`: `/verify` now returns `confirmed_malicious: bool` — admin-confirmed reports have operational effect for API consumers

**Operational:**
- `DB-01`: `PRAGMA journal_mode=WAL` removed from `get_connection()` (persistent DB setting, not per-connection); added missing indices on `reports(api_key_id)` and `api_keys(ip_address)`

### Client scanner (`skill/scripts/`)

- `L2`: `find_skill_root()` validates that the resolved path stays within the skills directory — closes a symlink traversal gap
- `Q1`: `_skvil_kedavra_self_hash()` extracted into `lib/hasher.skvil_kedavra_self_hash()` — removes duplication across the three entry scripts
- `SCANNER-01`: "you are now" prompt injection pattern uses a negative lookahead to exclude common non-injection continuations (entering, leaving, connected, logged, ready, on the/a/this/your)

### Other

- `Q4`: `smoke_test.sh` fixed to verify the actual scanned hash instead of a hardcoded placeholder
- Tests: 143 total (80 backend + 63 scanner), all passing
- Version bumped to `0.3.0` in `backend/app/config.py`

---

## [0.2.0] — 2026-02-19

Full OPSEC audit and security hardening pass. Closed 15 findings across client, backend, and protocol layers.

### Client scanner (`skill/scripts/`)

**New detection patterns:**
- `H-03` (partial): exec+base64 combo (`exec(b64decode(...))`) and IPv6-mapped IMDS address (`::ffff:a9fe:a9fe`)
- `H-06` / `L-05`: `subprocess.getoutput()` and `getstatusoutput()` as shell execution
- `H-07`: Multilingual prompt injection patterns (Portuguese, Spanish, French, German)
- `H-01`: Expanded `CODE_EXTENSIONS` set; binary file presence now flagged
- `L-01`: `os.environ.get()` and `os.getenv()` — environment variable reads
- `L-02`: `fetch`, `XMLHttpRequest`, `axios` assigned to a variable (indirect call evasion)
- `L-03`: `from http import client` — HTTP networking via standard library
- `L-04`: IMDS IP `169.254.169.254` in integer (`2852039166`) and hex (`0xA9FEA9FE`) forms

**Integrity & trust:**
- `M-04`: All three entry scripts (`skvil_kedavra_scan`, `skvil_kedavra_check`, `skvil_kedavra_verify`) now include a `skvil_kedavra_hash` field in their JSON output — the composite hash of the running skvil-kedavra installation itself, enabling agents to detect scanner replacement attacks
- `H-05`: Post-install hash verification added to `SKILL.md` agent protocol (TOCTOU protection)
- `M-03`: Post-install monitoring hints and re-verification schedule added to agent protocol

**Hardening:**
- `C-01`: Self-exclusion switched from name-based to path-based; squatter detection alerts when another skill uses the name `skvil-kedavra`
- `M-01`: TLS context for backend API requests now uses `ssl.create_default_context()` (strict cert validation)
- `M-02`: Skill source tagged as `global` / `local` in output; CWD-relative skill paths emit a warning
- `H-02`: Code files exceeding the 50KB scan limit now emit an explicit `oversized_file` finding instead of being silently skipped

### Backend API (`backend/`)

- `C-02`: `/scan` endpoint validates that `composite_hash` matches the submitted `file_hashes` (prevents hash spoofing)
- `C-03`: `api_url` removed from client config file; non-HTTPS URLs rejected with fallback to default
- `H-04`: Sybil/EMA inflation protection — key aging weight and weekly unique-key submission cap

### Other

- `api_test.sh`: interactive API test script for manual backend testing
- `smoke_test.sh`: fixed composite hash in test payload to match `file_hashes`
- Version bumped to `0.2.0` in `SKILL.md` and `backend/app/config.py`

---

## [0.1.0] — 2026-02-18

Initial release.

### Client scanner

- `skvil_kedavra_scan.py` — discovers and scans all installed OpenClaw skills (`~/.openclaw/skills/`, `./skills/`); outputs structured JSON
- `skvil_kedavra_check.py` — pre-install security analysis from a GitHub URL; git-clones to a temp dir, scans, cleans up
- `skvil_kedavra_verify.py` — verifies a specific installed skill by name against the reputation backend
- Pattern library (`lib/patterns.py`): 30+ regex patterns across 10 categories (network, credentials, shell, file_access, obfuscation, deserialization, native_code, reverse_shell, prompt_injection, environment)
- Scoring: 100 minus severity deductions; risk levels `safe` / `caution` / `danger`
- Composite hash: deterministic SHA-256 over sorted `"path:hash\n"` pairs
- Git clone safety: hooks disabled, depth 1, 30s timeout, 50MB size limit
- Path traversal protection: symlink resolution + `os.sep` suffix boundary check
- Connected mode: enriches output with reputation data when `SKVIL_KEDAVRA_API_KEY` is set; falls back gracefully to local mode

### Backend API

- `POST /scan` — accepts scan results, computes EMA reputation score, returns reputation data
- `GET /verify/{hash}` — looks up skill by composite hash; returns reputation + certification status
- `POST /report` — community reporting of suspicious skills (10 reports/day/key limit)
- `POST /keys` — admin-only API key generation (requires `SKVIL_KEDAVRA_ADMIN_SECRET`)
- `GET /health` — health check with database connectivity status
- EMA reputation: `new = old * 0.8 + score * 0.2`; new skills start at 50.0
- SQLite WAL mode; atomic scan submission (upsert + insert in single transaction)
- API keys stored as SHA-256 hashes; plaintext returned only at creation
- OpenAPI docs disabled in production

### Infrastructure

- Docker deployment with GitHub Container Registry (`ghcr.io/skvil-ia/skvil-kedavra`)
- Nginx reverse proxy with Cloudflare Origin Certificate (Full SSL)
- UFW firewall restricted to Cloudflare IP ranges
- GitHub Actions CI/CD: lint → build → push GHCR → SSH deploy to VPS
- `deploy/backup.sh`: daily SQLite integrity check + gzip backup with 30-day rotation
