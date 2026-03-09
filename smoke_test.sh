#!/usr/bin/env bash
# smoke_test.sh — end-to-end smoke tests for the deployed skvil-kedavra system
# Usage:
#   ./smoke_test.sh                          # public endpoints only
#   SKVIL_KEDAVRA_ADMIN_SECRET=xxx ./smoke_test.sh   # includes authenticated endpoints

set -euo pipefail

BASE="${SKVIL_KEDAVRA_BASE_URL:-https://skvil.com}"
API_BASE="${SKVIL_KEDAVRA_API_URL:-https://api.skvil.com}"
ADMIN_SECRET="${SKVIL_KEDAVRA_ADMIN_SECRET:-}"

# ── Colors ──────────────────────────────────────────────────────────────────
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[0;33m'
DIM='\033[0;90m'
BOLD='\033[1m'
RESET='\033[0m'

PASS=0
FAIL=0

# ── Helpers ──────────────────────────────────────────────────────────────────
pass() { echo -e "  ${GREEN}✓${RESET} $1"; PASS=$((PASS + 1)); }
fail() { echo -e "  ${RED}✗${RESET} $1"; FAIL=$((FAIL + 1)); }
skip() { echo -e "  ${YELLOW}–${RESET} $1 ${DIM}(skipped)${RESET}"; }
section() { echo -e "\n${BOLD}$1${RESET}"; }

# Check status code of a URL
check_status() {
  local label="$1" url="$2" expected="$3"
  local got
  got=$(curl -s -o /dev/null -w "%{http_code}" --max-time 15 "$url") || got="timeout"
  if [ "$got" = "$expected" ]; then
    pass "$label — HTTP $got"
  else
    fail "$label — expected HTTP $expected, got HTTP $got"
  fi
}

# Check that response body contains a string
check_body() {
  local label="$1" url="$2" contains="$3"
  shift 3
  local body
  body=$(curl -s --max-time 15 "$@" "$url" || true)
  if echo "$body" | grep -q "$contains"; then
    pass "$label — body contains '$contains'"
  else
    fail "$label — body missing '$contains' (got: ${body:0:120})"
  fi
}

# ── Start ─────────────────────────────────────────────────────────────────────
echo -e "${BOLD}skvil-kedavra smoke test${RESET} ${DIM}→ $BASE | api → $API_BASE${RESET}"
echo -e "${DIM}$(date -u '+%Y-%m-%d %H:%M:%S UTC')${RESET}"

# ── 1. Frontend ───────────────────────────────────────────────────────────────
section "1. Frontend (Nginx)"

check_status "Home (coming soon)"         "$BASE/"             "200"
check_status "Landing page"              "$BASE/landing.html" "200"
check_status "Favicon"                   "$BASE/favicon.svg"  "200"
check_status "Dotfile blocked"           "$BASE/.env"         "404"
check_status "OpenAPI docs blocked"      "$BASE/docs"         "404"
check_status "ReDoc blocked"             "$BASE/redoc"        "404"
check_status "openapi.json blocked"      "$BASE/openapi.json" "404"

# ── 2. API — public endpoints ─────────────────────────────────────────────────
section "2. API — public"

check_status "Health check"              "$API_BASE/health"        "200"
check_body   "Health returns status ok"  "$API_BASE/health"        '"status"'
VERIFY_STATUS=$(curl -s -o /dev/null -w "%{http_code}" --max-time 15 \
  "$API_BASE/verify/sha256:deadbeefdeadbeefdeadbeefdeadbeefdeadbeefdeadbeefdeadbeefdeadbeef") || VERIFY_STATUS="timeout"
if [[ "$VERIFY_STATUS" == "200" || "$VERIFY_STATUS" == "404" ]]; then
  pass "Verify endpoint responds — HTTP $VERIFY_STATUS"
else
  fail "Verify endpoint — unexpected HTTP $VERIFY_STATUS"
fi

check_status "Stats endpoint"             "$API_BASE/stats"         "200"
check_status "Certified endpoint"          "$API_BASE/certified"     "200"
check_status "Catalog endpoint"            "$API_BASE/catalog"       "200"

REG_RESPONSE=$(curl -s --max-time 15 -X POST "$API_BASE/register?note=smoke-test" || true)
REG_KEY=$(echo "$REG_RESPONSE" | grep -o '"api_key":"[^"]*"' | cut -d'"' -f4 || true)
if [ -n "$REG_KEY" ]; then
  pass "Register — returns api_key"
elif echo "$REG_RESPONSE" | grep -qi "limit"; then
  pass "Register — rate limit active (expected after repeated runs)"
else
  fail "Register — unexpected response: ${REG_RESPONSE:0:120}"
fi

# ── 3. Self-serve agent flow ──────────────────────────────────────────────────
section "3. Self-serve agent flow"

# Simulates a first-time external agent using the key obtained above:
# register → scan → verify (full end-to-end without admin involvement)
# composite_hash = sha256("agent.py:<64c>\n") per hasher.py sorted-path rules
AGENT_HASH="sha256:04b4abb0349134b8c6c5fc6879ea1e37338d6d9434c7691e98c8e25501f12d27"
AGENT_FILE_HASH="cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc"

if [ -n "$REG_KEY" ]; then
  REG_TIER=$(echo "$REG_RESPONSE" | grep -o '"tier":"[^"]*"' | cut -d'"' -f4 || true)
  if [ "$REG_TIER" = "premium" ]; then
    pass "Agent key tier — premium"
  else
    fail "Agent key tier — expected premium, got '$REG_TIER'"
  fi

  AGENT_SCAN_BODY="{\"name\":\"smoke-agent-skill\",\"composite_hash\":\"$AGENT_HASH\",\"file_count\":1,\"file_hashes\":{\"agent.py\":\"$AGENT_FILE_HASH\"},\"score\":85,\"risk_level\":\"safe\",\"findings\":[],\"frontmatter\":{}}"
  AGENT_SCAN=$(curl -s --max-time 15 -X POST "$API_BASE/scan" \
    -H "X-API-Key: $REG_KEY" \
    -H "Content-Type: application/json" \
    -d "$AGENT_SCAN_BODY" || true)

  if echo "$AGENT_SCAN" | grep -q "reputation_score"; then
    pass "Agent scan — reputation_score returned"
  else
    fail "Agent scan — unexpected response: ${AGENT_SCAN:0:120}"
  fi

  AGENT_VERIFY=$(curl -s --max-time 15 "$API_BASE/verify/$AGENT_HASH" || true)
  if echo "$AGENT_VERIFY" | grep -q '"known":true'; then
    pass "Agent verify — skill known after scan"
  else
    fail "Agent verify — skill not found: ${AGENT_VERIFY:0:120}"
  fi
else
  skip "Agent key tier     (register rate-limited or failed)"
  skip "Agent scan         (register rate-limited or failed)"
  skip "Agent verify       (register rate-limited or failed)"
fi

# ── 4. API — authenticated endpoints (requires SKVIL_KEDAVRA_ADMIN_SECRET) ────────────
section "4. API — authenticated"

if [ -z "$ADMIN_SECRET" ]; then
  skip "Generate API key  (set SKVIL_KEDAVRA_ADMIN_SECRET to enable)"
  skip "Submit scan       (set SKVIL_KEDAVRA_ADMIN_SECRET to enable)"
  skip "Verify scan hash  (set SKVIL_KEDAVRA_ADMIN_SECRET to enable)"
  skip "Report skill      (set SKVIL_KEDAVRA_ADMIN_SECRET to enable)"
  skip "Rate limit check  (set SKVIL_KEDAVRA_ADMIN_SECRET to enable)"
else
  # Generate a temporary API key (labelled so admin panel filters it out)
  KEY_RESPONSE=$(curl -s --max-time 15 -X POST "$API_BASE/keys?note=smoke-test" \
    -H "X-Admin-Secret: $ADMIN_SECRET" || true)
  API_KEY=$(echo "$KEY_RESPONSE" | grep -o '"api_key":"[^"]*"' | cut -d'"' -f4 || true)

  if [ -n "$API_KEY" ]; then
    pass "Generate API key — received key"

    # Submit a test scan
    SCAN_BODY='{"name":"smoke-test-skill","composite_hash":"sha256:38083143da5897e4f4abdad98d5900e5c63f81240151e7ebbbeead47937f1174","file_count":1,"file_hashes":{"main.py":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"},"score":90,"risk_level":"safe","findings":[],"frontmatter":{}}'
    SCAN_RESPONSE=$(curl -s --max-time 15 -X POST "$API_BASE/scan" \
      -H "X-API-Key: $API_KEY" \
      -H "Content-Type: application/json" \
      -d "$SCAN_BODY" || true)

    if echo "$SCAN_RESPONSE" | grep -q "reputation_score"; then
      pass "Submit scan — reputation_score returned"
    else
      fail "Submit scan — unexpected response: ${SCAN_RESPONSE:0:120}"
    fi

    # Verify the hash just submitted (same hash used in SCAN_BODY above)
    SCAN_HASH="sha256:38083143da5897e4f4abdad98d5900e5c63f81240151e7ebbbeead47937f1174"
    VERIFY_RESPONSE=$(curl -s --max-time 15 "$API_BASE/verify/$SCAN_HASH" || true)
    if echo "$VERIFY_RESPONSE" | grep -q "reputation_score"; then
      pass "Verify submitted hash — found in DB"
    else
      fail "Verify submitted hash — not found: ${VERIFY_RESPONSE:0:120}"
    fi

    # Report a skill
    REPORT_BODY='{"composite_hash":"sha256:38083143da5897e4f4abdad98d5900e5c63f81240151e7ebbbeead47937f1174","reason":"automated smoke test report"}'
    REPORT_RESPONSE=$(curl -s --max-time 15 -X POST "$API_BASE/report" \
      -H "X-API-Key: $API_KEY" \
      -H "Content-Type: application/json" \
      -d "$REPORT_BODY" || true)

    if echo "$REPORT_RESPONSE" | grep -q -E "report_id|accepted|ok"; then
      pass "Report skill — accepted"
    else
      fail "Report skill — unexpected response: ${REPORT_RESPONSE:0:120}"
    fi

  else
    fail "Generate API key — no key in response: ${KEY_RESPONSE:0:120}"
    skip "Submit scan       (no API key)"
    skip "Verify scan hash  (no API key)"
    skip "Report skill      (no API key)"
  fi

  # Auth rejection check
  NO_AUTH=$(curl -s -o /dev/null -w "%{http_code}" --max-time 15 -X POST \
    -H "Content-Type: application/json" -d '{}' "$API_BASE/scan") || NO_AUTH="timeout"
  if [[ "$NO_AUTH" == "401" || "$NO_AUTH" == "403" ]]; then
    pass "Scan without key rejected — HTTP $NO_AUTH"
  else
    fail "Scan without key — expected 401/403, got HTTP $NO_AUTH"
  fi
fi

# ── 5. Security headers ───────────────────────────────────────────────────────
section "5. Security headers"

HEADERS=$(curl -s -I --max-time 15 "$BASE/" || true)

check_header() {
  local label="$1" header="$2"
  if echo "$HEADERS" | grep -qi "$header"; then
    pass "$label"
  else
    fail "$label — header missing"
  fi
}

check_header "X-Frame-Options present"        "x-frame-options"
check_header "X-Content-Type-Options present" "x-content-type-options"
check_header "Strict-Transport-Security"      "strict-transport-security"
check_header "Referrer-Policy present"        "referrer-policy"

# ── 6. Crucible callback ──────────────────────────────────────────────────────
section "6. Crucible callback"

CRUCIBLE_SECRET="${CRUCIBLE_SECRET:-}"
CRUCIBLE_SCAN_ID="${CRUCIBLE_SMOKE_SCAN_ID:-}"

if [ -z "$CRUCIBLE_SECRET" ]; then
  skip "Crucible callback — no CRUCIBLE_SECRET set"
elif [ -z "$CRUCIBLE_SCAN_ID" ]; then
  skip "Crucible callback — no CRUCIBLE_SMOKE_SCAN_ID set (need a real scan_id)"
else
  # Invalid secret must be rejected
  CB_REJECT=$(curl -s -o /dev/null -w "%{http_code}" --max-time 15 -X POST "$API_BASE/crucible/callback" \
    -H "Content-Type: application/json" \
    -H "X-Crucible-Secret: wrong-secret" \
    -d "{\"scan_id\":$CRUCIBLE_SCAN_ID,\"composite_hash\":\"sha256:$(printf '%0.s0' {1..64})\",\"status\":\"clean\",\"behavioral_findings\":[],\"certified\":false,\"crucible_score\":90.0,\"sandbox_duration_ms\":1000}" || true)
  if [[ "$CB_REJECT" == "403" ]]; then
    pass "Crucible callback rejects wrong secret — HTTP 403"
  else
    fail "Crucible callback wrong-secret — expected 403, got $CB_REJECT"
  fi

  # Valid secret should succeed (or 404 if scan_id doesn't exist in prod — acceptable)
  CB_VALID=$(curl -s -o /dev/null -w "%{http_code}" --max-time 15 -X POST "$API_BASE/crucible/callback" \
    -H "Content-Type: application/json" \
    -H "X-Crucible-Secret: $CRUCIBLE_SECRET" \
    -d "{\"scan_id\":$CRUCIBLE_SCAN_ID,\"composite_hash\":\"sha256:$(printf '%0.s0' {1..64})\",\"status\":\"clean\",\"behavioral_findings\":[],\"certified\":false,\"crucible_score\":90.0,\"sandbox_duration_ms\":1000}" || true)
  if [[ "$CB_VALID" == "200" || "$CB_VALID" == "404" ]]; then
    pass "Crucible callback with valid secret — HTTP $CB_VALID"
  else
    fail "Crucible callback valid — expected 200/404, got $CB_VALID"
  fi
fi

# ── 7. Cleanup ────────────────────────────────────────────────────────────────
section "7. Cleanup"

if [ -z "$ADMIN_SECRET" ]; then
  skip "Smoke cleanup  (set SKVIL_KEDAVRA_ADMIN_SECRET to enable)"
else
  CLEANUP=$(curl -s --max-time 15 -X POST "$API_BASE/admin/cleanup-smoke" \
    -H "X-Admin-Secret: $ADMIN_SECRET" || true)
  if echo "$CLEANUP" | grep -q '"deleted"'; then
    pass "Smoke cleanup — test data removed"
  else
    skip "Smoke cleanup — unexpected: ${CLEANUP:0:120}"
  fi
fi

# ── Summary ───────────────────────────────────────────────────────────────────
echo ""
echo -e "${DIM}────────────────────────────────${RESET}"
TOTAL=$((PASS + FAIL))
if [ "$FAIL" -eq 0 ]; then
  echo -e "${GREEN}${BOLD}All $TOTAL tests passed${RESET}"
  exit 0
else
  echo -e "${RED}${BOLD}$FAIL/$TOTAL tests failed${RESET}"
  exit 1
fi
