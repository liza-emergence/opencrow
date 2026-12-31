#!/bin/sh
# ───────────────────────────────────────────────────────
# OpenCrow Station — log uploader
# Reads EVENT lines from crowdd log, sends new ones to API.
# Pure POSIX sh — works on Buildroot, Alpine, Debian, anything.
#
# Usage:
#   ./opencrow-uploader.sh                    # send new events
#   ./opencrow-uploader.sh --dry-run          # show what would be sent
#
# Cron (every 10 min):
#   */10 * * * * /opt/opencrow-station/opencrow-uploader.sh >> /var/log/opencrow-upload.log 2>&1
#
# Config: edit the variables below or set env vars.
# ───────────────────────────────────────────────────────

# ── Config ────────────────────────────────────────────
API_URL="${OPENCROW_API_URL:-https://opencrow.org/api/v1/stations}"
STATION_ID="${OPENCROW_STATION_ID:-LV-01}"
API_KEY="${OPENCROW_API_KEY:-}"          # set this!
LOG_FILE="${OPENCROW_LOG:-/opt/opencrow-station/crowdd.log}"
SENT_MARKER="${OPENCROW_SENT:-/opt/opencrow-station/.last_sent}"
TZ_OFFSET="${OPENCROW_TZ:-+02:00}"      # your local UTC offset

DRY_RUN=0
[ "$1" = "--dry-run" ] && DRY_RUN=1

# ── Sanity checks ────────────────────────────────────
if [ -z "$API_KEY" ]; then
    # Try reading from config file
    if [ -f /opt/opencrow-station/api.key ]; then
        API_KEY=$(cat /opt/opencrow-station/api.key)
    else
        echo "ERROR: Set OPENCROW_API_KEY or create /opt/opencrow-station/api.key"
        exit 1
    fi
fi

if [ ! -f "$LOG_FILE" ]; then
    echo "No log file: $LOG_FILE"
    exit 0
fi

# ── Find HTTP client ─────────────────────────────────
if command -v curl >/dev/null 2>&1; then
    HTTP="curl"
elif command -v wget >/dev/null 2>&1; then
    HTTP="wget"
else
    echo "ERROR: Need curl or wget"
    exit 1
fi

# ── Get last sent timestamp ──────────────────────────
LAST_SENT=""
[ -f "$SENT_MARKER" ] && LAST_SENT=$(cat "$SENT_MARKER")

# ── Parse and send ───────────────────────────────────
# Log format: EVENT: 2026-12-28 05:27:47 dur=1.0s crow=0.031 chicken=0.378 rms=-39.4 dBFS
COUNT=0
BATCH="["
FIRST=1
LATEST=""

grep '^EVENT:' "$LOG_FILE" | while IFS= read -r line; do
    # Extract fields
    ts=$(echo "$line" | awk '{print $2 "T" $3}')
    
    # Skip already sent
    if [ -n "$LAST_SENT" ] && [ "$ts" \< "$LAST_SENT" -o "$ts" = "$LAST_SENT" ]; then
        continue
    fi
    
    dur=$(echo "$line" | grep -o 'dur=[0-9.]*' | cut -d= -f2)
    crow=$(echo "$line" | grep -o 'crow=[0-9.]*' | cut -d= -f2)
    chicken=$(echo "$line" | grep -o 'chicken=[0-9.]*' | cut -d= -f2)
    rms=$(echo "$line" | grep -o 'rms=-\?[0-9.]*' | cut -d= -f2)
    
    echo "$ts ${TZ_OFFSET} dur=${dur} crow=${crow} chicken=${chicken} rms=${rms}"
    
    LATEST="$ts"
done > /tmp/opencrow_pending.txt

# Count pending
TOTAL=$(wc -l < /tmp/opencrow_pending.txt)
TOTAL=$(echo "$TOTAL" | tr -d ' ')

if [ "$TOTAL" = "0" ]; then
    exit 0
fi

echo "$(date '+%Y-%m-%d %H:%M:%S') Found $TOTAL new events"

if [ "$DRY_RUN" = "1" ]; then
    echo "DRY RUN — would send $TOTAL events:"
    cat /tmp/opencrow_pending.txt
    rm -f /tmp/opencrow_pending.txt
    exit 0
fi

# Build JSON batch
JSON="["
FIRST=1
while IFS= read -r line; do
    ts=$(echo "$line" | awk '{print $1}')
    tz=$(echo "$line" | awk '{print $2}')
    dur=$(echo "$line" | grep -o 'dur=[0-9.]*' | cut -d= -f2)
    crow=$(echo "$line" | grep -o 'crow=[0-9.]*' | cut -d= -f2)
    chicken=$(echo "$line" | grep -o 'chicken=[0-9.]*' | cut -d= -f2)
    rms=$(echo "$line" | grep -o 'rms=-\?[0-9.]*' | cut -d= -f2)
    
    [ "$FIRST" = "1" ] && FIRST=0 || JSON="${JSON},"
    JSON="${JSON}{\"observed_at\":\"${ts}${tz}\",\"duration_sec\":${dur:-1},\"crow_confidence\":${crow:-0},\"chicken_confidence\":${chicken:-0},\"rms_dbfs\":${rms:--40}}"
    
    LATEST="$ts"
done < /tmp/opencrow_pending.txt
JSON="${JSON}]"

# Send
URL="${API_URL}/${STATION_ID}/events"

if [ "$HTTP" = "curl" ]; then
    RESP=$(curl -s -w "\n%{http_code}" -X POST "$URL" \
        -H "Authorization: Bearer $API_KEY" \
        -H "Content-Type: application/json" \
        -d "$JSON")
    CODE=$(echo "$RESP" | tail -1)
    BODY=$(echo "$RESP" | sed '$d')
else
    # busybox wget
    RESP=$(echo "$JSON" | wget -q -O - \
        --header="Authorization: Bearer $API_KEY" \
        --header="Content-Type: application/json" \
        --post-data="$(cat)" \
        "$URL" 2>&1) && CODE=200 || CODE=500
    BODY="$RESP"
fi

if [ "$CODE" = "201" ] || [ "$CODE" = "200" ]; then
    echo "$(date '+%Y-%m-%d %H:%M:%S') Sent $TOTAL events — OK ($CODE)"
    # Update marker
    echo "$LATEST" > "$SENT_MARKER"
else
    echo "$(date '+%Y-%m-%d %H:%M:%S') FAILED ($CODE): $BODY"
fi

rm -f /tmp/opencrow_pending.txt
