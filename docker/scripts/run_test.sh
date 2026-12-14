#!/bin/bash
set -e

OUTPUT_DIR=/workspace/output
UART_FILE="$OUTPUT_DIR/token_uart.txt"
RENODE_LOG="$OUTPUT_DIR/renode.log"
RESC_FILE=/workspace/renode/run_test.resc

# One line per scripted host request: label status counter.
REQUESTS=(
    "GET_INFO:OK:0"
    "AUTH_FIRST:OK:1"
    "REPLAY_NEXT_SEQ:ERR_REPLAY:1"
    "AUTH_101:OK:2"
    "AUTH_102:OK:3"
    "AUTH_103:OK:4"
    "REPLAY_DISTANCE_2:ERR_REPLAY:4"
    "REPLAY_SAME_SEQ:ERR_REPLAY:4"
    "REPLAY_NO_TOUCH:ERR_TOUCH:4"
    "NONCE_NEW_CHALLENGE:OK:5"
    "AUTH_104:OK:6"
    "AUTH_105:OK:7"
    "AUTH_106:OK:8"
    "AUTH_107:OK:9"
    "AUTH_108:OK:10"
    "REPLAY_STALE:ERR_REPLAY:10"
    "REPLAY_IN_WINDOW:ERR_REPLAY:10"
    "AUTH_FRESH:OK:11"
)

FUNCTIONAL_LABELS="GET_INFO AUTH_FIRST AUTH_101 AUTH_102 AUTH_103 NONCE_NEW_CHALLENGE AUTH_104 AUTH_105 AUTH_106 AUTH_107 AUTH_108 AUTH_FRESH"
REPLAY_LABELS="REPLAY_NEXT_SEQ REPLAY_DISTANCE_2 REPLAY_SAME_SEQ REPLAY_NO_TOUCH REPLAY_STALE REPLAY_IN_WINDOW"
BATCH_FILE="$OUTPUT_DIR/.checks.txt"

mkdir -p "$OUTPUT_DIR"
rm -f "$UART_FILE" "$RENODE_LOG" "$OUTPUT_DIR/report.html"

echo "=== Running STM32F4 mock HID token scenario in Renode ==="

renode --disable-xwt --console "$RESC_FILE" || true

echo ""
echo "=== Token UART Output ==="
if [ ! -f "$UART_FILE" ]; then
    echo "[ERROR] No token UART output captured"
    exit 1
fi
cat "$UART_FILE"

echo ""
echo "=== Validation ==="
FAILED=0
TOTAL=0
check() {
    local file="$1"
    local pattern="$2"
    local label="$3"
    TOTAL=$((TOTAL + 1))
    if [ -f "$file" ] && grep -qF "$pattern" "$file"; then
        echo "[PASS] $label"
    else
        echo "[FAIL] $label"
        FAILED=$((FAILED + 1))
    fi
}

check "$UART_FILE" "TOKEN: boot YK-MOCK challenge-response" "Token boot"

# The host logs one CHECK line per request: label, OK/FAIL, expected and actual
# status and counter. One [PASS]/[FAIL] line per request follows from it.
python3 - "$RENODE_LOG" "${REQUESTS[@]}" > "$BATCH_FILE" <<'PY'
import re
import sys

path, requests = sys.argv[1], sys.argv[2:]
try:
    lines = open(path, errors="replace").read().splitlines()
except OSError:
    lines = []
for request in requests:
    label, expected_status, expected_counter = request.split(":")
    pattern = re.compile(r"\bCHECK " + re.escape(label) + r" (OK|FAIL) expected_status=\S+")
    match = None
    for line in lines:
        found = pattern.search(line)
        if found:
            match = (found, line)
            break
    if match is None:
        print(f"[FAIL] {label}: no host CHECK line")
        continue
    if match[0].group(1) == "OK":
        print(f"[PASS] {label}")
        continue
    fields = dict(
        token.split("=", 1) for token in match[1].split() if "=" in token
    )
    # The host checks counters relative to its previous response (an OK adds one, an
    # error keeps it), so quote the counter it expected, not the table's.
    print(
        f"[FAIL] {label}: expected {expected_status} counter "
        f"{fields.get('expected_counter', expected_counter)}, "
        f"got {fields.get('status', '?')} counter {fields.get('counter', '?')}"
    )
PY

while IFS= read -r line; do
    echo "$line"
    case "$line" in
        "[PASS]"*) ;;
        *) FAILED=$((FAILED + 1)) ;;
    esac
done < "$BATCH_FILE"

check "$UART_FILE" "TOKEN: SCRIPT COMPLETE" "Script completion"

echo ""
echo "=== Generating HTML report ==="
python3 /workspace/scripts/generate_report.py "$OUTPUT_DIR" || true
TOTAL=$((TOTAL + 1))
if [ -f "$OUTPUT_DIR/report.html" ]; then
    echo "[PASS] report.html written to $OUTPUT_DIR"
else
    echo "[FAIL] report.html was not written"
    FAILED=$((FAILED + 1))
fi

echo ""
echo "=== Summary ==="
for group in "functional $FUNCTIONAL_LABELS" "replay $REPLAY_LABELS"; do
    name="${group%% *}"
    labels="${group#* }"
    total=$(echo $labels | wc -w)
    failed=0
    for label in $labels; do
        if grep -q "^\[FAIL\] $label:" "$BATCH_FILE"; then
            failed=$((failed + 1))
        fi
    done
    TOTAL=$((TOTAL + total))
    marker=""
    if [ "$failed" -ne 0 ]; then
        marker="  <<<"
    fi
    echo "$name: $((total - failed)) / $total passed$marker"
done

echo ""
if [ "$FAILED" -eq 0 ]; then
    echo ">>> ALL TOKEN SECURITY CHECKS PASSED <<<"
    exit 0
fi

echo ">>> $FAILED OF $TOTAL CHECKS FAILED <<<"
exit 1
