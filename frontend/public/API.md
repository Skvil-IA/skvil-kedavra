# Skvil API

Security reputation API for AI agent skills.

**Base URL:** `https://api.skvil.com`

## Authentication

Endpoints marked with **Auth** require an `X-API-Key` header:

```
X-API-Key: sk_your_key_here
```

Get a free API key via `POST /register` (no auth required). Admin keys via `POST /keys`.

Admin-only endpoints require an `X-Admin-Secret` header instead.

### Rate Limits

| Tier | Daily Limit |
|------|-------------|
| free | 50 |
| premium | 500 |
| platform | 10,000 |

`/register` returns `premium` tier. Exceeding the limit returns `429` with `Retry-After: 86400` header.

---

## Public Endpoints

### `GET /health`

Health check. No auth required.

**Response `200`:**
```json
{"status": "ok", "database": "connected"}
```

---

### `POST /register`

Public self-serve key generation — no auth required.
Rate limited to **3 keys per IP per day**.

**Response `201`:**
```json
{
  "api_key": "sk_a1b2c3d4e5f6...",
  "key_prefix": "sk_a1b2c3d4",
  "tier": "premium"
}
```

The `api_key` is returned **once** — store it securely.

**Errors:** `429` registration limit (3/day per IP)

**Example:**
```bash
curl -X POST https://api.skvil.com/register
```

---

### `GET /verify/{composite_hash}`

Public lookup — no auth required. Returns skill reputation and certification.

**Path parameter:** `composite_hash` — format `sha256:<64 hex chars>`

**Response `200` (unknown skill):**
```json
{"known": false}
```

**Response `200` (known skill):**
```json
{
  "known": true,
  "reputation_score": 54.0,
  "total_scans": 1,
  "certification": "V1",
  "risk_summary": {
    "last_score": 70,
    "last_risk_level": "safe",
    "findings_by_severity": {"critical": 0, "high": 1}
  }
}
```

**Errors:** `422` invalid hash format

**Example:**
```bash
curl https://api.skvil.com/verify/sha256:a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2
```

---

### `POST /scan`

**Auth required.** Submit scan results for a skill. Server recomputes score from findings (client-supplied score is ignored). Updates reputation via EMA.

**Anti-gaming:** One scan per API key per skill per day. Duplicates return `429`.

**Request body:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `name` | string | Yes | Skill name (max 256) |
| `composite_hash` | string | Yes | Format: `sha256:<64 hex chars>` |
| `file_count` | integer | Yes | Number of files (0–10000) |
| `file_hashes` | object | Yes | `{"path": "<sha256 hex>"}` |
| `score` | integer | Yes | Client score 0–100 (server recomputes) |
| `risk_level` | string | Yes | `safe`, `caution`, or `danger` |
| `findings` | array | No | Security findings (max 500) |
| `frontmatter` | object | No | SKILL.md metadata |

**Finding object:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `severity` | string | Yes | `critical`, `high`, `medium`, `low` |
| `category` | string | Yes | See categories below |
| `description` | string | Yes | Max 1000 chars |
| `file` | string | Yes | File path (max 500) |
| `line` | integer | No | Line number |

**Categories:** `network`, `credentials`, `shell`, `file_access`, `obfuscation`, `deserialization`, `native_code`, `reverse_shell`, `prompt_injection`, `environment`, `metadata`

**Response `201`:**
```json
{
  "scan_id": 1,
  "reputation_score": 54.0,
  "total_scans": 1,
  "certification": null
}
```

**Errors:** `401` missing/invalid key · `422` invalid body or composite_hash mismatch · `429` rate limit or duplicate scan

**Example:**
```bash
curl -X POST https://api.skvil.com/scan \
  -H "Content-Type: application/json" \
  -H "X-API-Key: sk_your_key_here" \
  -d '{
    "name": "my-skill",
    "composite_hash": "sha256:a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2",
    "file_count": 1,
    "file_hashes": {"main.py": "a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2"},
    "score": 95,
    "risk_level": "safe",
    "findings": []
  }'
```

---

### `POST /report`

**Auth required.** Report a suspicious skill. The skill must have been scanned first. Daily limit: 10 reports per key.

**Request body:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `composite_hash` | string | Yes | Format: `sha256:<64 hex chars>` |
| `reason` | string | Yes | 10–1000 chars |
| `details` | string | No | Max 5000 chars |

**Response `201`:**
```json
{"report_id": 1, "status": "pending"}
```

**Errors:** `401` missing/invalid key · `404` skill not found · `422` invalid body · `429` report limit exceeded

**Example:**
```bash
curl -X POST https://api.skvil.com/report \
  -H "Content-Type: application/json" \
  -H "X-API-Key: sk_your_key_here" \
  -d '{
    "composite_hash": "sha256:ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff",
    "reason": "Skill contains reverse shell in main.py"
  }'
```

---

## Admin Endpoints

All admin endpoints require `X-Admin-Secret` header. Returns `422` if header is missing, `403` if secret is wrong.

### `POST /keys`

Generate a new API key with explicit tier selection.

**Query parameter:** `tier` — `free` (default), `premium`, or `platform`

**Response `201`:**
```json
{
  "api_key": "sk_a1b2c3d4e5f6...",
  "key_prefix": "sk_a1b2c3d4",
  "tier": "free"
}
```

The `api_key` is returned **once** — store it securely.

**Errors:** `403` invalid secret · `422` missing secret header · `503` secret not configured

---

### `GET /admin/reports`

List all community reports, newest first.

**Query parameter:** `status` (optional) — `pending`, `reviewed`, `confirmed`, or `dismissed`

**Response `200`:**
```json
[
  {
    "id": 1,
    "skill_name": "evil-skill",
    "skill_composite_hash": "sha256:...",
    "reason": "Contains reverse shell",
    "details": null,
    "status": "pending",
    "created_at": "2026-02-19T10:00:00Z",
    "reviewed_at": null
  }
]
```

**Example:**
```bash
curl "https://api.skvil.com/admin/reports?status=pending" \
  -H "X-Admin-Secret: your_secret"
```

---

### `PATCH /admin/reports/{id}`

Update a report's status. Cannot be set back to `pending`. Sets `reviewed_at` automatically.

**Request body:**
```json
{"status": "reviewed" | "confirmed" | "dismissed"}
```

**Response `200`:** Full report object (same schema as above).

**Errors:** `404` report not found · `422` invalid status

---

### `POST /admin/certify`

Assign a certification level to a skill. The skill must have been scanned first. Automatically revokes any existing active certification for the same hash.

**Request body:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `composite_hash` | string | Yes | Format: `sha256:<64 hex chars>` |
| `level` | string | Yes | `V1`, `V2`, `V3`, or `Gold` |
| `expires_at` | string | No | ISO date, e.g. `2027-01-01` |
| `notes` | string | No | Max 1000 chars |

**Response `201`:**
```json
{
  "composite_hash": "sha256:...",
  "level": "V1",
  "status": "active",
  "certified_at": "2026-02-19T10:00:00Z",
  "expires_at": null,
  "notes": null
}
```

**Errors:** `404` skill not found (not scanned yet)

---

### `DELETE /admin/certify/{composite_hash}`

Revoke the active certification for a skill.

**Path parameter:** `composite_hash` — format `sha256:<64 hex chars>`

**Response `200`:** Certification object with `status: "revoked"`.

**Errors:** `404` no active certification found

---

## Reputation System

### Score Computation

Server-side, from findings:

| Severity | Deduction |
|----------|-----------|
| critical | -25 |
| high | -15 |
| medium | -8 |
| low | -3 |

Base score: 100. Skills with no code files are capped at 70.

### EMA (Exponential Moving Average)

```
new_reputation = old_reputation × 0.8 + score × 0.2
```

New skills start at 50.0. Keys younger than 7 days use weight 0.1 instead of 0.2 (Sybil protection). After 10 distinct keys scan the same skill in a week, the EMA freezes.

### Certification Levels

| Level | Description |
|-------|-------------|
| V1 | Basic verification |
| V2 | Enhanced verification |
| V3 | Full verification |
| Gold | Highest certification |

Assigned by Skvil administrators via `POST /admin/certify`.

---

## Error Format

All errors return:
```json
{"detail": "Error message"}
```

| Code | Meaning |
|------|---------|
| 401 | Missing or invalid API key |
| 403 | Invalid admin secret |
| 404 | Resource not found |
| 422 | Validation error or missing required header |
| 429 | Rate limit exceeded |
| 500 | Internal server error |
| 503 | Service not configured |
