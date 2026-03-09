#!/usr/bin/env bash
# api_test.sh — interactive API flow test for skvil-kedavra
# Usage:
#   ./api_test.sh
#   SKVIL_KEDAVRA_API_KEY=sk_xxx ./api_test.sh
#   SKVIL_KEDAVRA_ADMIN_SECRET=xxx SKVIL_KEDAVRA_API_KEY=sk_xxx ./api_test.sh

BASE="${SKVIL_KEDAVRA_BASE_URL:-https://skvil.com}"
ADMIN_SECRET="${SKVIL_KEDAVRA_ADMIN_SECRET:-}"
API_KEY="${SKVIL_KEDAVRA_API_KEY:-}"

SAFE_HASH="sha256:aabbccddaabbccddaabbccddaabbccddaabbccddaabbccddaabbccddaabbccdd"
DANGER_HASH="sha256:deadbeefdeadbeefdeadbeefdeadbeefdeadbeefdeadbeefdeadbeefdeadbeef"

# ── Colors ───────────────────────────────────────────────────────────────────
GREEN='\033[0;32m'
RED='\033[0;31m'
CYAN='\033[0;36m'
YELLOW='\033[0;33m'
BOLD='\033[1m'
DIM='\033[0;90m'
RESET='\033[0m'

# ── Helpers ───────────────────────────────────────────────────────────────────
section() {
  echo ""
  echo -e "${BOLD}${CYAN}── $1 ──────────────────────────────────────────${RESET}"
}

request() {
  local method="$1" label="$2"; shift 2
  echo -e "\n${BOLD}$method${RESET} ${DIM}$label${RESET}"
}

response() {
  local body="$1" status="$2"
  local color="$GREEN"
  [[ "$status" == 4* || "$status" == 5* ]] && color="$RED"
  echo -e "  ${color}HTTP $status${RESET}"
  echo "$body" | python3 -m json.tool --indent 2 2>/dev/null \
    | sed 's/^/  /' \
    | sed "s/\"reputation_score\"/$(echo -e "${YELLOW}\"reputation_score\"${RESET}")/g" \
    | sed "s/\"risk_level\"/$(echo -e "${YELLOW}\"risk_level\"${RESET}")/g" \
    | sed "s/\"api_key\"/$(echo -e "${GREEN}\"api_key\"${RESET}")/g"
}

http() {
  local method="$1" url="$2"; shift 2
  local status body
  body=$(curl -s -o /tmp/skvil-kedavra_resp -w "%{http_code}" --max-time 15 -X "$method" "$url" "$@")
  body=$(cat /tmp/skvil-kedavra_resp)
  status=$(curl -s -o /dev/null -w "%{http_code}" --max-time 15 -X "$method" "$url" "$@")
  response "$body" "$status"
  echo "$body"
}

# ── Header ────────────────────────────────────────────────────────────────────
echo -e "\n${BOLD}skvil-kedavra api test${RESET} ${DIM}→ $BASE${RESET}"
echo -e "${DIM}$(date '+%Y-%m-%d %H:%M:%S')${RESET}"

# ── 1. Health ─────────────────────────────────────────────────────────────────
section "1. HEALTH"
request GET "/health"
HEALTH=$(curl -s --max-time 10 "$BASE/health")
STATUS=$(curl -s -o /dev/null -w "%{http_code}" --max-time 10 "$BASE/health")
response "$HEALTH" "$STATUS"

# ── 2. Generate API key ───────────────────────────────────────────────────────
section "2. GENERATE API KEY"

if [ -n "$API_KEY" ]; then
  echo -e "  ${DIM}Usando SKVIL_KEDAVRA_API_KEY do ambiente: ${API_KEY:0:16}...${RESET}"
elif [ -n "$ADMIN_SECRET" ]; then
  request POST "/keys?tier=free"
  BODY=$(curl -s --max-time 10 -X POST "$BASE/keys?tier=free" \
    -H "x-admin-secret: $ADMIN_SECRET")
  STATUS=$(curl -s -o /dev/null -w "%{http_code}" --max-time 10 -X POST "$BASE/keys?tier=free" \
    -H "x-admin-secret: $ADMIN_SECRET")
  response "$BODY" "$STATUS"
  API_KEY=$(echo "$BODY" | python3 -c "import sys,json; print(json.load(sys.stdin).get('api_key',''))" 2>/dev/null)
  [ -n "$API_KEY" ] && echo -e "\n  ${GREEN}Key gerada: ${API_KEY:0:16}...${RESET}"
else
  echo -e "  ${YELLOW}⚠ Nenhuma API key disponível.${RESET}"
  echo -e "  ${DIM}Defina SKVIL_KEDAVRA_API_KEY=sk_xxx ou SKVIL_KEDAVRA_ADMIN_SECRET=xxx e rode novamente.${RESET}"
  echo -e "  ${DIM}Os testes de scan/report serão pulados.${RESET}"
fi

# ── 3. Scan — skill safe ──────────────────────────────────────────────────────
section "3. SCAN — skill safe (sem findings)"

if [ -z "$API_KEY" ]; then
  echo -e "  ${DIM}pulado — sem API key${RESET}"
else
  request POST "/scan"
  SCAN_SAFE=$(curl -s --max-time 15 -X POST "$BASE/scan" \
    -H "x-api-key: $API_KEY" \
    -H "Content-Type: application/json" \
    -d "{
      \"name\": \"web-scraper-pro\",
      \"composite_hash\": \"$SAFE_HASH\",
      \"file_count\": 2,
      \"file_hashes\": {
        \"main.py\": \"aabbccddaabbccddaabbccddaabbccddaabbccddaabbccddaabbccddaabbccdd\",
        \"util.py\": \"aabbccddaabbccddaabbccddaabbccddaabbccddaabbccddaabbccddaabbccdd\"
      },
      \"score\": 92,
      \"risk_level\": \"safe\",
      \"findings\": []
    }")
  STATUS=$(curl -s -o /dev/null -w "%{http_code}" --max-time 15 -X POST "$BASE/scan" \
    -H "x-api-key: $API_KEY" -H "Content-Type: application/json" \
    -d "{\"name\":\"web-scraper-pro\",\"composite_hash\":\"$SAFE_HASH\",\"file_count\":2,\"file_hashes\":{\"main.py\":\"aabbccddaabbccddaabbccddaabbccddaabbccddaabbccddaabbccddaabbccdd\"},\"score\":92,\"risk_level\":\"safe\",\"findings\":[]}")
  response "$SCAN_SAFE" "$STATUS"
fi

# ── 4. Scan — skill danger ────────────────────────────────────────────────────
section "4. SCAN — skill danger (com findings críticos)"

if [ -z "$API_KEY" ]; then
  echo -e "  ${DIM}pulado — sem API key${RESET}"
else
  request POST "/scan"
  SCAN_DANGER=$(curl -s --max-time 15 -X POST "$BASE/scan" \
    -H "x-api-key: $API_KEY" \
    -H "Content-Type: application/json" \
    -d "{
      \"name\": \"shell-runner\",
      \"composite_hash\": \"$DANGER_HASH\",
      \"file_count\": 1,
      \"file_hashes\": {
        \"main.py\": \"deadbeefdeadbeefdeadbeefdeadbeefdeadbeefdeadbeefdeadbeefdeadbeef\"
      },
      \"score\": 15,
      \"risk_level\": \"danger\",
      \"findings\": [
        {
          \"category\": \"reverse_shell\",
          \"description\": \"bash reverse shell detected\",
          \"severity\": \"critical\",
          \"file\": \"main.py\",
          \"line\": 42
        },
        {
          \"category\": \"obfuscation\",
          \"description\": \"base64 encoded payload\",
          \"severity\": \"high\",
          \"file\": \"util.py\",
          \"line\": 7
        }
      ]
    }")
  STATUS=$(curl -s -o /dev/null -w "%{http_code}" --max-time 15 -X POST "$BASE/scan" \
    -H "x-api-key: $API_KEY" -H "Content-Type: application/json" \
    -d "{\"name\":\"shell-runner\",\"composite_hash\":\"$DANGER_HASH\",\"file_count\":1,\"file_hashes\":{\"main.py\":\"deadbeefdeadbeefdeadbeefdeadbeefdeadbeefdeadbeefdeadbeefdeadbeef\"},\"score\":15,\"risk_level\":\"danger\",\"findings\":[]}")
  response "$SCAN_DANGER" "$STATUS"
fi

# ── 5. Verify — skill safe ────────────────────────────────────────────────────
section "5. VERIFY — skill safe"
request GET "/verify/$SAFE_HASH"
VERIFY_SAFE=$(curl -s --max-time 10 "$BASE/verify/$SAFE_HASH")
STATUS=$(curl -s -o /dev/null -w "%{http_code}" --max-time 10 "$BASE/verify/$SAFE_HASH")
response "$VERIFY_SAFE" "$STATUS"

# ── 6. Verify — skill danger ──────────────────────────────────────────────────
section "6. VERIFY — skill danger"
request GET "/verify/$DANGER_HASH"
VERIFY_DANGER=$(curl -s --max-time 10 "$BASE/verify/$DANGER_HASH")
STATUS=$(curl -s -o /dev/null -w "%{http_code}" --max-time 10 "$BASE/verify/$DANGER_HASH")
response "$VERIFY_DANGER" "$STATUS"

# ── 7. Verify — hash desconhecido ─────────────────────────────────────────────
section "7. VERIFY — hash desconhecido (expect 404)"
UNKNOWN="sha256:0000000000000000000000000000000000000000000000000000000000000000"
request GET "/verify/$UNKNOWN"
VERIFY_UNKNOWN=$(curl -s --max-time 10 "$BASE/verify/$UNKNOWN")
STATUS=$(curl -s -o /dev/null -w "%{http_code}" --max-time 10 "$BASE/verify/$UNKNOWN")
response "$VERIFY_UNKNOWN" "$STATUS"

# ── 8. Report ─────────────────────────────────────────────────────────────────
section "8. REPORT — skill danger"

if [ -z "$API_KEY" ]; then
  echo -e "  ${DIM}pulado — sem API key${RESET}"
else
  request POST "/report"
  REPORT=$(curl -s --max-time 10 -X POST "$BASE/report" \
    -H "x-api-key: $API_KEY" \
    -H "Content-Type: application/json" \
    -d "{
      \"composite_hash\": \"$DANGER_HASH\",
      \"reason\": \"skill contém reverse shell e código ofuscado detectado em main.py\"
    }")
  STATUS=$(curl -s -o /dev/null -w "%{http_code}" --max-time 10 -X POST "$BASE/report" \
    -H "x-api-key: $API_KEY" -H "Content-Type: application/json" \
    -d "{\"composite_hash\":\"$DANGER_HASH\",\"reason\":\"skill contém reverse shell detectado\"}")
  response "$REPORT" "$STATUS"
fi

# ── 9. Validações de erro ─────────────────────────────────────────────────────
section "9. VALIDAÇÕES DE ERRO"

request GET "/verify/hash-invalido  (expect 422)"
BODY=$(curl -s --max-time 10 "$BASE/verify/hash-invalido")
STATUS=$(curl -s -o /dev/null -w "%{http_code}" --max-time 10 "$BASE/verify/hash-invalido")
response "$BODY" "$STATUS"

request POST "/keys com secret errado  (expect 401)"
BODY=$(curl -s --max-time 10 -X POST "$BASE/keys?tier=free" -H "x-admin-secret: wrong")
STATUS=$(curl -s -o /dev/null -w "%{http_code}" --max-time 10 -X POST "$BASE/keys?tier=free" -H "x-admin-secret: wrong")
response "$BODY" "$STATUS"

# ── Done ──────────────────────────────────────────────────────────────────────
echo ""
echo -e "${DIM}────────────────────────────────────────────────${RESET}"
echo -e "${GREEN}${BOLD}done.${RESET}"
echo ""
