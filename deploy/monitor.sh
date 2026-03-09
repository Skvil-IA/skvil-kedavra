#!/bin/bash
# Skvil health monitor — designed for cron
#
# Usage:
#   # Basic check (logs to syslog)
#   */5 * * * * /opt/skvil-kedavra/monitor.sh
#
#   # With Discord webhook alert (store URL in /opt/skvil-kedavra/.monitor-env)
#   */5 * * * * /opt/skvil-kedavra/monitor.sh
#
#   # Config file format (/opt/skvil-kedavra/.monitor-env):
#   #   SKVIL_KEDAVRA_WEBHOOK_URL=https://discord.com/api/webhooks/...
#   #   SKVIL_KEDAVRA_TELEGRAM_TOKEN=bot123:ABC
#   #   SKVIL_KEDAVRA_TELEGRAM_CHAT=123456

# Load secrets from file if available
MONITOR_ENV="/opt/skvil-kedavra/.monitor-env"
if [ -f "$MONITOR_ENV" ]; then
    # shellcheck source=/dev/null
    . "$MONITOR_ENV"
fi

HEALTH_URL="${SKVIL_KEDAVRA_HEALTH_URL:-http://localhost:8000/health}"
TIMEOUT=10
STATE_FILE="/opt/skvil-kedavra/monitor-state"

check_health() {
    response=$(curl -sf --max-time "$TIMEOUT" "$HEALTH_URL" 2>&1)
    if [ $? -ne 0 ]; then
        echo "FAIL: curl error"
        return 1
    fi

    db_status=$(echo "$response" | grep -o '"database":"[^"]*"' | cut -d'"' -f4)
    if [ "$db_status" != "connected" ]; then
        echo "FAIL: database=$db_status"
        return 1
    fi

    echo "OK"
    return 0
}

send_alert() {
    local message="$1"

    # Discord webhook — use printf for JSON-safe escaping
    if [ -n "${SKVIL_KEDAVRA_WEBHOOK_URL:-}" ]; then
        payload=$(printf '{"content":"%s"}' "$(echo "$message" | sed 's/\\/\\\\/g; s/"/\\"/g; s/$/\\n/' | tr -d '\n' | sed 's/\\n$//')")
        curl -sf --max-time 10 \
            -H "Content-Type: application/json" \
            -d "$payload" \
            "$SKVIL_KEDAVRA_WEBHOOK_URL" >/dev/null 2>&1
    fi

    # Telegram — use --data-urlencode for safe encoding
    if [ -n "${SKVIL_KEDAVRA_TELEGRAM_TOKEN:-}" ] && [ -n "${SKVIL_KEDAVRA_TELEGRAM_CHAT:-}" ]; then
        curl -sf --max-time 10 \
            "https://api.telegram.org/bot${SKVIL_KEDAVRA_TELEGRAM_TOKEN}/sendMessage" \
            -d "chat_id=${SKVIL_KEDAVRA_TELEGRAM_CHAT}" \
            --data-urlencode "text=${message}" >/dev/null 2>&1
    fi
}

# Run check
result=$(check_health)
status=$?
timestamp=$(date -u +"%Y-%m-%dT%H:%M:%SZ")

if [ $status -ne 0 ]; then
    # Only alert on state transition (up → down) to avoid spam
    prev_state="up"
    [ -f "$STATE_FILE" ] && prev_state=$(cat "$STATE_FILE")

    echo "down" > "$STATE_FILE"

    if [ "$prev_state" = "up" ]; then
        msg="[SKVIL-KEDAVRA DOWN] $timestamp — $result"
        logger -t skvil-kedavra-monitor "$msg"
        send_alert "$msg"
    fi
else
    # Recover: if was down, send recovery alert
    if [ -f "$STATE_FILE" ] && [ "$(cat "$STATE_FILE")" = "down" ]; then
        msg="[SKVIL-KEDAVRA RECOVERED] $timestamp — API is back up"
        logger -t skvil-kedavra-monitor "$msg"
        send_alert "$msg"
    fi
    echo "up" > "$STATE_FILE"
fi
